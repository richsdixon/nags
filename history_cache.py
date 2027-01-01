"""Content-based history identity and persistent training artifacts, independent of Today."""
from __future__ import annotations
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

CACHE_VERSION=1
LEGACY_SOURCE_SHA256='e7983e5e8cd0a450efc286c06aad09366d4a7655eb8ac46f4f8f0911589285a0'
LEGACY_ALGORITHM_SHA256='3f0dda6ed407f2730b77b53afa47569c5433140887c62eff6fd0734ad206f208'
TRAINING_TABLES=(
    'lookback_selection.csv','validation_summary.csv','validation_by_group.csv',
    'factor_validation.csv','feature_importance.csv','feature_dictionary.csv','test_predictions.csv.gz','tune_predictions.csv.gz',
)


def frame_fingerprint(frame):
    """Ignore row/index/column order; retain duplicates and all cell values."""
    canonical=pd.DataFrame(index=pd.RangeIndex(len(frame)))
    for column in sorted(frame.columns):
        series=frame[column].reset_index(drop=True)
        if pd.api.types.is_datetime64_any_dtype(series.dtype):
            series=pd.to_datetime(series).astype('datetime64[ns]')
        elif pd.api.types.is_numeric_dtype(series.dtype):
            # Preserve large integer IDs exactly; don't round them through float64.
            series=series.astype('string').str.replace(r'\.0+$','',regex=True).replace('-0','0')
        else:
            series=series.astype('string')
        canonical[column]=series
    hashes=pd.util.hash_pandas_object(canonical,index=False,categorize=True).to_numpy(dtype=np.uint64)
    digest=hashlib.sha256(json.dumps(list(canonical.columns),ensure_ascii=False).encode())
    digest.update(len(canonical).to_bytes(8,'little'))
    digest.update(np.sort(hashes).astype('<u8',copy=False).tobytes())
    return digest.hexdigest()


def history_identity(path,as_of=None):
    raw=pd.read_parquet(path)
    raw.columns=[' '.join(str(c).split()) for c in raw.columns]
    if not raw.columns.is_unique:raise ValueError('Duplicate source columns')
    kind=raw.Type.astype('string').str.strip()
    if not kind.isin(['Hist','Today']).all():raise ValueError('Unrecognised Type labels')
    dates=pd.to_datetime(raw.RaceDate).dt.normalize()
    if dates.isna().any():raise ValueError('Missing race dates')
    cards=dates.loc[kind.eq('Today')].unique()
    if len(cards)!=1:raise ValueError('Expected one date among Today rows')
    card_date=pd.Timestamp(cards[0])
    if as_of and card_date!=pd.Timestamp(as_of):raise ValueError(f'Today rows are dated {card_date.date()}, not requested {as_of}')
    historical=raw.loc[kind.eq('Hist')&dates.lt(card_date)].copy()
    if historical.empty:raise ValueError('No eligible historical dates before the card')
    # A future-dated Hist row only becomes training data when it is before the card.
    return frame_fingerprint(historical)


def validation_dates(d):
    """Rolling 12 months ending on the latest eligible historical result date."""
    last = d.loc[d.Type.eq('Hist'), 'RaceDate'].max()
    if pd.isna(last):
        raise ValueError('No historical dates for rolling validation')
    test_end = last.normalize() + pd.Timedelta(days=1)
    test_start = test_end - pd.DateOffset(years=1)
    return test_start - pd.DateOffset(years=1), test_start, test_end


def training_identity(history_sha,feature_sha,algorithm_sha,parameters,version,dates):
    parameters={key:value for key,value in parameters.items() if key not in ['thread_count','verbose','allow_writing_files']}
    payload={'cache_version':CACHE_VERSION,'history_sha256':history_sha,'features':feature_sha,
        'algorithm':algorithm_sha,'parameters':parameters,'catboost':version,'dates':[str(d) for d in dates]}
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()


def write_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value,indent=2,default=str));temporary.replace(path)


def cached_training(bundle,model_dir,signature):
    state_file=Path(bundle)/'state.json'
    if not state_file.exists():return None
    try:state=json.loads(state_file.read_text())
    except (ValueError,OSError):return None
    if state.get('signature')!=signature:return None
    for name in TRAINING_TABLES:
        if not (Path(bundle)/'tables'/name).exists():return None
    required_models = list(state['required_models'])
    if state['report'].get('validation_policy') in {'rolling_12_months_frozen_form', 'rolling_12_months_chronological_form'}:
        required_models += [name.replace('_test.cbm','_tune.cbm') for name in required_models]
    for name in required_models:
        path=Path(model_dir)/name
        metadata=path.with_suffix('.json')
        if not path.exists() or not metadata.exists():return None
        try:
            if json.loads(metadata.read_text()).get('signature')!=signature:return None
        except (ValueError,OSError):return None
    return state


def save_training_bundle(bundle,out,state):
    bundle=Path(bundle);(bundle/'tables').mkdir(parents=True,exist_ok=True)
    for name in TRAINING_TABLES:shutil.copy2(Path(out)/'tables'/name,bundle/'tables'/name)
    write_json(bundle/'state.json',state)


def restore_training_tables(bundle,out):
    for name in TRAINING_TABLES:shutil.copy2(Path(bundle)/'tables'/name,Path(out)/'tables'/name)


def adopt_legacy_models(out,d,feature_sha,algorithm_sha,parameters,dates,new_signature,model_dir,log):
    """Adopt the known previous release only after checking its training data and settings."""
    out=Path(out);manifest_file=out/'run_manifest.json'
    if not manifest_file.exists():return False
    legacy=json.loads(manifest_file.read_text())
    if algorithm_sha!=LEGACY_ALGORITHM_SHA256:return False
    if legacy.get('history_sha256') or legacy.get('source_file_sha256')!=LEGACY_SOURCE_SHA256:return False
    if legacy.get('feature_source_sha256')!=feature_sha or legacy.get('model_parameters')!=parameters:return False
    tune_start,test_start,anchor=dates
    if legacy['validation']['tuning_start']!=str(tune_start.date()) or legacy['validation']['test_start']!=str(test_start.date()):return False
    old_cache=out/'.cache'/(legacy['input_sha256'][:12]+'_'+feature_sha[:12]+'_data.parquet')
    if not old_cache.exists():return False
    audit_file=old_cache.with_suffix('.json')
    if not audit_file.exists():return False
    columns=json.loads(audit_file.read_text())['input_columns']
    previous=pd.read_parquet(old_cache,columns=columns)
    if frame_fingerprint(previous.loc[previous.Type.eq('Hist')])!=frame_fingerprint(d.loc[d.Type.eq('Hist'),columns]):return False
    old_signature=legacy['training_signature']
    # No library-format changes are accepted during adoption.
    from catboost import __version__ as catboost_version
    if legacy['packages']['catboost']!=catboost_version:return False
    model_dir=Path(model_dir);model_dir.mkdir(parents=True,exist_ok=True)
    copied=0
    for source in (out/'models').glob('*.cbm'):
        metadata=source.with_suffix('.json')
        if not metadata.exists():continue
        record=json.loads(metadata.read_text())
        if record.get('signature')!=old_signature:continue
        target=model_dir/source.name;shutil.copy2(source,target)
        record.update(signature=new_signature,adopted_from_signature=old_signature)
        write_json(target.with_suffix('.json'),record);copied+=1
    for window in ['recent','medium','long']:
        for phase in ['tune','test']:
            source=out/'.cache'/(old_signature+'_'+window+'_'+phase+'.npy')
            if source.exists():shutil.copy2(source,out/'.cache'/(new_signature+'_'+window+'_'+phase+'.npy'))
    if copied:log(f'Adopted {copied} existing model checkpoints: historical training rows and settings match; no fitting needed')
    return bool(copied)
