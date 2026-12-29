"""Explain a repeatable shortlist using descriptive held-out score distributions."""
from html import escape
from math import ceil
from statistics import quantiles


def shortlist_guide(success):
    observations = success.get('observations', {})
    columns = observations.get('columns', [])
    required = {'top_pick', 'group_index', 'Index', 'Factors_in_favour'}
    rows = []
    if required.issubset(columns):
        positions = {name: columns.index(name) for name in required}
        for group_index, group in enumerate(success.get('groups', [])):
            sample = [row for row in observations.get('values', [])
                      if row[positions['top_pick']] and row[positions['group_index']] == group_index
                      and row[positions['Index']] is not None
                      and row[positions['Factors_in_favour']] is not None]
            if len(sample) < 100:
                continue
            index_cut = ceil(quantiles([r[positions['Index']] for r in sample], n=4, method='inclusive')[2])
            yes_cut = ceil(quantiles([r[positions['Factors_in_favour']] for r in sample], n=4, method='inclusive')[2])
            matched = sum(r[positions['Index']] >= index_cut and r[positions['Factors_in_favour']] >= yes_cut for r in sample)
            label = escape(f"{group['race_type']} · {group['handicap_type']}")
            rows.append(f'<tr><th scope="row">{label}</th><td class="num">{index_cut}</td><td class="num">{yes_cut}</td><td class="num">{matched:,} / {len(sample):,}</td></tr>')
    meta = success.get('meta', {})
    period = escape(f"{meta.get('test_start', '?')} to {meta.get('test_end', '?')}")
    reference = ''
    if rows:
        reference = f'''<div class="table-wrap"><table class="guide-table"><caption>Starting filters by race type · historical test: {period}</caption><thead><tr><th scope="col">Race type</th><th scope="col" class="num">Index at least</th><th scope="col" class="num">Yes at least</th><th scope="col" class="num">Past top picks matching / total</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p class="footnote">Each cutoff is the upper quartile (the point above roughly three quarters of past top picks), rounded up separately for Index and Yes. Use both together. These are descriptive starting points, not thresholds selected for profit or independently proven rules. Matching counts show the combination’s coverage, not winners. Groups with fewer than 100 usable top picks are omitted. This table updates with the published test data.</p>'''
    return '''<h3>A short guide to picking a few candidates</h3>
<p><strong>Start with the highest Index in each race.</strong> Then look for both a strong Index for that race type and a high Yes count. Use the table below as an initial screen, then inspect each horse’s factors. You do not need a selection in every race.</p>''' + reference + '''
<p><strong>Handicap or non-handicap?</strong> Compare like with like: the same Index cutoff is not equally selective across these groups. In handicaps, pay particular attention to Rating, Weight and Allowance together; a low weight alone is not an advantage, because handicapping allocates weight to balance ability (<a href="https://www.britishhorseracing.com/about/handicapping/" target="_blank" rel="noopener">BHA explanation</a>). In non-handicaps, check Prior runs carefully: a high score with little relevant form deserves more caution.</p>
<p><strong>Read the reasons behind the Yes count.</strong> Prefer relevant evidence for today’s distance, going and race type. On the Flat, check draw and course evidence where available; over hurdles and fences, check the horse’s record in that discipline and whether recent runs were completed. Look at trainer/jockey and partnership records, but check how many past runs support them. Several Yes factors can reflect overlapping evidence; ten Yes answers are not ten independent predictions.</p>
<p><strong>Check the competition and the price.</strong> A clear Index lead is more useful for separating candidates than a near tie, but the gap is not a calibrated winning probability. Index 70 estimates 70% of rivals beaten; it does not mean a 70% chance of winning. For a place shortlist, use Rank within places and check Places ÷ Runners: three places in six runners is different from three in sixteen. That fraction describes field coverage, not the horse’s place probability. Check actual each-way terms; 5/1 is the Success page’s staking convention, not an automatic value signal.</p>
<p><strong>Use Success to challenge the shortlist.</strong> Match race type, handicap status, Index, Yes and odds filters. Look at selections and profit %, not just win %. Small filtered samples can flatter a rule, and trying many cutoffs can find lucky patterns. Pick a simple rule and record its future results before treating it as established.</p>
<p class="footnote"><strong>Why the caution?</strong> Historical Index predictions were made with models trained before the test period. However, the rule deciding which factors qualify for Yes also checks results from that test period. Yes-filtered results—and these combinations—are therefore exploratory: they still need checking on new races whose results have not influenced the rule.</p>'''
