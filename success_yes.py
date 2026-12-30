"""Cached Yes counts using frozen held-out models, never production models."""
import gc
import hashlib
import inspect
import json
from pathlib import Path

from catboost import CatBoostRegressor, Pool
import numpy as np
import pandas as pd

import factor_rules
import yes_thresholds


def historical_yes_counts(out,d,report,get_features,model_dir,signature,threads,factors,contexts,log,phase='test',policy=None):
    if phase not in {'tune','test'}:raise ValueError('Unknown historical prediction phase')
    if phase=='test' and (not policy or pd.Timestamp(policy['development_end'])>=pd.Timestamp(report['test_start'])):
        raise ValueError('Test Yes needs thresholds fitted before the test period')
    out=Path(out);model_dir=Path(model_dir)
    predictions=pd.read_csv(out/('tables/'+phase+'_predictions.csv.gz'))
    selection=pd.read_csv(out/'tables/lookback_selection.csv')
    lookup=selection.set_index('segment').selected_window.to_dict()
    chosen=predictions.segment.map(lookup).fillna(report['default_window'])
    windows=sorted(chosen.unique())
    digest=hashlib.sha256((signature+Path(__file__).read_text()+inspect.getsource(factor_rules)+inspect.getsource(yes_thresholds)+json.dumps(policy,sort_keys=True)+repr(factors)+repr(contexts)).encode())
    for name in [phase+'_predictions.csv.gz','lookback_selection.csv','factor_validation.csv']:
        digest.update((out/'tables'/name).read_bytes())
    for window in windows:
        path=model_dir/(window+'_'+phase+'.cbm')
        if not path.exists():
            raise RuntimeError(f'Historical Yes counts need the saved held-out model: {path}')
        if json.loads(path.with_suffix('.json').read_text()).get('signature')!=signature:
            raise RuntimeError(f'Held-out model has an incompatible training signature: {path}')
        digest.update(path.read_bytes())
    cache=out/'.cache'/('success_yes_'+phase+'_'+digest.hexdigest()+'.parquet')
    keys=['race_key','Horse']
    metadata=cache.with_suffix('.json')
    if cache.exists() and metadata.exists():
        saved=pd.read_parquet(cache)
        if np.array_equal(saved[keys].to_numpy(dtype=str),predictions[keys].to_numpy(dtype=str)) and saved.Factors_in_favour.between(0,len(factors)).all():
            saved.attrs.update(json.loads(metadata.read_text()))
            log('Reusing cached held-out Yes counts')
            return saved
    mask=d.Type.eq('Hist')&d.race_key.isin(predictions.race_key)
    test=d.loc[mask].reset_index(drop=True)
    if not np.array_equal(test[keys].to_numpy(dtype=str),predictions[keys].to_numpy(dtype=str)):
        raise ValueError('Historical feature rows do not match the frozen held-out prediction order')
    evidence=pd.read_csv(out/'tables/factor_validation.csv')
    reliable=factor_rules.evidence_gate(evidence,report['test_start'])
    counts=np.zeros(len(test),dtype=np.int16)
    legacy=counts.copy()
    contributions=np.zeros((len(test),len(factors)),dtype=float)
    supports=np.zeros((len(test),len(factors)),dtype=float)
    for window in windows:
        take=chosen.eq(window).to_numpy()
        full,cats,families=get_features(window)
        features=full.loc[mask].reset_index(drop=True).loc[take].reset_index(drop=True)
        frame=test.loc[take].reset_index(drop=True)
        del full;gc.collect()
        model=CatBoostRegressor();model.load_model(str(model_dir/(window+'_'+phase+'.cbm')))
        expected=predictions.loc[take,'predicted_prb'].to_numpy()
        np.testing.assert_allclose(model.predict(features,thread_count=threads),expected,atol=1e-8,rtol=1e-8)
        log(f'Calculating held-out Yes counts: {window}, {len(frame):,} {phase} runners')
        raw=model.get_feature_importance(Pool(features,cat_features=cats),type='ShapValues',thread_count=threads)
        np.testing.assert_allclose(raw.sum(axis=1),expected,atol=1e-6,rtol=1e-6)
        for j,factor in enumerate(factors):
            columns=[i for i,column in enumerate(features.columns) if families[column]==factor]
            contributions[take,j]=raw[:,columns].sum(axis=1)
            support_columns=[prefix+'_n' for prefix,_,family,_ in contexts if family==factor]
            if support_columns:supports[take,j]=features[support_columns].max(axis=1).to_numpy()
        log(f'Finished held-out Yes counts: {window}')
        del model,features,raw,frame;gc.collect()
    effects=np.column_stack([yes_thresholds.centered_effects(test,contributions[:,j]) for j in range(len(factors))])
    if phase=='tune':
        policy=yes_thresholds.fit_thresholds(test,chosen,factors,effects,supports,reliable,report)
    diagnostics=[]
    for j,factor in enumerate(factors):
        validated=np.array([reliable.get((window,factor),False) for window in chosen])
        old=factor_rules.yes_mask(test,factor,effects[:,j],supports[:,j],validated)
        cut=yes_thresholds.threshold_values(policy,chosen,factor)
        new=old & (effects[:,j]>cut)
        legacy+=old
        counts+=new
        for window in windows:
            take=chosen.eq(window).to_numpy()
            diagnostics.append({'phase':phase,'window':window,'factor':factor,'runners':int(take.sum()),
                'threshold_points':float(cut[take][0]),'legacy_yes':int(old[take].sum()),'relative_yes':int(new[take].sum())})
    result=predictions[keys].copy()
    result['Factors_in_favour']=counts
    result['Legacy_factors_in_favour']=legacy
    temporary=cache.with_suffix('.tmp.parquet');result.to_parquet(temporary,index=False);temporary.replace(cache)
    result.attrs.update({'yes_policy':policy,'yes_diagnostics':diagnostics})
    metadata.write_text(json.dumps(result.attrs))
    log(f'Saved held-out Yes counts for {len(result):,} {phase} runners')
    return result
