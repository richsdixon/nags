"""Chronological, market-independent PRB index. Run --help for reproducible options."""
from __future__ import annotations
import argparse
import gc
import hashlib
import json
import inspect
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo
from datetime import datetime

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor, Pool, __version__ as CATBOOST_VERSION
from scipy.stats import spearmanr

WINDOWS = {"recent": (180, 3), "medium": (730, 6), "long": (None, 20)}
FACTORS = {
    "Form": "Recent horse performance, finishes, beaten lengths and past market expectations",
    "Distance": "Horse record at this distance band",
    "Race type": "Horse record in this race type and handicap group",
    "Course": "Horse record at this course",
    "Going": "Horse record on this going",
    "Trainer": "Trainer overall, course, going and distance/type record",
    "Jockey": "Jockey overall, course, going and distance/type record",
    "Partnerships": "Horse–trainer, horse–jockey and trainer–jockey records",
    "Draw": "Relative stall and course/distance/going draw records",
    "Weight": "Carried weight relative to rivals and the horse's previous weights",
    "Allowance": "Jockey allowance and historical context",
    "Rating": "Official rating, relative rating and changes",
    "Freshness": "Days since previous appearance and performance by layoff band",
    "Age": "Horse age relative to rivals and age/type/distance record",
    "Aids": "Headgear, changes and horse/trainer records with these aids",
    "Race conditions": "Class, prize, field size, race name, age limit and season",
}
CONTEXTS = [
    ("horse", ["Horse"], "Form", 5),
    ("horse_distance", ["Horse", "DistGroup"], "Distance", 5),
    ("horse_type", ["Horse", "Race Group"], "Race type", 5),
    ("horse_segment", ["Horse", "segment"], "Distance", 5),
    ("horse_course", ["Horse", "Course"], "Course", 5),
    ("horse_going", ["Horse", "Going"], "Going", 5),
    ("trainer", ["Trainer"], "Trainer", 30),
    ("trainer_course", ["Trainer", "Course"], "Trainer", 20),
    ("trainer_going", ["Trainer", "Going"], "Trainer", 20),
    ("trainer_segment", ["Trainer", "segment"], "Trainer", 20),
    ("jockey", ["Jockey"], "Jockey", 30),
    ("jockey_course", ["Jockey", "Course"], "Jockey", 20),
    ("jockey_going", ["Jockey", "Going"], "Jockey", 20),
    ("jockey_segment", ["Jockey", "segment"], "Jockey", 20),
    ("horse_trainer", ["Horse", "Trainer"], "Partnerships", 8),
    ("horse_jockey", ["Horse", "Jockey"], "Partnerships", 8),
    ("trainer_jockey", ["Trainer", "Jockey"], "Partnerships", 25),
    ("draw_context", ["Course", "segment", "draw_band", "Going"], "Draw", 40),
    ("age_context", ["Age", "segment"], "Age", 40),
    ("weight_context", ["weight_band", "segment"], "Weight", 40),
    ("allow_context", ["Allow", "segment"], "Allowance", 40),
    ("rest_context", ["rest_band", "segment"], "Freshness", 40),
    ("aid_context", ["Aid", "segment"], "Aids", 40),
    ("horse_aid", ["Horse", "Aid"], "Aids", 8),
    ("trainer_aid", ["Trainer", "Aid", "Race Group"], "Aids", 25),
]


def log(message):
    print(time.strftime("%H:%M:%S"), message, flush=True)


def num(s):
    return pd.to_numeric(s, errors="coerce").astype("float64")


def clean_text(s, missing="Unknown"):
    return s.astype("string").str.normalize("NFKC").str.replace(r"\s+", " ", regex=True).str.strip().fillna(missing).replace("", missing)


def fractional_odds(s):
    """Source numeric odds are profit odds (e.g. .727 = 8/11), not decimal returns."""
    text = s.astype("string").str.lower().str.strip()
    value = num(text)
    split = text.str.extract(r"^(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)$")
    frac = num(split[0]) / num(split[1]).replace(0, np.nan)
    value = value.fillna(frac).mask(text.isin(["evs", "evens", "even"]), 1)
    return value.where(value.ge(0))


def distance_furlongs(series):
    text=series.astype('string').str.lower()
    for fraction,value in [('½','.5'),('¼','.25'),('¾','.75')]:text=text.str.replace(fraction,value,regex=False)
    miles=num(text.str.extract(r'(\d+(?:\.\d+)?)\s*m')[0]).fillna(0)
    furlongs=num(text.str.extract(r'(\d+(?:\.\d+)?)\s*f')[0]).fillna(0)
    yards=num(text.str.extract(r'(\d+(?:\.\d+)?)\s*y')[0]).fillna(0)
    result=miles*8+furlongs+yards/220
    return result.where(result.gt(0))


def load_data(path, as_of):
    d = pd.read_parquet(path)
    d.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in d.columns]
    required = {"RaceID", "Course", "RaceDate", "Time", "Race", "Type", "Class", "AgeLimit", "Prize", "Run", "Dist", "Going", "FPos", "TotalBtn", "No", "Horse", "Draw", "Odds", "Age", "Weight", "Favs", "Aid", "Trainer", "Jockey", "Allow", "OR", "Days", "Race Type + Handicap", "Race Group", "PRB", "Places", "DistGroup"}
    if required - set(d):
        raise ValueError(f"Missing columns: {sorted(required-set(d))}")
    audit = {"input_rows": len(d), "input_columns": list(d.columns)}
    d["Type"] = clean_text(d.Type)
    if not d.Type.isin(["Hist", "Today"]).all():
        raise ValueError("Unrecognised Type labels")
    d["RaceDate"] = pd.to_datetime(d.RaceDate).dt.normalize()
    if d.RaceDate.isna().any():
        raise ValueError("Missing race dates")
    td = d.loc[d.Type.eq("Today"), "RaceDate"].unique()
    if len(td) != 1:
        raise ValueError("Expected one date among Today rows")
    today = pd.Timestamp(td[0])
    if as_of and today != pd.Timestamp(as_of):
        raise ValueError(f"Today rows are dated {today.date()}, not requested {as_of}")
    audit["card_date"] = str(today.date())
    audit["system_date_london"] = str(datetime.now(ZoneInfo("Europe/London")).date())
    audit["date_matches_clock"] = audit["card_date"] == audit["system_date_london"]
    audit["historical_rows_on_or_after_card"] = int((d.Type.eq("Hist") & d.RaceDate.ge(today)).sum())
    d = d.loc[d.Type.eq("Today") | d.RaceDate.lt(today)].copy()
    key = ["Type", "RaceDate", "Course", "Time", "RaceID", "Horse"]
    audit["exact_duplicates_removed"] = int(d.duplicated().sum())
    d = d.drop_duplicates().copy()
    d["race_key"] = d.RaceDate.dt.strftime('%Y-%m-%d')+'|'+d.Course.astype(str)+'|'+d.Time.astype(str)+'|'+d.RaceID.astype(str)
    conflict = d.duplicated(key, keep=False)
    bad_races = d.loc[conflict, "race_key"].unique()
    if d.loc[conflict, "Type"].eq("Today").any():
        raise ValueError("Conflicting duplicate declarations on today's card")
    audit["conflicting_duplicate_races_removed"] = len(bad_races)
    audit["conflicting_duplicate_rows_removed"] = int(d.race_key.isin(bad_races).sum())
    d = d.loc[~d.race_key.isin(bad_races)].copy()
    d['distance_furlongs']=distance_furlongs(d.Dist)
    d['DistGroup_source']=d.DistGroup
    inferred=pd.cut(d.distance_furlongs,[0,7,8,10,13,16,20,24,np.inf],right=False,
        labels=['Sprint','7f','Mile','Middle','Long','Long2m','Long2m3','Long3m']).astype('string')
    missing_band=d.DistGroup.isna()|d.DistGroup.astype('string').str.strip().eq('')
    d['DistGroup_inferred']=missing_band & inferred.notna()
    d['DistGroup']=d.DistGroup.astype('string').mask(missing_band,inferred)
    audit['distance_bands_inferred_history']=int((d.Type.eq('Hist')&d.DistGroup_inferred).sum())
    audit['distance_bands_inferred_today']=int((d.Type.eq('Today')&d.DistGroup_inferred).sum())
    audit['distance_bands_still_missing']=int(d.DistGroup.isna().sum())
    for c in ["Horse", "Trainer", "Jockey", "Course", "Going", "Aid", "Race", "Race Group", "Race Type + Handicap", "DistGroup", "AgeLimit", "Dist", "Favs"]:
        d[c] = clean_text(d[c], "None" if c in ["Aid", "Favs"] else "Unknown")
    d["Going"] = d.Going.str.lower()
    d["segment"] = d["Race Group"] + " / " + d.DistGroup
    for c in ["Run", "Prize", "Draw", "Age", "Weight", "Allow", "OR", "Days", "Class", "Places", "TotalBtn", "FPos", "PRB"]:
        d[c] = num(d[c])
    d.loc[~d.Class.between(1, 7), "Class"] = np.nan
    d["Allow"] = d.Allow.fillna(0)
    d.loc[d.OR.le(0), "OR"] = np.nan
    d["odds_fractional"] = fractional_odds(d.Odds)
    d["reserve"] = d.Jockey.str.contains(r"\breserve\b", case=False, regex=True)
    audit["reserves"] = int((d.Type.eq("Today") & d.reserve).sum())
    # A result row must represent a complete field, with at least one winner.
    hist = d.Type.eq("Hist")
    info = d.loc[hist].groupby("race_key").agg(n=("Horse", "size"), declared=("Run", "first"), winners=("FPos", lambda x: x.eq(1).sum()))
    invalid = info.index[(info.n != info.declared) | (info.winners < 1) | (info.n < 2)]
    invalid_result = hist & (~d.PRB.between(0, 1) | d.FPos.isna())
    invalid = invalid.union(pd.Index(d.loc[invalid_result, "race_key"].unique()))
    audit["incomplete_or_invalid_result_races_removed"] = len(invalid)
    audit["incomplete_or_invalid_result_rows_removed"] = int(d.race_key.isin(invalid).sum())
    d = d.loc[~d.race_key.isin(invalid)].sort_values(["RaceDate", "race_key", "Horse"], kind="stable").reset_index(drop=True)
    # No outcome in Today can contribute to any feature, even if accidentally populated.
    d.loc[d.Type.eq("Today"), ["PRB", "FPos", "TotalBtn"]] = np.nan
    audit["historical_days_missing_fraction"] = float(d.loc[d.Type.eq("Hist"), "Days"].isna().mean())
    # Observed prior date, strictly before this calendar date (same-day races excluded).
    per_day = d.groupby(["Horse", "RaceDate"], sort=False, observed=True).size().reset_index(name="n")
    per_day = per_day.sort_values(["Horse", "RaceDate"])
    per_day["previous_date"] = per_day.groupby("Horse", sort=False).RaceDate.shift()
    per_day["computed_days"] = (per_day.RaceDate - per_day.previous_date).dt.days
    d = d.merge(per_day[["Horse", "RaceDate", "computed_days"]], on=["Horse", "RaceDate"], how="left", validate="many_to_one")
    # Use identical measurement historically and today; supplied Days are an audited comparison.
    d["rest_days"] = d.computed_days
    audit["today_days_disagree_with_observed_history"] = int((d.Type.eq("Today") & d.Days.notna() & d.computed_days.notna() & d.Days.ne(d.computed_days)).sum())
    active = ~d.reserve
    d["field_size"] = active.groupby(d.race_key).transform("sum").astype(float)
    for c, label in [("Weight", "weight"), ("OR", "rating"), ("Age", "age")]:
        d[f"{label}_relative"] = d[c] - d[c].where(active).groupby(d.race_key).transform("mean")
        d[f"{label}_rank"] = d[c].where(active).groupby(d.race_key).rank(ascending=False, pct=True)
    d["draw_relative"] = ((d.Draw - 1) / (d.field_size - 1)).where(d.Draw.gt(0)).clip(0, 1)
    d["draw_band"] = pd.cut(d.draw_relative, [-.01, .3333, .6667, 1.01], labels=["low", "middle", "high"]).astype("string").fillna("no_draw")
    d["weight_band"] = pd.cut(d.weight_relative, [-np.inf, -7, -2, 2, 7, np.inf], labels=["very_light", "light", "average", "heavy", "very_heavy"]).astype("string").fillna("Unknown")
    d["rest_band"] = pd.cut(d.rest_days, [-1, 7, 21, 45, 90, 180, np.inf], labels=["0-7", "8-21", "22-45", "46-90", "91-180", "181+"]).astype("string").fillna("Unknown")
    d["win"] = d.FPos.eq(1).astype(float).where(d.Type.eq("Hist"))
    d["place"] = d.FPos.le(d.Places).astype(float).where(d.Type.eq("Hist"))
    d["implied"] = 1 / (1 + d.odds_fractional)
    d["market_share"] = d.implied.where(active) / d.implied.where(active).groupby(d.race_key).transform("sum")
    expected = np.full(len(d), np.nan)
    implied = d.implied.to_numpy()
    # Bradley–Terry pairwise expectation from odds; used only AFTER this race in horse history.
    for ix in d.groupby("race_key", sort=False).indices.values():
        a = implied[ix]
        if np.isfinite(a).all() and len(a)>1:
            pair = a[:, None] / (a[:, None] + a[None, :])
            expected[ix] = (pair.sum(axis=1)-.5)/(len(a)-1)
    d["market_expected_prb"] = expected
    d["market_residual"] = d.PRB-d.market_expected_prb
    d["fav_flag"] = d.Favs.str.contains("fav",case=False).astype(float)
    d["beaten_per_furlong"] = d.TotalBtn / d.distance_furlongs
    d["finish_fraction"] = d.FPos/d.Run
    audit["historical_rows_used"] = int(d.Type.eq("Hist").sum())
    audit["today_rows"] = int(d.Type.eq("Today").sum())
    audit["historical_races_used"] = d.loc[d.Type.eq("Hist"), "race_key"].nunique()
    audit['distance_bands_inferred_history']=int((d.Type.eq('Hist')&d.DistGroup_inferred).sum())
    audit['distance_bands_inferred_today']=int((d.Type.eq('Today')&d.DistGroup_inferred).sum())
    audit['distance_bands_still_missing']=int(d.DistGroup.eq('Unknown').sum())
    audit["date_range"] = [str(d.RaceDate.min().date()), str(d.loc[d.Type.eq("Hist"),"RaceDate"].max().date())]
    return d, audit


def history_bounds(dates, lookback_days, max_runs):
    """Bounds exclude all results from the current date; optional last-N prior rows."""
    upper = np.searchsorted(dates, dates, side="left")
    lower = np.zeros(len(dates), dtype=int) if lookback_days is None else np.searchsorted(dates, dates-lookback_days, side="left")
    if max_runs is not None:
        lower = np.maximum(lower, upper-max_runs)
    return lower, upper


def prior_aggregates(d, keys, values, days, max_runs=None):
    """Vectorised cumulative sums within entity; O(rows) storage, no outcome encodings from future rows."""
    dates = d.RaceDate.to_numpy().astype("datetime64[D]").astype("int64")
    codes=d.groupby(keys,sort=False,observed=True,dropna=False).ngroup().to_numpy(dtype=np.int64)
    order=np.lexsort((dates,codes))
    groups=codes[order]
    sorted_dates=dates[order]
    # Scalar composite keys preserve (entity, date) order. Padding by the window
    # prevents a lower-bound date from crossing into the previous entity's keys.
    padding=days or 0
    base=int(sorted_dates.min())-padding
    span=int(sorted_dates.max())-base+1
    lookup=groups*span+(sorted_dates-base)
    hi=np.searchsorted(lookup,lookup,side='left')
    start_indices=np.flatnonzero(np.r_[True,groups[1:]!=groups[:-1]])
    starts=np.repeat(start_indices,np.diff(np.r_[start_indices,len(groups)]))
    lo=starts if days is None else np.searchsorted(lookup,lookup-days,side='left')
    if max_runs is not None:lo=np.maximum(lo,hi-max_runs)
    a=d[values].to_numpy(dtype=float)[order]
    valid=np.isfinite(a)
    sums=np.vstack([np.zeros((1,len(values))),np.cumsum(np.nan_to_num(a),axis=0)])
    counts=np.vstack([np.zeros((1,len(values))),np.cumsum(valid,axis=0)])
    n=counts[hi]-counts[lo]
    total=sums[hi]-sums[lo]
    means=np.divide(total,n,out=np.full_like(total,np.nan),where=n>0)
    inverse=np.empty(len(order),dtype=int);inverse[order]=np.arange(len(order))
    result={v:means[inverse,j].astype(np.float32) for j,v in enumerate(values)}
    support=n[inverse,0].astype(np.float32)
    return result, support


def make_features(d, window):
    days, runs = WINDOWS[window]
    columns, families = {}, {}
    def add(name, value, family):
        columns[name] = value
        families[name] = family
    numerical = {
        "Class":"Race conditions", "Prize":"Race conditions", "field_size":"Race conditions", "Places":"Race conditions",
        "Draw":"Draw", "draw_relative":"Draw", "Age":"Age", "age_relative":"Age", "age_rank":"Age",
        "Weight":"Weight", "weight_relative":"Weight", "weight_rank":"Weight", "Allow":"Allowance",
        "OR":"Rating", "rating_relative":"Rating", "rating_rank":"Rating", "rest_days":"Freshness", "distance_furlongs":"Distance",
    }
    for name, family in numerical.items():
        add(name, d[name].astype("float32"), family)
    cats = {
        "Course":"Course", "Going":"Going", "Aid":"Aids", "Horse":"Form", "Trainer":"Trainer", "Jockey":"Jockey",
        "Race Group":"Race type", "Race Type + Handicap":"Race type", "DistGroup":"Distance", "segment":"Race type",
        "AgeLimit":"Race conditions", "Race":"Race conditions", "Dist":"Distance", "rest_band":"Freshness", "draw_band":"Draw",
    }
    for name, family in cats.items():
        add(name, d[name].astype(str), family)
    add("month", d.RaceDate.dt.month.astype("float32"), "Race conditions")
    add("year", d.RaceDate.dt.year.astype("float32"), "Race conditions")
    tm = d.Time.astype(str).str.zfill(4)
    add("scheduled_minutes", (num(tm.str[:2])*60 + num(tm.str[2:])).astype("float32"), "Race conditions")
    add("aid_first_use", d.Aid.str.contains("1").astype("float32"), "Aids")
    for token in ["maiden", "novice", "listed", "grade", "group", "claiming", "apprentice", "amateur"]:
        add("race_"+token, d.Race.str.contains(token,case=False).astype("float32"), "Race conditions")
    for prefix, keys, family, shrink in CONTEXTS:
        cap = runs if keys[0] == "Horse" else None
        means, n = prior_aggregates(d, keys, ["PRB", "win", "place"], days, cap)
        add(prefix+"_n", n, family)
        # Fixed neutral priors, rather than full-sample target means.
        for v, prior in [("PRB", .5), ("win", .1), ("place", .3)]:
            add(prefix+"_"+v, (np.nan_to_num(means[v],nan=prior)*n + shrink*prior)/(n+shrink), family)
    vals = ["PRB", "TotalBtn", "beaten_per_furlong", "finish_fraction", "Weight", "OR", "Class", "distance_furlongs", "odds_fractional", "fav_flag", "market_residual"]
    # Today's result is missing, and per-race known quantities enter only through prior bounds.
    past, _ = prior_aggregates(d, ["Horse"], vals, days, runs)
    for v in vals:
        family = {"Weight":"Weight", "OR":"Rating", "Class":"Race conditions", "distance_furlongs":"Distance"}.get(v,"Form")
        add("past_"+v, past[v], family)
    for v, family in [("Weight","Weight"),("OR","Rating"),("Class","Race conditions"),("distance_furlongs","Distance")]:
        add(v+"_change", d[v].to_numpy()-past[v], family)
    x = pd.DataFrame(columns)
    for c in x.columns.difference(list(cats)):
        x[c] = pd.to_numeric(x[c], errors="coerce").astype("float32").fillna(-999)
    return x, list(cats), families


def model(iterations, threads):
    return CatBoostRegressor(iterations=iterations,depth=5,learning_rate=.07,border_count=128,loss_function="RMSE",l2_leaf_reg=8,
        random_seed=417,thread_count=threads,verbose=False,allow_writing_files=False,one_hot_max_size=12,
        max_ctr_complexity=1)


def save_model(m,path,signature):
    temporary=path.with_suffix('.tmp')
    m.save_model(str(temporary))
    temporary.replace(path)
    path.with_suffix('.json').write_text(json.dumps({'signature':signature,'parameters':m.get_params()},indent=2))


def reusable_model(path,signature):
    meta=path.with_suffix('.json')
    return path.exists() and meta.exists() and json.loads(meta.read_text()).get('signature')==signature


def fit_predict(x, d, cutoff, end, cats, iterations, threads):
    train = d.Type.eq("Hist") & d.RaceDate.lt(cutoff)
    valid = d.Type.eq("Hist") & d.RaceDate.ge(cutoff) & d.RaceDate.lt(end)
    m = model(iterations,threads)
    m.fit(x.loc[train],d.loc[train,"PRB"],cat_features=cats)
    return m, valid, m.predict(x.loc[valid])


def race_center(values, race_keys):
    s = pd.Series(values, index=race_keys.index)
    return (s-s.groupby(race_keys).transform("mean")).to_numpy()


def metrics(d, pred):
    if len(d)==0:
        return {}
    z = d[["race_key","PRB","win","market_share"]].copy()
    z["prediction"] = pred
    picked = z.loc[z.groupby("race_key").prediction.idxmax()]
    market = z.dropna(subset=["market_share"])
    market_picks = market.loc[market.groupby("race_key").market_share.idxmax()]
    result={"runners":len(z),"races":z.race_key.nunique(),"prb_rmse":float(np.sqrt(np.mean((z.PRB-pred)**2))),
        "prb_mae":float(np.mean(abs(z.PRB-pred))),"neutral_prb_rmse":float(np.sqrt(np.mean((z.PRB-.5)**2))),
        "top_pick_win_rate":float(picked.win.mean()),"market_favourite_win_rate":float(market_picks.win.mean()),
        "top_pick_mean_prb":float(picked.PRB.mean()),"market_favourite_mean_prb":float(market_picks.PRB.mean()),
        "market_races":market.race_key.nunique(),"spearman":float(spearmanr(z.PRB,pred).statistic)}
    if 'OR' in d:
        z['OR']=d.OR
        complete=z.OR.notna().groupby(z.race_key).transform('all')
        rated=z.loc[complete].copy()
        result['fully_rated_races']=rated.race_key.nunique()
        if len(rated):
            top_or=rated.loc[rated.OR.eq(rated.groupby('race_key').OR.transform('max'))]
            top_model=rated.loc[rated.groupby('race_key').prediction.idxmax()]
            # Averaging ties describes a random selection among joint top ratings.
            result['top_OR_win_rate_fully_rated']=float(top_or.groupby('race_key').win.mean().mean())
            result['top_OR_mean_prb_fully_rated']=float(top_or.groupby('race_key').PRB.mean().mean())
            result['model_win_rate_fully_rated']=float(top_model.win.mean())
            result['model_mean_prb_fully_rated']=float(top_model.PRB.mean())
    return result


def select_windows(tune, predictions):
    errors = pd.DataFrame({w:(p-tune.PRB.to_numpy())**2 for w,p in predictions.items()})
    errors["segment"] = tune.segment.to_numpy()
    global_mse = errors.drop(columns="segment").mean()
    rows=[]
    for segment,g in errors.groupby("segment"):
        # 1,000-runner regularisation towards pooled validation error for small groups.
        shrunk = (g.drop(columns="segment").sum()+1000*global_mse)/(len(g)+1000)
        winner = shrunk.idxmin()
        rows.append({"segment":segment,"selected_window":winner,"tuning_runners":len(g),**{w+"_rmse":float(np.sqrt(g[w].mean())) for w in WINDOWS},
            "selection_rule":"group MSE shrunk by 1,000 pooled runners","days":WINDOWS[winner][0],"horse_races":WINDOWS[winner][1]})
    return pd.DataFrame(rows), global_mse.idxmin()


def permutation_evidence(m, x, d, families, seed):
    """One joint within-race shuffle per family. Evidence is predictive, not causal."""
    rng = np.random.default_rng(seed)
    baseline = m.predict(x)
    losses = (baseline-d.PRB.to_numpy())**2
    # Fixed row shuffle shared by all columns of a family; keep course/field/race context coherent.
    permutation = np.arange(len(d))
    for ix in d.groupby("race_key",sort=False).indices.values():
        permutation[ix] = rng.permutation(ix)
    rows=[]
    for family in FACTORS:
        cols = [c for c in x if families[c]==family]
        altered = x.copy()
        altered[cols] = x.iloc[permutation][cols].to_numpy()
        delta = (m.predict(altered)-d.PRB.to_numpy())**2-losses
        race_delta = pd.DataFrame({"race":d.race_key.to_numpy(),"delta":delta}).groupby("race").delta.mean()
        rows.append({"factor":family,"delta_mse":float(race_delta.mean()),"standard_error":float(race_delta.std()/np.sqrt(len(race_delta))),"races":len(race_delta)})
    return rows


def write_notes(out, audit, report, selection, importance, families):
    top = importance.groupby("factor").importance.sum().sort_values(ascending=False).head(8)
    score=report['test']
    rating_note=''
    if score.get('fully_rated_races',0):
        rating_note=(f"On {score['fully_rated_races']:,} test races with an official rating for every runner, the model's top horse achieved mean PRB "
            f"{score['model_mean_prb_fully_rated']:.3f}, versus {score['top_OR_mean_prb_fully_rated']:.3f} for the top official rating. "
            f"Corresponding winner rates: {score['model_win_rate_fully_rated']:.1%} and {score['top_OR_win_rate_fully_rated']:.1%}. "
            "Joint top official ratings are averaged within each race, representing a random choice among ties. This is a matched-field comparison; unrated fields are excluded.")
    notes = f'''# Horse index — iteration 1

Card date: **{audit['card_date']}**. `Type == Today` is authoritative; `--as-of` optionally verifies the date. London clock at execution: {audit['system_date_london']} (match: {audit['date_matches_clock']}).

## What the number means

`Index = 100 × clip(predicted PRB, 0, 1)`. PRB is percentage of rivals beaten, so 70 means a model expectation of beating about 70% of the field. It is **not a win probability**. Rank is within each race; reserves receive provisional scores but are excluded from rank, field comparisons and leader selection. No staking or profitability claim is made.

## Learning and validation

A CatBoost regression (depth 5, learning rate 0.07, 128 numeric borders, L2 8) learns nonlinear relationships and interactions, including `DistGroup × Race Group`, from every eligible historical row. All six race groups share a pooled model: segments have their own historical contexts and validation-selected lookbacks, rather than unreliable separate models for tiny groups. The repeated `Race Type + Handicap` column is also supplied. Three candidate models use entity records from: recent = 180 days / last 3 horse appearances; medium = 730 days / last 6; long = all prior dates / last 20. Non-horse contexts use the time horizon without a last-N cap. Model training always uses all eligible prior training rows; horizon selection limits form/context memory, not the training corpus. A last-20 cap is a search boundary, not proof that older horse runs have no value.

Models trained before {report['tuning_start']} predict the tuning year up to {report['test_start']}. Group squared error, shrunk towards pooled error with 1,000 runners, chooses the window. Models then trained before {report['test_start']} predict the untouched test period through {audit['date_range'][1]}. Window choices never use test results. When an early-year card has fewer than 1,000 results in the current year, the pipeline uses the preceding full rolling year as the test period and the year before it for tuning. Production models needed by today's segments are finally fitted to all eligible history through {audit['date_range'][1]}. Features for each held-out race may use earlier results within that period; models/selection remain frozen. This represents a sequential daily forecast with known previous-day results, not a forecast of the whole year on January 1.

Test PRB RMSE: **{report['test']['prb_rmse']:.4f}**, neutral 0.5 predictor: **{report['test']['neutral_prb_rmse']:.4f}**. Model top-ranked winner rate: **{report['test']['top_pick_win_rate']:.1%}**; historical market-favourite rate: **{report['test']['market_favourite_win_rate']:.1%}**. Market odds may be starting prices, so that comparison has a later information advantage. Metrics are predictive diagnostics, not a return-on-investment backtest. Full group metrics, tuning results and feature importance are in `tables/`.

{rating_note}

`tables/today_features.csv` contains the exact predictor values supplied to the selected model for every card runner. `tables/factor_profile_by_group.csv` summarises today's absolute contribution sizes and yes fractions by distance/type group; it describes current-card attribution, not separately validated predictive importance for that group.

## Predictor coverage

Every supplied column is handled, but identifiers and outcomes are not legitimate same-race predictors:

| Source | Treatment |
| --- | --- |
| RaceID | Date + course + time + ID form a race key for grouping, audit and output; never fitted numerically. |
| Type | Historical/training vs card partition only. |
| RaceDate, Time | Chronological cutoff; calendar month/year and scheduled minutes as race context. |
| Course, Race, Class, AgeLimit, Prize, Run, Dist, Going, Race Type + Handicap, Race Group, DistGroup, Places | Pre-race features, with context records and nonlinear interactions. Run uses active declarations for today's field, excluding explicitly named reserves. Invalid class 0/47/50 becomes missing. Race name is categorical plus maiden/novice/graded/etc indicators. |
| Horse, Trainer, Jockey | Categorical identities plus strictly prior entity and combination performance. No fuzzy name matching. |
| Draw | Raw/relative stall and course × segment × going × stall-third history. |
| Age, Weight, Allow, OR | Numeric, field-relative age/weight/rating and ranks; historical weight/rating changes; segment-conditioned age, weight and allowance records. Weight is taken as carried lbs as supplied; allowance is separate, not subtracted a second time. Missing allowance assumes zero. |
| Aid | Normalised whitespace; current code, first-use marker, horse-with-aid, trainer-with-aid and aid-in-segment history. |
| Days | Reconstructed from prior observed horse dates for both train and card because history is almost entirely missing. Supplied card Days is exported for comparison, not substituted into the trained feature. Missing history remains missing. |
| FPos, TotalBtn, PRB | PRB is target; finishing position, placed/win flags and beaten lengths enter only strictly prior horse records. TotalBtn is treated as supplied beaten lengths; integer rounding and source ambiguity limit precision. It is also scaled per furlong. |
| Odds, Favs | Only prior horse average odds, favourite flag and performance minus odds-implied pairwise PRB enter the primary index. Current odds are a separate card/CSV market comparison. Numeric source odds are fractional profit odds (decimal return = 1 + value); fractional strings and evens also supported. Favs is an historical first/second-favourite indicator; today's market rank is computed from available odds. |
| No | Saddlecloth number is displayed and used for identification, not fitted: it often encodes weight/rating ordering and is not an independent performance measurement. |

For horse, distance, race group, distance × race group, course, going, trainer, jockey, trainer/course, trainer/going, trainer/segment, jockey/course, jockey/going, jockey/segment, horse/trainer, horse/jockey, trainer/jockey, draw context, age context, weight context, allowance context, rest context and headgear contexts, we compute prior PRB, win/place rates and support. Horse contexts shrink towards fixed PRB 0.5/win 0.1/place 0.3 priors using 5–8 pseudo-runners; larger contexts use 20–40. These are regularisers, not estimates of the race's win probability. Counts accompany rates so the model can learn their reliability. Unknown categories are explicit; missing numbers use -999, outside normal ranges.

## What “Yes” means

The factor table groups exact CatBoost SHAP contributions into 16 readable families. Contributions sum to the raw prediction minus the model baseline. Each factor's contribution is centred across active rivals in that race; a positive number is a comparative advantage measured in PRB index points. It does not prove a causal effect (in particular for weight, rating, jockey and trainer).

“Yes” requires a positive race-relative contribution above 0.10 index points and held-out evidence: jointly shuffling that family's runner features within held-out races must worsen mean squared error by more than 1.96 race-level standard errors in **both** tuning and test periods. Minimum context support is also required: form 2 runs; horse distance/course/going/type 1; trainer/jockey 20; partnerships 3; draw 30; aids 10. Where a family has several contexts, support is the maximum of its context counts, not their overlapping sum. Rating, weight, age, allowance, freshness and general race-condition families have no additional context minimum because they also contain direct pre-race measurements. The diagnostic uses up to 1,200 complete, reproducibly sampled races per window/period. Evidence is pooled across the segments assigned that window, not asserted separately for every small segment. “No” means no demonstrated advantage under this rule; the reason distinguishes unfavourable contribution, unvalidated predictor, insufficient context and reserve status. No does not necessarily mean harmful. SHAP attribution is model-specific and correlated families can share importance. The evidence checks are exploratory, use one permutation, and have no multiple-testing correction. The reported test score measures the unchanged index; the test-informed explanation labels need confirmation on a future holdout.

Rating, weight, age, draw and freshness cannot receive Yes when the corresponding current measurement is unavailable, even if the model assigns a positive contribution to missingness.

Top model importance families: {', '.join(top.index)}. Model importance measures split/prediction contribution, not independent or causal significance.

## Data hygiene and limitations

Input: {audit['input_rows']:,} rows. Exact duplicates removed: {audit['exact_duplicates_removed']:,}; conflicting-duplicate races removed: {audit['conflicting_duplicate_races_removed']:,}; incomplete/invalid result races removed: {audit['incomplete_or_invalid_result_races_removed']:,}. Eligible history: {audit['historical_rows_used']:,} runners in {audit['historical_races_used']:,} races. Card: {audit['today_rows']} rows including {audit['reserves']} explicitly labelled reserves. Dead heats with multiple winners are retained. Historical fields must have unique horses, matching Run and at least one winner; no attempts are made to invent missing results. Original non-finisher codes have already been converted to numeric last positions in the source and cannot be recovered.

Missing distance bands were recovered for {audit['distance_bands_inferred_history']:,} historical and {audit['distance_bands_inferred_today']} card runners. Existing supplied bands are preserved. Missing values use parsed miles/furlongs/yards and the observed source boundaries: Sprint below 7f; 7f from 7 to below 8; Mile 8 to below 10; Middle 10 to below 13; Long 13 to below 16; Long2m 16 to below 20; Long2m3 20 to below 24; new Long3m 24f and above. The original band is retained as `DistGroup_source` and imputation is flagged. Remaining unresolved bands: {audit['distance_bands_still_missing']}. Thus three-mile-and-further races are explicitly modelled as a distance group.

All history bounds end strictly before the prediction date, including same-day trainer/jockey records. Prior sums never see future records. Historic race fields are assumed to describe actual runners; a pre-race declared field may differ. Names are exact after whitespace normalisation, so spelling changes/syndicate changes can fragment histories. No pedigree, sectional time, speed, track configuration, weather or paddock information is available. There is no proof of the timestamp at which historical race attributes, ratings, going or market data were captured. Source quality and the finite candidate horizon grid limit conclusions. The file spans a long period; backtest stability is shown by segment but should also be checked on future real daily snapshots. Reserves require rerunning the pipeline if promoted and withdrawn horses must be removed in the source. Snapshot odds coverage can be incomplete; market shares use available odds and are not calibrated win probabilities.

## Reproduce / update

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python horse_index.py --input dildex2.parquet --output . --as-of {audit['card_date']}
python -m http.server 8000
```

Open `dildex2.html` directly or via the local server (`index.html` redirects there). All card data is embedded, so direct file viewing works. Updating is a manual rerun after replacing the parquet; publication is not automatically scheduled. Dependencies actually used are recorded in `run_manifest.json` and `requirements-lock.txt`; a new environment may produce slightly different models. Caches and model binaries are local/ignored; data SHA-256 and feature source hash invalidate feature caches, and model parameters also invalidate fitted-model caches. `--rebuild` forces a fresh run. `--iterations` and `--threads` control runtime. This run used {report['iterations']} trees and seed 417. `tests/test_index.py` checks same-date/future exclusion, odds and distance conversion, entity isolation, quarantine and chronology/window selection contracts. No original parquet or fitted model is published.
'''
    (out/"notes.md").write_text(notes)
    pd.DataFrame([{"feature":c,"factor":f} for c,f in families.items()]).to_csv(out/"tables/feature_dictionary.csv",index=False)


def refresh_training(d,out,model_dir,bundle,signature,dates,args,get_features,history_sha,source_hash,model_parameters,trained_models):
    from history_cache import save_training_bundle
    tune_start,test_start,anchor=dates
    hist=d.Type.eq('Hist')
    tune_mask=hist&d.RaceDate.ge(tune_start)&d.RaceDate.lt(test_start)
    test_mask=hist&d.RaceDate.ge(test_start)&d.RaceDate.lt(anchor)
    if min(tune_mask.sum(),test_mask.sum())<1000:
        raise ValueError('Need at least 1,000 tuning and test runners; not enough historical validation data')
    tune=d.loc[tune_mask].reset_index(drop=True);test=d.loc[test_mask].reset_index(drop=True)
    log(f'Historical validation: {len(tune):,} tuning and {len(test):,} test runners; fixed through {(anchor-pd.Timedelta(days=1)).date()}')
    predictions={'tune':{},'test':{}}
    for window in WINDOWS:
        x,cats,families=get_features(window)
        for phase,cut,end in [('tune',tune_start,test_start),('test',test_start,anchor)]:
            mp=model_dir/(window+'_'+phase+'.cbm')
            pp=out/'.cache'/(signature+'_'+window+'_'+phase+'.npy')
            if not args.rebuild and reusable_model(mp,signature) and pp.exists():
                predictions[phase][window]=np.load(pp);log(f'Reusing {window} / {phase} checkpoint')
            else:
                log(f'Training {window} / {phase}')
                m,mask,pred=fit_predict(x,d,cut,end,cats,args.iterations,args.threads)
                predictions[phase][window]=pred;save_model(m,mp,signature);np.save(pp,pred)
                trained_models.append(window+'_'+phase);del m;gc.collect()
        del x;gc.collect()
    selection,default=select_windows(tune,predictions['tune'])
    lookup=selection.set_index('segment').selected_window.to_dict()
    selection.to_csv(out/'tables/lookback_selection.csv',index=False)
    blended={}
    for phase,frame in [('tune',tune),('test',test)]:
        chosen=frame.segment.map(lookup).fillna(default)
        blended[phase]=np.array([predictions[phase][w][i] for i,w in enumerate(chosen)])
    report={'tuning_start':str(tune_start.date()),'test_start':str(test_start.date()),'iterations':args.iterations,
        'default_window':default,'trained_as_of':str(anchor.date()),'history_end':str((anchor-pd.Timedelta(days=1)).date()),
        'tune':metrics(tune,blended['tune']),'test':metrics(test,blended['test'])}
    log(f"Untouched test: {json.dumps(report['test'])}")
    groups=[{'segment':seg,'window':lookup.get(seg,default),**metrics(test.iloc[ix],blended['test'][ix])} for seg,ix in test.groupby('segment').indices.items()]
    pd.DataFrame(groups).to_csv(out/'tables/validation_by_group.csv',index=False)
    pd.DataFrame([{'phase':phase,**report[phase]} for phase in ['tune','test']]).to_csv(out/'tables/validation_summary.csv',index=False)
    production_windows=set(lookup.values())|{default}
    evidence=[];importance=[]
    for window in WINDOWS:
        x,cats,families=get_features(window)
        for phase,frame,mask in [('tune',tune,tune_mask),('test',test,test_mask)]:
            assigned=frame.segment.map(lookup).fillna(default).eq(window)
            keys=frame.loc[assigned,'race_key'].drop_duplicates()
            if not len(keys):continue
            selected=keys.sample(n=min(1200,len(keys)),random_state=417)
            take=frame.race_key.isin(selected)
            xv=x.loc[mask].reset_index(drop=True).loc[take].reset_index(drop=True)
            dv=frame.loc[take].reset_index(drop=True)
            m=CatBoostRegressor();m.load_model(str(model_dir/(window+'_'+phase+'.cbm')))
            log(f'Checking factor evidence {window} / {phase}: {dv.race_key.nunique()} races')
            evidence.extend({'window':window,'phase':phase,**row} for row in permutation_evidence(m,xv,dv,families,417))
            del m,xv,dv;gc.collect()
        if window in production_windows:
            mp=model_dir/(window+'_production.cbm')
            if not args.rebuild and reusable_model(mp,signature):
                log(f'Reusing production {window} model');m=CatBoostRegressor();m.load_model(str(mp))
            else:
                log(f'Training production {window} model')
                m=model(args.iterations,args.threads);m.fit(x.loc[hist],d.loc[hist,'PRB'],cat_features=cats)
                save_model(m,mp,signature);trained_models.append(window+'_production')
            importance.extend({'window':window,'feature':c,'factor':families[c],'importance':float(value)}
                for c,value in zip(x.columns,m.get_feature_importance(type='PredictionValuesChange')))
            del m;gc.collect()
        del x;gc.collect()
    evidence=pd.DataFrame(evidence)
    evidence['positive_evidence']=evidence.delta_mse.gt(1.96*evidence.standard_error)
    evidence.to_csv(out/'tables/factor_validation.csv',index=False)
    pd.DataFrame(importance).to_csv(out/'tables/feature_importance.csv',index=False)
    pd.DataFrame([{'feature':c,'factor':f} for c,f in families.items()]).to_csv(out/'tables/feature_dictionary.csv',index=False)
    test_out=test[['RaceDate','RaceID','race_key','Course','Time','Horse','segment','PRB','win','market_share']].copy()
    test_out['predicted_prb']=blended['test']
    test_out.to_csv(out/'tables/test_predictions.csv.gz',index=False,compression='gzip')
    state={'signature':signature,'history_sha256':history_sha,'feature_source_sha256':source_hash,'report':report,
        'required_models':[window+'_production.cbm' for window in sorted(production_windows)],
        'model_parameters':model_parameters,'families':families,'cats':cats,
        'historical_rows':int(hist.sum()),'trained_as_of':str(anchor.date())}
    save_training_bundle(bundle,out,state)
    return state


def run(args):
    from render_card import render
    from history_cache import (history_identity,validation_dates,training_identity,cached_training,
        restore_training_tables,adopt_legacy_models)
    start_time=time.monotonic()
    out=Path(args.output).resolve()
    for directory in [out,out/'tables',out/'models',out/'.cache']:directory.mkdir(parents=True,exist_ok=True)
    fingerprint=hashlib.sha256(Path(args.input).read_bytes()).hexdigest()
    history_sha=history_identity(args.input,args.as_of)
    feature_code=''.join(inspect.getsource(f) for f in [num,clean_text,fractional_odds,distance_furlongs,load_data,history_bounds,prior_aggregates,make_features])+repr(CONTEXTS)+repr(WINDOWS)
    source_hash=hashlib.sha256(feature_code.encode()).hexdigest()
    cache_id=fingerprint[:12]+'_'+source_hash[:12]
    model_parameters=model(args.iterations,args.threads).get_params()
    normalized=out/'.cache'/(cache_id+'_data.parquet')
    if normalized.exists() and not args.rebuild:
        d=pd.read_parquet(normalized);audit=json.loads(normalized.with_suffix('.json').read_text())
    else:
        log('Auditing and normalising source')
        d,audit=load_data(args.input,args.as_of);d.to_parquet(normalized,index=False)
        normalized.with_suffix('.json').write_text(json.dumps(audit,indent=2))
    audit['system_date_london']=str(datetime.now(ZoneInfo('Europe/London')).date())
    audit['date_matches_clock']=audit['card_date']==audit['system_date_london']
    card_date=pd.Timestamp(audit['card_date'])
    if args.as_of and card_date!=pd.Timestamp(args.as_of):raise ValueError('Cached card date does not match --as-of')
    hist=d.Type.eq('Hist');today_mask=d.Type.eq('Today')
    today=d.loc[today_mask].reset_index(drop=True)
    dates=validation_dates(d)
    algorithm_code=''.join(inspect.getsource(f) for f in [model,fit_predict,select_windows,permutation_evidence,metrics])+repr(FACTORS)
    algorithm_sha=hashlib.sha256(algorithm_code.encode()).hexdigest()
    learning_code=algorithm_sha+inspect.getsource(validation_dates)+inspect.getsource(refresh_training)
    learning_sha=hashlib.sha256(learning_code.encode()).hexdigest()
    training_signature=training_identity(history_sha,source_hash,learning_sha,model_parameters,CATBOOST_VERSION,dates)
    model_dir=out/'models'/training_signature;model_dir.mkdir(exist_ok=True)
    bundle=out/'.cache'/('training_'+training_signature)
    previous={}
    if (out/'run_manifest.json').exists():previous=json.loads((out/'run_manifest.json').read_text())
    state=None if args.rebuild else cached_training(bundle,model_dir,training_signature)
    validation_reused=state is not None
    adopted=False;trained_models=[]
    if state:
        training_reason='unchanged_history'
        log(f'History unchanged ({history_sha[:12]}): reusing saved models, window choices and validation; scoring {len(today)} Today rows for {card_date.date()}')
        restore_training_tables(bundle,out)
    else:
        if args.rebuild:training_reason='forced_rebuild'
        elif previous.get('history_sha256') and previous['history_sha256']!=history_sha:training_reason='history_changed'
        elif previous.get('training_signature')==training_signature:training_reason='missing_training_artifact'
        elif previous.get('history_sha256')==history_sha:training_reason='model_settings_or_learning_code_changed'
        else:training_reason='first_history_registration'
        if not args.rebuild:
            adopted=adopt_legacy_models(out,d,source_hash,algorithm_sha,model_parameters,dates,training_signature,model_dir,log)
        log(f'Preparing historical training state: {training_reason}; history {history_sha[:12]}')
    feature_paths={}
    def get_features(window):
        fp=out/'.cache'/(cache_id+'_'+window+'.parquet');meta=fp.with_suffix('.json')
        if fp.exists() and meta.exists() and not args.rebuild:
            x=pd.read_parquet(fp);saved=json.loads(meta.read_text());cats=saved['cats'];families=saved['families']
        else:
            log(f'Building {window} strictly-prior features for the current card')
            x,cats,families=make_features(d,window);x.to_parquet(fp,index=False)
            meta.write_text(json.dumps({'cats':cats,'families':families}))
        feature_paths[window]=fp
        return x,cats,families
    if state is None:
        state=refresh_training(d,out,model_dir,bundle,training_signature,dates,args,get_features,history_sha,source_hash,model_parameters,trained_models)
        if adopted and not trained_models:training_reason='legacy_models_adopted'
    report=state['report'];families=state['families']
    selection=pd.read_csv(out/'tables/lookback_selection.csv')
    lookup=selection.set_index('segment').selected_window.to_dict()
    default=report['default_window']
    evidence=pd.read_csv(out/'tables/factor_validation.csv')
    reliable=evidence.groupby(['window','factor']).positive_evidence.agg(lambda a:len(a)==2 and a.all()).to_dict()
    importance=pd.read_csv(out/'tables/feature_importance.csv')
    choices=today.segment.map(lookup).fillna(default)
    feature_records=[];today_pred=np.full(len(today),np.nan);shap=np.zeros((len(today),len(FACTORS)))
    history_support=np.zeros(len(today));factor_support=np.zeros((len(today),len(FACTORS)))
    for window in sorted(choices.unique()):
        x,cats,families=get_features(window)
        take=choices.eq(window).to_numpy()
        mp=model_dir/(window+'_production.cbm')
        if not reusable_model(mp,training_signature):raise RuntimeError(f'Production model missing or incompatible: {mp}; rerun to repair the training cache')
        m=CatBoostRegressor();m.load_model(str(mp))
        log(f'Scoring Today with saved {window} model; {int(take.sum())} declarations')
        xt=x.loc[today_mask].reset_index(drop=True).loc[take]
        record=xt.reset_index(drop=True).copy();record.insert(0,'RaceID',today.loc[take,'RaceID'].to_numpy())
        record.insert(1,'race_key',today.loc[take,'race_key'].to_numpy());record.insert(2,'selected_window',window);feature_records.append(record)
        today_pred[take]=m.predict(xt,thread_count=args.threads)
        shap_values=m.get_feature_importance(Pool(xt,cat_features=cats),type='ShapValues',thread_count=args.threads)
        np.testing.assert_allclose(shap_values.sum(axis=1),today_pred[take],atol=1e-6)
        raw=shap_values[:,:-1]
        for j,family in enumerate(FACTORS):
            cols=[i for i,c in enumerate(x.columns) if families[c]==family]
            shap[take,j]=raw[:,cols].sum(axis=1)
            support_cols=[prefix+'_n' for prefix,_,f,_ in CONTEXTS if f==family]
            if support_cols:factor_support[take,j]=xt[support_cols].max(axis=1).to_numpy()
        history_support[take]=xt.horse_n.to_numpy()
        del m,x,xt,raw;gc.collect()
    if not np.isfinite(today_pred).all():raise RuntimeError('Not every declaration received a finite prediction')
    today["Index"]=(100*np.clip(today_pred,0,1)).round(2)
    today["Rank"]=today.Index.where(~today.reserve).groupby(today.race_key).rank(method="min",ascending=False).astype("Int64")
    today["Lookback"]=choices
    today["Prior_runs_in_window"]=history_support.astype(int)
    today["Market_rank"]=today.odds_fractional.where(~today.reserve).groupby(today.race_key).rank(method="min").astype("Int64")
    from factor_rules import yes_mask, MIN_SUPPORT, MEASUREMENT_FIELDS, MIN_EFFECT
    factor_rows=[]
    for j,f in enumerate(FACTORS):
        s=pd.Series(shap[:,j])
        contribution=(s-s.where(~today.reserve).groupby(today.race_key).transform("mean"))*100
        valid_flags=np.array([reliable.get((window,f),False) for window in today.Lookback])
        yes_flags=yes_mask(today,f,contribution.to_numpy(),factor_support[:,j],valid_flags)
        for i,row in today.iterrows():
            validated=reliable.get((row.Lookback,f),False)
            effect=float(contribution.iloc[i])
            reason="Positive comparative contribution" if effect>MIN_EFFECT else "No positive comparative contribution"
            if not validated: reason="Predictive family not confirmed in both holdouts"
            min_support=MIN_SUPPORT.get(f,0)
            if factor_support[i,j]<min_support:
                reason="Insufficient prior context runs in chosen window"
            observed_field=MEASUREMENT_FIELDS.get(f)
            if observed_field and pd.isna(row[observed_field]):
                reason="Current measurement unavailable"
            if row.reserve:reason="Reserve: provisional score"
            yes=bool(yes_flags[i])
            factor_rows.append({"RaceID":row.RaceID,"Course":row.Course,"Time":row.Time,"Horse":row.Horse,"factor":f,
                "In_favour":"Yes" if yes else "No","contribution_points":round(effect,3),"validated":bool(validated),"reason":reason,
                "window":row.Lookback,"prior_horse_runs":int(row.Prior_runs_in_window),"context_runs":int(factor_support[i,j])})
    factors=pd.DataFrame(factor_rows)
    pd.concat(feature_records,ignore_index=True).to_csv(out/'tables/today_features.csv',index=False)
    profile=factors.merge(today[['RaceID','Horse','segment','reserve']],on=['RaceID','Horse'],validate='many_to_one')
    profile=profile.loc[~profile.reserve].copy()
    profile['absolute_points']=profile.contribution_points.abs()
    profile['yes']=profile.In_favour.eq('Yes').astype(float)
    profile.groupby(['segment','factor']).agg(mean_absolute_index_points=('absolute_points','mean'),
        fraction_in_favour=('yes','mean'),card_runners=('Horse','size')).reset_index().to_csv(out/'tables/factor_profile_by_group.csv',index=False)
    yes_counts=factors.groupby(["RaceID","Horse"]).In_favour.agg(lambda a:a.eq("Yes").sum())
    today["Factors_in_favour"]=[int(yes_counts.loc[(r.RaceID,r.Horse)]) for _,r in today.iterrows()]
    today=today.sort_values(["Course","Time","reserve","Rank","Horse"])
    today.to_csv(out/"tables/today_index.csv",index=False)
    factors.to_csv(out/"tables/today_factors.csv",index=False)
    wide=factors.pivot(index=["RaceID","Course","Time","Horse"],columns="factor",values="In_favour").rename(columns=lambda c:c+' in favour').reset_index()
    wide.to_csv(out/"tables/today_factors_yes_no.csv",index=False)
    (out/"tables/data_audit.json").write_text(json.dumps(audit,indent=2,default=str))
    import importlib.metadata as metadata
    training_details={'reused_models':not bool(trained_models),'validation_reused':validation_reused,
        'reason':training_reason,'models_trained':trained_models,'adopted_legacy_models':adopted,
        'trained_as_of':state['trained_as_of'],'history_last_date':audit['date_range'][1],
        'history_age_days':int((card_date-pd.Timestamp(audit['date_range'][1])).days)}
    manifest={'input_sha256':fingerprint,'history_sha256':history_sha,'feature_source_sha256':source_hash,
        'source_file_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'learning_source_sha256':learning_sha,'training_signature':training_signature,
        'model_parameters':state['model_parameters'],'card_date':audit['card_date'],'seed':417,
        'arguments':vars(args),'training':training_details,
        'packages':{p:metadata.version(p) for p in ['pandas','numpy','pyarrow','catboost','scipy']},'validation':report}
    (out/'run_manifest.json').write_text(json.dumps(manifest,indent=2,default=str))
    from success_report import write_success
    from success_yes import historical_yes_counts
    heldout_yes=historical_yes_counts(out,d,report,get_features,model_dir,training_signature,args.threads,FACTORS,CONTEXTS,log)
    write_success(out,d,report,yes_counts=heldout_yes)
    write_notes(out,audit,report,selection,importance,families)
    render(out,today,factors,report,audit)
    elapsed=time.monotonic()-start_time
    log(f'Complete: {out/"dildex2.html"}; {len(trained_models)} models fitted; {elapsed:.1f} seconds')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",default="dildex2.parquet")
    parser.add_argument("--output",default=".")
    parser.add_argument("--as-of",help="Require Today rows to match YYYY-MM-DD; otherwise use the file's card date")
    parser.add_argument("--iterations",type=int,default=220)
    parser.add_argument("--threads",type=int,default=4)
    parser.add_argument("--rebuild",action="store_true")
    args=parser.parse_args()
    run(args)


if __name__=="__main__":
    main()
