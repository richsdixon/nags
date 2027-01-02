"""Build optional, date-checked bookmaker views using the frozen Today models."""
from __future__ import annotations

import argparse
import json
import re
import tempfile
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor, Pool

from candidate_review import write_review_candidates
from factor_rules import MEASUREMENT_FIELDS, MIN_SUPPORT, evidence_gate
from horse_index import CONTEXTS, FACTORS
from render_card import render
from yes_thresholds import calibrated_mask, centered_effects

URL = 'https://matchedbettingblog.com/extra-place-offers-today/'
BOOKMAKERS = ('Sky Bet', 'Ladbrokes', 'William Hill', 'bet365')


class OfferParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current = None
        self.parts = []
        self.headings = []
        self.blocks = []
        self.block = None

    def handle_starttag(self, tag, attrs):
        classes = dict(attrs).get('class', '').split()
        if tag in ('h1', 'h2', 'p'):
            kind = 'race' if tag == 'h2' and any('extra-places__race' in c for c in classes) else (
                'places' if tag == 'p' and any('extra-places__places' in c for c in classes) else (
                'bookmakers' if tag == 'p' and any('extra-places__bookmakers' in c for c in classes) else (
                'heading' if tag in ('h1', 'h2') else None)))
            if kind:
                self.current = (tag, kind)
                self.parts = []
        elif tag == 'br' and self.current:
            self.parts.append('\n')

    def handle_data(self, data):
        if self.current:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if not self.current or tag != self.current[0]:
            return
        kind = self.current[1]
        value = ''.join(self.parts).replace('\xa0', ' ').strip()
        if kind == 'heading':
            self.headings.append(value)
        elif kind == 'race':
            self.block = {'heading': value, 'groups': []}
            self.blocks.append(self.block)
        elif kind == 'places' and self.block is not None:
            self.block['groups'].append({'terms': value, 'bookmakers': ''})
        elif kind == 'bookmakers' and self.block and self.block['groups']:
            self.block['groups'][-1]['bookmakers'] = value
        self.current = None
        self.parts = []


def parse_offers(html, card_date):
    parser = OfferParser()
    parser.feed(html)
    title = next((s for s in parser.headings if s.lower() == 'extra place offers today'), None)
    if title is None:
        return {}, 'Missing Extra Place Offers Today title'
    date_text = next((s for s in parser.headings if re.search(r'\b\d{1,2}(?:st|nd|rd|th)?\s+\w+\s+20\d\d\b', s)), None)
    if not date_text:
        return {}, 'Missing page date'
    found = re.search(r'\b(\d{1,2})(?:st|nd|rd|th)?\s+(\w+)\s+(20\d\d)\b', date_text)
    try:
        page_date = datetime.strptime(' '.join(found.groups()), '%d %B %Y').date().isoformat()
    except (ValueError, AttributeError):
        return {}, 'Unrecognised page date'
    if page_date != card_date:
        return {}, f'Page dated {page_date}; card dated {card_date}'
    offers = {}
    for block in parser.blocks:
        race = re.fullmatch(r'(\d{1,2}):(\d\d)\s+(.+?)\s+\((\d+)\s+runners?\)', block['heading'], re.I)
        if not race:
            continue
        hh, mm, course, source_runners = race.groups()
        key = (course.casefold().strip(), f'{int(hh):02}{mm}')
        for group in block['groups']:
            terms = re.search(r'(\d+)\s+places?,\s*1/(\d+)\s+odds', group['terms'], re.I)
            if not terms:
                continue
            places, denominator = map(int, terms.groups())
            for entry in group['bookmakers'].splitlines():
                match = re.fullmatch(r'\s*(Sky Bet|Ladbrokes|William Hill|bet365)(?:\s+\((\d+)\+\))?\s*', entry, re.I)
                if not match:
                    continue
                bookmaker = next(b for b in BOOKMAKERS if b.casefold() == match.group(1).casefold())
                offers[(key, bookmaker)] = {'places': places, 'fraction': 1 / denominator,
                    'minimum_runners': int(match.group(2) or 0), 'source_runners': int(source_runners)}
    return offers, None


def course_key(course):
    return re.sub(r'\s+\((?:IRE|NI)\)$', '', str(course), flags=re.I).casefold().strip()


def offered_races(today, offers, bookmaker):
    result = {}
    for race_key, field in today.groupby('race_key', sort=False):
        row = field.iloc[0]
        key = (course_key(row.Course), str(row.Time).zfill(4))
        offer = offers.get((key, bookmaker))
        if not offer:
            continue
        active = int((~field.reserve).sum())
        if active < offer['minimum_runners'] or offer['places'] > active:
            continue
        if offer['places'] <= float(row.Places):
            continue
        result[race_key] = offer
    return result


def model_inputs(features, model):
    columns = model.feature_names_
    x = features[columns].copy()
    cats = model.get_cat_feature_indices()
    for i, col in enumerate(columns):
        x[col] = x[col].fillna('Unknown').astype(str) if i in cats else pd.to_numeric(x[col], errors='coerce').fillna(-999).astype('float32')
    return x, cats


def score_variant(today, baseline_factors, features, changed, out, manifest):
    today = today.copy().reset_index(drop=True)
    baseline_index = today[['Index']].copy()
    factors = baseline_factors.copy()
    if features.duplicated(['race_key','Horse']).any():
        raise ValueError('Duplicate Today feature rows')
    features = features.copy().set_index(['race_key','Horse']).loc[pd.MultiIndex.from_frame(today[['race_key','Horse']])].reset_index()
    today['Tote_Places'] = today.Places
    today['Offer_Places'] = today.race_key.isin(changed)
    today['Places'] = today.race_key.map({k:v['places'] for k,v in changed.items()}).fillna(today.Places)
    features['Places'] = features.race_key.map({k:v['places'] for k,v in changed.items()}).fillna(features.Places)
    if not today[['race_key','Horse']].equals(features[['race_key','Horse']]):
        raise ValueError('Today feature rows do not match the card')
    predictions = np.zeros(len(today))
    effects = np.zeros((len(today), len(FACTORS)))
    support = np.zeros_like(effects)
    dictionary = pd.read_csv(out/'tables/feature_dictionary.csv').set_index('feature').factor.to_dict()
    for window, positions in features.groupby('selected_window', sort=False).indices.items():
        model = CatBoostRegressor()
        model.load_model(str(out/'models'/manifest['training_signature']/(window+'_test.cbm')))
        x, cats = model_inputs(features.iloc[positions], model)
        predictions[positions] = model.predict(x)
        shap = model.get_feature_importance(Pool(x, cat_features=cats), type='ShapValues')[:, :-1]
        for j, factor in enumerate(FACTORS):
            indices = [i for i, col in enumerate(model.feature_names_) if dictionary.get(col) == factor]
            effects[positions, j] = shap[:, indices].sum(axis=1)
            support_cols = [prefix+'_n' for prefix, _, family, _ in CONTEXTS if family == factor]
            if support_cols:
                support[positions, j] = x[support_cols].max(axis=1).to_numpy()
    from candidates import mark_top_picks
    today = mark_top_picks(today, predictions)
    today['Index'] = (100 * np.clip(predictions, 0, 1)).round(2)
    unchanged = ~today.race_key.isin(changed)
    if not np.allclose(today.loc[unchanged, 'Index'], baseline_index.loc[unchanged, 'Index'], atol=.001):
        raise ValueError('Bookmaker scoring changed a race without an offer')
    today['Rank'] = today.Index.where(~today.reserve).groupby(today.race_key).rank(method='min', ascending=False).astype('Int64')
    reliable = evidence_gate(pd.read_csv(out/'tables/factor_validation.csv'), manifest['validation']['test_start'])
    thresholds = pd.read_csv(out/'tables/yes_thresholds.csv').set_index(['window','factor']).threshold_points.to_dict()
    yes = pd.DataFrame(index=today.index)
    for j, factor in enumerate(FACTORS):
        effect = centered_effects(today, effects[:, j])
        cut = np.array([thresholds[(w, factor)] for w in today.Lookback])
        valid = np.array([reliable.get((w, factor), False) for w in today.Lookback])
        flags = calibrated_mask(today, factor, effect, support[:, j], valid, cut)
        yes[factor] = flags.astype(int)
        rows = factors.factor.eq(factor)
        lookup = {(r.RaceID, r.Horse): i for i, r in today.iterrows()}
        indices = [lookup[(r.RaceID, r.Horse)] for r in factors.loc[rows, ['RaceID','Horse']].itertuples(index=False)]
        factors.loc[rows, 'contribution_points'] = np.round(effect[indices], 3)
        factors.loc[rows, 'threshold_points'] = np.round(cut[indices], 3)
        factors.loc[rows, 'In_favour'] = np.where(flags[indices], 'Yes', 'No')
        reasons = []
        for i in indices:
            reason = 'Contribution above development threshold' if effect[i] > cut[i] else 'Contribution below development threshold'
            if not valid[i]: reason = 'Predictive family not confirmed in both pre-test development halves'
            if support[i, j] < MIN_SUPPORT.get(factor, 0): reason = 'Insufficient prior context runs in chosen window'
            observed = MEASUREMENT_FIELDS.get(factor)
            if observed and pd.isna(today.loc[i, observed]): reason = 'Current measurement unavailable'
            if today.loc[i, 'reserve']: reason = 'Reserve: provisional score'
            reasons.append(reason)
        factors.loc[rows, 'reason'] = reasons
    today['Factors_in_favour'] = yes.sum(axis=1).astype(int)
    review = json.loads((out/'tables/candidate_summary.json').read_text())
    generated = ['Is_candidate', 'Is_standout_review', 'Index_lead', 'Index_gap', 'Signal', 'Signal_index', 'Signal_yes']
    today = today.drop(columns=[c for c in today if c.startswith('Candidate_') or c in generated], errors='ignore')
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp);(target/'tables').mkdir()
        today, summary = write_review_candidates(target, today, predictions, review,
            place_fractions={k:v['fraction'] for k,v in changed.items()})
    today = today.sort_values(['Course','Time','reserve','Rank','Horse'], kind='stable')
    from card_gaps import add_index_gaps
    today = add_index_gaps(today)
    return today, factors, summary


def run(out, url=URL):
    out = Path(out)
    variants_path = out/'tables/bookmaker_variants.json'
    variants_path.unlink(missing_ok=True)
    audit = json.loads((out/'tables/data_audit.json').read_text())
    def tote_only():
        baseline = pd.read_csv(out/'tables/today_index.csv')
        baseline_factors = pd.read_csv(out/'tables/today_factors.csv')
        report = json.loads((out/'run_manifest.json').read_text())['validation']
        render(out, baseline, baseline_factors, report, audit)
        return False
    try:
        req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; Nags/1.0)'})
        with urlopen(req, timeout=15) as response:
            html = response.read().decode('utf-8', errors='replace')
    except Exception as exc:
        print(f'Extra places unavailable ({type(exc).__name__}); Tote only')
        return tote_only()
    offers, error = parse_offers(html, audit['card_date'])
    if error:
        print(f'Extra places skipped: {error}; Tote only')
        return tote_only()
    today = pd.read_csv(out/'tables/today_index.csv')
    factors = pd.read_csv(out/'tables/today_factors.csv')
    # "None" is a genuine categorical aid value; pandas' default NA parsing
    # would silently change it and alter scores in races with no offer.
    features = pd.read_csv(out/'tables/today_features.csv', low_memory=False, keep_default_na=False)
    manifest = json.loads((out/'run_manifest.json').read_text())
    variants = {}
    for bookmaker in BOOKMAKERS:
        changed = offered_races(today, offers, bookmaker)
        if not changed:
            variants[bookmaker] = {'offers': {}, 'candidate_count': int(today.Is_candidate.sum())}
            continue
        rows, factor_rows, summary = score_variant(today, factors, features, changed, out, manifest)
        variants[bookmaker] = {'runners': json.loads(rows.to_json(orient='records')),
            'factors': json.loads(factor_rows.to_json(orient='records')),
            'offers': {key: value for key, value in changed.items()},
            'candidate_count': summary['count']}
        print(f'{bookmaker}: {len(changed)} matched offers, {summary["count"]} candidates')
    if not any(variant['offers'] for variant in variants.values()):
        print('No applicable bookmaker offers; Tote only')
        return tote_only()
    variants_path.write_text(json.dumps({'date': audit['card_date'], 'source': url, 'variants': variants}, separators=(',', ':')))
    render(out, today, factors, manifest['validation'], audit)
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='.')
    parser.add_argument('--url', default=URL)
    args = parser.parse_args()
    run(args.output, args.url)
