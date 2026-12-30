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


def prior_aggregates(d, keys, values, days, max_runs=None, cutoff=None):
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
    # Cap the form clock at the first held-out day, for both test and live rows.
    query_dates=sorted_dates if cutoff is None else np.minimum(sorted_dates, np.datetime64(cutoff, 'D').astype('int64'))
    query=groups*span+(query_dates-base)
    hi=np.searchsorted(lookup,query,side='left')
    start_indices=np.flatnonzero(np.r_[True,groups[1:]!=groups[:-1]])
    starts=np.repeat(start_indices,np.diff(np.r_[start_indices,len(groups)]))
    lo=starts if days is None else np.searchsorted(lookup,query-days,side='left')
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


def freeze_form_dates(d, cutoff):
    """Compute recency from the last start available before the held-out year."""
    eligible=d.RaceDate.lt(cutoff)&d.Type.eq('Hist')
    last=d.loc[eligible].groupby('Horse').RaceDate.max()
    held=d.RaceDate.ge(cutoff)
    d=d.copy()
    d.loc[held,'rest_days']=(d.loc[held,'RaceDate']-d.loc[held,'Horse'].map(last)).dt.days
    d['rest_band']=pd.cut(d.rest_days, [-1, 7, 21, 45, 90, 180, np.inf],
        labels=['0-7','8-21','22-45','46-90','91-180','181+']).astype('string').fillna('Unknown')
    return d


def make_features(d, window, cutoff=None):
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
        means, n = prior_aggregates(d, keys, ["PRB", "win", "place"], days, cap, cutoff)
        add(prefix+"_n", n, family)
        # Fixed neutral priors, rather than full-sample target means.
        for v, prior in [("PRB", .5), ("win", .1), ("place", .3)]:
            add(prefix+"_"+v, (np.nan_to_num(means[v],nan=prior)*n + shrink*prior)/(n+shrink), family)
    vals = ["PRB", "TotalBtn", "beaten_per_furlong", "finish_fraction", "Weight", "OR", "Class", "distance_furlongs", "odds_fractional", "fav_flag", "market_residual"]
    # Today's result is missing, and per-race known quantities enter only through prior bounds.
    past, _ = prior_aggregates(d, ["Horse"], vals, days, runs, cutoff)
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
    """Use the same current methodology guide for Markdown and HTML outputs."""
    from model_notes import write_readable_notes
    write_readable_notes(out, report, audit)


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
        'default_window':default,'trained_as_of':str(test_start.date()),'training_end':str((test_start-pd.Timedelta(days=1)).date()),
        'history_end':str(d.loc[hist,'RaceDate'].max().date()),'test_end':str((anchor-pd.Timedelta(days=1)).date()),
        'tuning_end':str((test_start-pd.Timedelta(days=1)).date()),
        'validation_policy':'rolling_12_months_frozen_form','yes_evidence_policy':'two_pretest_half_years',
        'tune':metrics(tune,blended['tune']),'test':metrics(test,blended['test'])}
    log(f"Untouched test: {json.dumps(report['test'])}")
    groups=[{'segment':seg,'window':lookup.get(seg,default),**metrics(test.iloc[ix],blended['test'][ix])} for seg,ix in test.groupby('segment').indices.items()]
    pd.DataFrame(groups).to_csv(out/'tables/validation_by_group.csv',index=False)
    pd.DataFrame([{'phase':phase,**report[phase]} for phase in ['tune','test']]).to_csv(out/'tables/validation_summary.csv',index=False)
    production_windows=set(lookup.values())|{default}
    evidence=[];importance=[]
    for window in WINDOWS:
        x,cats,families=get_features(window)
        for phase,begin,end in [('pretest_h1',tune_start,tune_start+pd.DateOffset(months=6)),
                                ('pretest_h2',tune_start+pd.DateOffset(months=6),test_start)]:
            frame=tune
            assigned=frame.segment.map(lookup).fillna(default).eq(window) & frame.RaceDate.ge(begin) & frame.RaceDate.lt(end)
            keys=frame.loc[assigned,'race_key'].drop_duplicates()
            if not len(keys):continue
            selected=keys.sample(n=min(1200,len(keys)),random_state=417)
            take=frame.race_key.isin(selected)
            xv=x.loc[tune_mask].reset_index(drop=True).loc[take].reset_index(drop=True)
            dv=frame.loc[take].reset_index(drop=True)
            m=CatBoostRegressor();m.load_model(str(model_dir/(window+'_tune.cbm')))
            log(f'Checking factor evidence {window} / {phase}: {dv.race_key.nunique()} races')
            evidence.extend({'window':window,'phase':phase,'validation_start':str(dv.RaceDate.min().date()),
                'validation_end':str(dv.RaceDate.max().date()),'model_training_end':str((tune_start-pd.Timedelta(days=1)).date()),
                **row} for row in permutation_evidence(m,xv,dv,families,417))
            del m,xv,dv;gc.collect()
        if window in production_windows:
            m=CatBoostRegressor();m.load_model(str(model_dir/(window+'_test.cbm')))
            importance.extend({'window':window,'feature':c,'factor':families[c],'importance':float(value)}
                for c,value in zip(x.columns,m.get_feature_importance(type='PredictionValuesChange')))
            del m;gc.collect()
        del x;gc.collect()
    evidence=pd.DataFrame(evidence)
    evidence['positive_evidence']=evidence.delta_mse.gt(1.96*evidence.standard_error)
    evidence.to_csv(out/'tables/factor_validation.csv',index=False)
    pd.DataFrame(importance).to_csv(out/'tables/feature_importance.csv',index=False)
    pd.DataFrame([{'feature':c,'factor':f} for c,f in families.items()]).to_csv(out/'tables/feature_dictionary.csv',index=False)
    for phase,frame in [('tune',tune),('test',test)]:
        predictions_out=frame[['RaceDate','RaceID','race_key','Course','Time','Horse','segment','PRB','win','market_share']].copy()
        predictions_out['predicted_prb']=blended[phase]
        predictions_out.to_csv(out/('tables/'+phase+'_predictions.csv.gz'),index=False,compression={'method':'gzip','mtime':0})
    state={'signature':signature,'history_sha256':history_sha,'feature_source_sha256':source_hash,'report':report,
        'required_models':[window+'_test.cbm' for window in WINDOWS],
        'model_parameters':model_parameters,'families':families,'cats':cats,
        'historical_rows':int((hist & d.RaceDate.lt(test_start)).sum()),'trained_as_of':report['trained_as_of']}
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
    feature_code=''.join(inspect.getsource(f) for f in [num,clean_text,fractional_odds,distance_furlongs,load_data,history_bounds,prior_aggregates,freeze_form_dates,make_features])+repr(CONTEXTS)+repr(WINDOWS)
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
    dates=validation_dates(d)
    d=freeze_form_dates(d,dates[1])
    today_mask=d.Type.eq('Today')
    today=d.loc[today_mask].reset_index(drop=True)
    algorithm_code=''.join(inspect.getsource(f) for f in [model,fit_predict,select_windows,permutation_evidence,metrics])+repr(FACTORS)
    algorithm_sha=hashlib.sha256(algorithm_code.encode()).hexdigest()
    import factor_rules
    learning_code=algorithm_sha+inspect.getsource(validation_dates)+inspect.getsource(refresh_training)+inspect.getsource(factor_rules)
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
    feature_cache_hits=set();feature_cache_built=set()
    def get_features(window):
        fp=out/'.cache'/(cache_id+'_'+str(dates[1].date())+'_'+window+'.parquet');meta=fp.with_suffix('.json')
        if fp.exists() and meta.exists() and not args.rebuild:
            feature_cache_hits.add(window)
            x=pd.read_parquet(fp);saved=json.loads(meta.read_text());cats=saved['cats'];families=saved['families']
        else:
            feature_cache_built.add(window)
            log(f'Building {window} strictly-prior features for the current card')
            x,cats,families=make_features(d,window,dates[1]);x.to_parquet(fp,index=False)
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
    from factor_rules import evidence_gate
    reliable=evidence_gate(evidence,report['test_start'])
    importance=pd.read_csv(out/'tables/feature_importance.csv')
    choices=today.segment.map(lookup).fillna(default)
    feature_records=[];today_pred=np.full(len(today),np.nan);shap=np.zeros((len(today),len(FACTORS)))
    history_support=np.zeros(len(today));factor_support=np.zeros((len(today),len(FACTORS)))
    for window in sorted(choices.unique()):
        x,cats,families=get_features(window)
        take=choices.eq(window).to_numpy()
        mp=model_dir/(window+'_test.cbm')
        if not reusable_model(mp,training_signature):raise RuntimeError(f'Frozen pre-test model missing or incompatible: {mp}; rerun to repair the training cache')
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
    from candidates import mark_top_picks
    today=mark_top_picks(today,today_pred)
    today["Index"]=(100*np.clip(today_pred,0,1)).round(2)
    today["Rank"]=today.Index.where(~today.reserve).groupby(today.race_key).rank(method="min",ascending=False).astype("Int64")
    today["Lookback"]=choices
    today["Prior_runs_in_window"]=history_support.astype(int)
    today["Market_rank"]=today.odds_fractional.where(~today.reserve).groupby(today.race_key).rank(method="min").astype("Int64")
    from success_yes import historical_yes_counts
    development_yes=historical_yes_counts(out,d,report,get_features,model_dir,training_signature,args.threads,FACTORS,CONTEXTS,log,phase='tune')
    yes_policy=development_yes.attrs['yes_policy']
    pd.DataFrame(yes_policy['records']).to_csv(out/'tables/yes_thresholds.csv',index=False)
    from yes_thresholds import calibrated_mask, centered_effects, threshold_values
    from factor_rules import MIN_SUPPORT, MEASUREMENT_FIELDS
    factor_rows=[]
    for j,f in enumerate(FACTORS):
        contribution=centered_effects(today,shap[:,j])
        cut=threshold_values(yes_policy,today.Lookback,f)
        valid_flags=np.array([reliable.get((window,f),False) for window in today.Lookback])
        yes_flags=calibrated_mask(today,f,contribution,factor_support[:,j],valid_flags,cut)
        for i,row in today.iterrows():
            validated=reliable.get((row.Lookback,f),False)
            effect=float(contribution[i])
            reason="Contribution above development threshold" if effect>cut[i] else "Contribution below development threshold"
            if not validated: reason="Predictive family not confirmed in both pre-test development halves"
            min_support=MIN_SUPPORT.get(f,0)
            if factor_support[i,j]<min_support:
                reason="Insufficient prior context runs in chosen window"
            observed_field=MEASUREMENT_FIELDS.get(f)
            if observed_field and pd.isna(row[observed_field]):
                reason="Current measurement unavailable"
            if row.reserve:reason="Reserve: provisional score"
            yes=bool(yes_flags[i])
            factor_rows.append({"RaceID":row.RaceID,"Course":row.Course,"Time":row.Time,"Horse":row.Horse,"factor":f,
                "In_favour":"Yes" if yes else "No","contribution_points":round(effect,3),"threshold_points":round(float(cut[i]),3),"validated":bool(validated),"reason":reason,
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
    today=today.sort_values(["Course","Time","reserve","Rank","Horse"],kind="stable")
    today.to_csv(out/"tables/today_index.csv",index=False)
    factors.to_csv(out/"tables/today_factors.csv",index=False)
    wide=factors.pivot(index=["RaceID","Course","Time","Horse"],columns="factor",values="In_favour").rename(columns=lambda c:c+' in favour').reset_index()
    wide.to_csv(out/"tables/today_factors_yes_no.csv",index=False)
    (out/"tables/data_audit.json").write_text(json.dumps(audit,indent=2,default=str))
    import importlib.metadata as metadata
    training_details={'reused_models':not bool(trained_models),'validation_reused':validation_reused,
        'reason':training_reason,'models_trained':trained_models,'adopted_legacy_models':adopted,
        'trained_as_of':state['trained_as_of'],'history_last_date':audit['date_range'][1],
        'training_end':report['training_end'],'training_rows':state['historical_rows'],
        'history_age_days':int((card_date-pd.Timestamp(audit['date_range'][1])).days)}
    manifest={'input_sha256':fingerprint,'history_sha256':history_sha,'feature_source_sha256':source_hash,
        'source_file_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'learning_source_sha256':learning_sha,'training_signature':training_signature,
        'model_parameters':state['model_parameters'],'card_date':audit['card_date'],'seed':417,
        'arguments':vars(args),'training':training_details,
        'packages':{p:metadata.version(p) for p in ['pandas','numpy','pyarrow','catboost','scipy']},'validation':report}
    (out/'run_manifest.json').write_text(json.dumps(manifest,indent=2,default=str))
    from success_report import write_success
    heldout_yes=historical_yes_counts(out,d,report,get_features,model_dir,training_signature,args.threads,FACTORS,CONTEXTS,log,policy=yes_policy)
    pd.DataFrame(development_yes.attrs['yes_diagnostics']+heldout_yes.attrs['yes_diagnostics']).to_csv(
        out/'tables/yes_factor_comparison.csv',index=False)
    from shortlist_rules import write_shortlist_rules
    write_shortlist_rules(out,d,report,development_yes)
    from candidate_review import build_review, write_review_candidates
    historical_dates=d.RaceDate.ge(dates[0]) & d.Type.eq('Hist')
    class_changes=d.loc[historical_dates,['race_key','Horse']].copy()
    assigned=d.loc[historical_dates,'segment'].map(lookup).fillna(default)
    for window in assigned.unique():
        if window not in feature_paths:
            x,_,_=get_features(window);del x
        column=pd.read_parquet(feature_paths[window],columns=['Class_change']).Class_change
        rows=assigned.index[assigned.eq(window)]
        class_changes.loc[rows,'Class_change']=column.loc[rows].replace(-999,np.nan)
    review=build_review(out,d,report,development_yes,heldout_yes,class_changes,history_sha)
    from yes_comparison import compare_policies
    comparison=compare_policies(out,d,report,development_yes,heldout_yes,class_changes,history_sha,review)
    today,candidate_summary=write_review_candidates(out,today,today_pred,{**review,'yes_comparison':comparison})
    manifest['yes_rule']={key:yes_policy[key] for key in ['percentile','minimum_reference','absolute_floor','development_end']}
    manifest['candidates']={'count':candidate_summary['count'],'thresholds_use_test':False,
        'qualification_uses_test':False,'candidate_review_signature':review['signature']}
    (out/'run_manifest.json').write_text(json.dumps(manifest,indent=2,default=str))
    today.to_csv(out/'tables/today_index.csv',index=False)
    write_success(out,d,report,yes_counts=heldout_yes)
    write_notes(out,audit,report,selection,importance,families)
    render(out,today,factors,report,audit)
    elapsed=time.monotonic()-start_time
    timing={'elapsed_seconds':round(elapsed,3),'models_fitted':len(trained_models),
        'historical_validation_reused':validation_reused,'history_sha256':history_sha,
        'input_sha256':fingerprint,'input_path':str(Path(args.input).resolve()),
        'card_date':audit['card_date'],'feature_cache_hits':sorted(feature_cache_hits),
        'feature_cache_built':sorted(feature_cache_built)}
    (out/'.cache/last_run.json').write_text(json.dumps(timing,indent=2))
    log(f'Complete: {out/"dildex2.html"}; {len(trained_models)} models fitted; {elapsed:.1f} seconds')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=lambda value:str(Path(value).expanduser()),
        default=str(Path.home()/"Dropbox/Horses/Dildex2/dildex2.parquet"),
        help="Input parquet (default: %(default)s)")
    parser.add_argument("--output",default=".")
    parser.add_argument("--as-of",help="Require Today rows to match YYYY-MM-DD; otherwise use the file's card date")
    parser.add_argument("--iterations",type=int,default=220)
    parser.add_argument("--threads",type=int,default=4)
    parser.add_argument("--rebuild",action="store_true")
    args=parser.parse_args()
    run(args)


if __name__=="__main__":
    main()
