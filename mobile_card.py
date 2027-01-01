"""Generate a compact, sortable standalone mobile racecard."""
from html import escape
import json
import math
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
import pandas as pd
from font_assets import embedded_figtree_css

FIELDS = [('course', 'Course'), ('time', 'Time'), ('horse', 'Horse'),
          ('odds', 'Odds'), ('ind', 'Ind'), ('yes', 'Yes'), ('win', 'W%'), ('place', 'P%')]


def write_mobile_card(out, rows, card_date, bookmakers=None):
    out = Path(out)
    data = rows.sort_values(['Time', 'Course', 'race_key', 'reserve',
                             'odds_fractional', 'Horse'], kind='stable', na_position='last')

    def whole(value):
        return '—' if pd.isna(value) else str(round(float(value)))

    def odds(value):
        if pd.isna(value):
            return '—'
        value = float(value)
        return str(int(value)) if value.is_integer() else str(Decimal(str(value)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))

    body = []
    for row in data.itertuples(index=False):
        values = {
            'course': str(row.Course)[:6], 'time': str(row.Time).zfill(4),
            'horse': str(row.Horse), 'odds': odds(row.odds_fractional),
            'ind': whole(row.Index), 'yes': whole(row.Factors_in_favour),
            'win': whole(row.Win_chance), 'place': whole(row.Place_chance),
        }
        attributes = {'race': str(row.race_key), 'course': str(row.Course),
                      'time': values['time'], 'horse': str(row.Horse),
                      'odds': '' if pd.isna(row.odds_fractional) else str(row.odds_fractional),
                      'ind': '' if pd.isna(row.Index) else str(row.Index),
                      'yes': values['yes'] if values['yes'] != '—' else '',
                      'win': '' if pd.isna(row.Win_chance) else str(row.Win_chance),
                      'place': '' if pd.isna(row.Place_chance) else str(row.Place_chance)}
        attrs = ''.join(f' data-{key}="{escape(value, quote=True)}"'
                        for key, value in attributes.items())
        cells = ''.join(f'<td>{escape(values[key])}</td>' for key, _ in FIELDS)
        body.append(f'<tr{attrs}{" class=reserve" if row.reserve else ""}>{cells}</tr>')

    variants={}
    if bookmakers:
        for name, variant in bookmakers.get('variants', {}).items():
            if not variant.get('runners'):
                continue
            values={}
            for runner in variant['runners']:
                def clean(value):
                    return None if value is None or isinstance(value,float) and not math.isfinite(value) else value
                values[str(runner['race_key'])+'|'+str(runner['Horse'])]=[clean(runner.get(field)) for field in ('Index','Factors_in_favour','Win_chance','Place_chance')]
            variants[name]=values
    variant_json=json.dumps(variants,ensure_ascii=False,allow_nan=False).replace('<','\\u003c')
    bookmaker_control=('<label>Bookie<select id="bookie"><option>Tote</option>'+
        ''.join('<option>'+escape(name)+'</option>' for name in variants)+'</select></label>') if variants else ''

    headings = ''.join(f'<th scope="col"><button type="button" data-sort="{key}">{label}</button></th>'
                       for key, label in FIELDS)
    css = '''*{box-sizing:border-box;font-family:Figtree,sans-serif}body{margin:0;color:#172b40;background:#f5f8fb}
header{padding:5px 7px;background:white;border-bottom:1px solid #c9d6e0;display:flex;align-items:center;justify-content:space-between;gap:4px;flex-wrap:wrap}
h1{font-size:15px;margin:0;white-space:nowrap}.run-completed{font-size:9px;line-height:1.1;color:#536577;margin:0}.run-completed:empty{display:none}.controls{display:flex;align-items:center;gap:5px;font-size:11px;font-weight:700}.controls label{display:flex;align-items:center;gap:3px;white-space:nowrap}.controls input{width:15px;height:15px}.controls select{max-width:92px;min-height:27px;padding:2px 4px;border:1px solid #a7bac8;border-radius:4px;background:white;color:#172b40;font-size:11px}.controls button{border:1px solid #a7bac8;border-radius:4px;background:#eef3f7;color:#172b40;padding:3px 6px;font-size:11px}
.wrap{overflow:auto;max-height:calc(100dvh - 42px)}table{border-collapse:separate;border-spacing:0;width:100%;table-layout:fixed;font-size:12px}col:nth-child(1){width:12%}col:nth-child(2){width:10%}col:nth-child(3){width:24%}col:nth-child(4){width:11%}col:nth-child(5){width:11%}col:nth-child(6){width:10%}col:nth-child(7){width:11%}col:nth-child(8){width:11%}th{position:sticky;top:0;background:#e2edf4;z-index:2;text-align:left}th,td{padding:2px 2px;border-bottom:1px solid #d8e2e9;white-space:nowrap}th:nth-child(n+4),td:nth-child(n+4){text-align:right}th button{font:inherit;font-weight:700;color:inherit;border:0;background:none;padding:3px 0;min-height:34px;width:100%;text-align:inherit;cursor:pointer}th[aria-sort=ascending] button::after{content:' ▲';font-size:8px}th[aria-sort=descending] button::after{content:' ▼';font-size:8px}
td:nth-child(3){font-weight:700;max-width:0;overflow:hidden;text-overflow:ellipsis}.stripe td{background:#edf5fa}.start td{border-top:2px solid #94aec3}.reserve td:nth-child(3){color:#777}td:nth-child(5){color:#075e8e;font-weight:700}@media(max-width:420px){table{font-size:11px}th,td{padding:2px 1px}td:nth-child(3){max-width:0}}'''
    script = '''const tbody=document.querySelector('tbody'),rows=[...tbody.rows],grouped=document.getElementById('grouped');
let raceKey='time',raceDirection=1,runnerKey='odds',runnerDirection=1,globalKey='time',globalDirection=1;
const bookie=document.getElementById('bookie'),variants=JSON.parse(document.getElementById('bookie-data').textContent),base=new Map(rows.map(r=>[r,[r.dataset.ind,r.dataset.yes,r.dataset.win,r.dataset.place]]));
function updateBookie(){const set=variants[bookie?.value]||{};rows.forEach(r=>{const values=set[r.dataset.race+'|'+r.dataset.horse]||base.get(r);for(const [position,key] of ['ind','yes','win','place'].entries()){const value=values[position];r.dataset[key]=value==null?'':String(value);r.cells[position+4].textContent=value==null||value===''?'—':String(Math.round(Number(value)))}});sortRows()}
const numeric=new Set(['time','odds','ind','yes','win','place']);
function compare(a,b,key,dir){const x=a.dataset[key],y=b.dataset[key];if(x===''&&y==='')return 0;if(x==='')return 1;if(y==='')return -1;return dir*(numeric.has(key)?Number(x)-Number(y):x.localeCompare(y))}
function raceCompare(a,b){return compare(a,b,raceKey,raceDirection)||compare(a,b,'time',1)||compare(a,b,'course',1)||a.dataset.race.localeCompare(b.dataset.race)}
function sortRows(){rows.sort((a,b)=>grouped.checked?(a.dataset.race===b.dataset.race?(a.classList.contains('reserve')-b.classList.contains('reserve')||compare(a,b,runnerKey,runnerDirection)||compare(a,b,'odds',1)||compare(a,b,'horse',1)):raceCompare(a,b)):(compare(a,b,globalKey,globalDirection)||compare(a,b,'time',1)||compare(a,b,'odds',1)||compare(a,b,'horse',1)));
let last='',stripe=0;for(const row of rows){const start=grouped.checked&&row.dataset.race!==last;if(start)stripe++;last=row.dataset.race;row.classList.toggle('start',start);row.classList.toggle('stripe',grouped.checked&&stripe%2===1);tbody.append(row)}
for(const th of document.querySelectorAll('thead th')){const key=th.querySelector('button').dataset.sort,selected=grouped.checked?(key===raceKey&&['course','time'].includes(key)||key===runnerKey&&!['course','time'].includes(key)):key===globalKey;th.setAttribute('aria-sort',selected?((grouped.checked?(key===raceKey?raceDirection:runnerDirection):globalDirection)>0?'ascending':'descending'):'none')}}
document.querySelectorAll('thead button').forEach(button=>button.addEventListener('click',()=>{const key=button.dataset.sort;if(!grouped.checked){globalDirection=globalKey===key?-globalDirection:1;globalKey=key}else if(key==='course'||key==='time'){raceDirection=raceKey===key?-raceDirection:1;raceKey=key}else{runnerDirection=runnerKey===key?-runnerDirection:1;runnerKey=key}sortRows()}));
if(bookie)bookie.addEventListener('change',updateBookie);grouped.addEventListener('change',sortRows);document.getElementById('reset').addEventListener('click',()=>{if(bookie)bookie.value='Tote';grouped.checked=true;raceKey='time';raceDirection=1;runnerKey='odds';runnerDirection=1;globalKey='time';globalDirection=1;updateBookie()});sortRows();'''
    html = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>Nags mobile · {escape(str(card_date))}</title>'
            f'<style>{embedded_figtree_css()}{css}</style></head><body><header><div><h1>Nags · {escape(str(card_date))}</h1><p class="run-completed" id="run-completed"></p></div>'
            '<div class="controls"><label><input id="grouped" type="checkbox" checked>Races Grouped</label>'
            +bookmaker_control+
            '<button id="reset" type="button">Reset</button></div></header><div class="wrap"><table>'
            f'<colgroup><col><col><col><col><col><col><col><col></colgroup><thead><tr>{headings}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
            f'<script id="bookie-data" type="application/json">{variant_json}</script><script>{script}</script></body></html>')
    (out / 'dildex2_mob.html').write_text(html)
