"""Generate the compact standalone mobile racecard from current relative scores."""
from html import escape
from pathlib import Path
import pandas as pd
from font_assets import embedded_figtree_css


def write_mobile_card(out, rows, card_date):
    out=Path(out)
    data=rows.sort_values(['Time','Course','race_key','reserve','odds_fractional','Horse'],kind='stable',na_position='last')
    body=[];last=None;stripe=0
    def number(value):
        return '—' if pd.isna(value) else str(round(float(value)))
    for row in data.itertuples(index=False):
        key=row.race_key
        start=key!=last
        if start:stripe+=1;last=key
        horse=escape(str(row.Horse));course=escape(str(row.Course)[:6]);time=str(row.Time).zfill(4)
        values=[course,time,horse,number(row.Index),number(row.Factors_in_favour),number(row.Win_chance),number(row.Place_chance)]
        cells=''.join('<td>'+value+'</td>' for value in values)
        body.append(f'<tr class="{"stripe " if stripe%2 else ""}{"start " if start else ""}{"reserve" if row.reserve else ""}">{cells}</tr>')
    html='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nags mobile · '''+escape(str(card_date))+'''</title><style>'''+embedded_figtree_css()+'''*{box-sizing:border-box;font-family:Figtree,sans-serif}body{margin:0;color:#172b40;background:#f5f8fb}header{padding:10px 12px;background:#fff;border-bottom:1px solid #c9d6e0}h1{font-size:18px;margin:0}small{color:#52677a}.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:12px}th{position:sticky;top:0;background:#e2edf4;z-index:2;text-align:left}th,td{padding:5px 3px;border-bottom:1px solid #d8e2e9;white-space:nowrap}th:nth-child(n+4),td:nth-child(n+4){text-align:right}td:nth-child(3){font-weight:700;max-width:130px;overflow:hidden;text-overflow:ellipsis}.stripe td{background:#edf5fa}.reserve td:nth-child(3){color:#777}td:nth-child(4){color:#075e8e;font-weight:700}@media(max-width:420px){table{font-size:11px}th,td{padding:5px 2px}td:nth-child(3){max-width:115px}}</style></head><body><header><h1>Nags · '''+escape(str(card_date))+'''</h1><small>Win and place chances are race-relative estimates. Grey names are reserves. <a href="dildex2.html">Full site</a></small></header><div class="wrap"><table><thead><tr><th>Course</th><th>Time</th><th>Horse</th><th>Ind</th><th>Yes</th><th>W%</th><th>P%</th></tr></thead><tbody>'''+''.join(body)+'''</tbody></table></div></body></html>'''
    (out/'dildex2_mob.html').write_text(html)
