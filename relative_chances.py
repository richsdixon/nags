"""Race-relative probabilities calibrated on development predictions only."""
from __future__ import annotations
import json
import hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar


def probabilities(index, places, beta):
    """Win softmax and fixed-size conditional-Poisson place inclusion."""
    x=np.asarray(index,dtype=float)
    n=len(x)
    if n<2:return np.full(n,np.nan),np.full(n,np.nan)
    skill=np.exp(np.clip(beta*(x-np.max(x)),-60,0))
    win=skill/skill.sum()
    k=int(places) if np.isfinite(places) else 0
    if k<=0 or k>n:return win,np.full(n,np.nan)
    if k==n:return win,np.ones(n)
    # Elementary symmetric sums of all k-runner subsets, excluding each runner.
    prefix=np.zeros((n+1,k+1));suffix=np.zeros((n+1,k+1));prefix[:,0]=1;suffix[:,0]=1
    for i in range(n):
        prefix[i+1,1:]=prefix[i,1:]+skill[i]*prefix[i,:-1]
    for i in range(n-1,-1,-1):
        suffix[i,1:]=suffix[i+1,1:]+skill[i]*suffix[i+1,:-1]
    total=prefix[n,k]
    place=np.array([skill[i]*np.dot(prefix[i,:k],suffix[i+1,k-1::-1])/total for i in range(n)])
    return win,place


def prepare(frame):
    rows=frame.copy()
    if 'predicted_prb' in rows:
        rows['Index']=100*rows.predicted_prb.clip(0,1)
    rows['RaceDate']=pd.to_datetime(rows.RaceDate)
    return rows


def fit_and_test(out):
    out=Path(out);saved=out/'tables/relative_chance_model.json'
    tune=prepare(pd.read_csv(out/'tables/tune_predictions.csv.gz'))
    test=prepare(pd.read_csv(out/'tables/test_predictions.csv.gz'))
    # Settlement export supplies the historically recorded place count and finishing position.
    historical=pd.read_csv(out/'tables/test_success_candidates.csv.gz',usecols=['race_key','Horse','Places','FPos'])
    test=test.merge(historical,on=['race_key','Horse'],validate='one_to_one')
    # Development uses its own historical results, never the test outcomes.
    from success_report import settle_selections
    from horse_index import load_data
    source=json.loads((out/'run_manifest.json').read_text())['arguments']['input']
    data,_=load_data(source,None)
    history=data.loc[data.Type.eq('Hist'),['race_key','Horse','Places','FPos']]
    tune=tune.merge(history,on=['race_key','Horse'],validate='one_to_one')
    def groups(frame):
        return [(g.Index.to_numpy(),g.win.to_numpy(),g.FPos.le(g.Places).to_numpy(),float(g.Places.iloc[0])) for _,g in frame.groupby('race_key',sort=False) if len(g)>1]
    dev=groups(tune)
    def loss(beta,kind):
        total=0.;count=0
        for x,w,placed,k in dev:
            pw,pp=probabilities(x,k,beta)
            target=w if kind=='win' else placed
            p=pw if kind=='win' else pp
            if not np.isfinite(p).all():continue
            total-=np.sum(target*np.log(np.clip(p,1e-12,1))+(1-target)*np.log(np.clip(1-p,1e-12,1)))
            count+=len(x)
        return total/count
    beta_win=float(minimize_scalar(lambda b:loss(b,'win'),bounds=(.001,.4),method='bounded',options={'xatol':.0002}).x)
    # One race-strength scale keeps win and place events coherent: winning implies placing.
    beta_place=beta_win
    def score(frame):
        parts=[]
        for _,g in frame.groupby('race_key',sort=False):
            w,p=probabilities(g.Index.to_numpy(),float(g.Places.iloc[0]),beta_win)
            _,p=probabilities(g.Index.to_numpy(),float(g.Places.iloc[0]),beta_place)
            parts.append(pd.DataFrame({'race_key':g.race_key,'Horse':g.Horse,'win_chance':w,'place_chance':p,'win':g.win,'placed':g.FPos.le(g.Places)}))
        return pd.concat(parts,ignore_index=True)
    audit=score(test)
    model={'beta_win':beta_win,'beta_place':beta_place,'development_start':str(tune.RaceDate.min().date()),'development_end':str(tune.RaceDate.max().date()),'test_start':str(test.RaceDate.min().date()),'test_end':str(test.RaceDate.max().date()),'development_races':int(tune.race_key.nunique()),'test_races':int(test.race_key.nunique()),'test_win_brier':float(np.mean((audit.win_chance-audit.win)**2)),'test_place_brier':float(np.mean((audit.place_chance-audit.placed)**2))}
    model['relative_source_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    model['training_signature']=json.loads((out/'run_manifest.json').read_text())['training_signature']
    saved.write_text(json.dumps(model,indent=2))
    audit.to_csv(out/'tables/relative_chance_test.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    return model


def score_today(rows, model):
    frame=rows.copy()
    frame['Win_chance']=np.nan;frame['Place_chance']=np.nan
    for _,g in frame.loc[~frame.reserve].groupby('race_key',sort=False):
        x=g.Index.to_numpy(dtype=float)
        k=float(g.Places.iloc[0])
        win,_=probabilities(x,k,model['beta_win'])
        _,place=probabilities(x,k,model['beta_place'])
        frame.loc[g.index,'Win_chance']=100*win
        frame.loc[g.index,'Place_chance']=100*place
    return frame
