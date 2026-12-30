"""Build readable Markdown and an offline HTML guide from the existing run results."""
from __future__ import annotations
import html
import json
import re
from datetime import date
from pathlib import Path
from string import Template

import markdown
import pandas as pd
from font_assets import embedded_figtree_css


def write_readable_notes(out,report,audit):
    out=Path(out)
    manifest=json.loads((out/'run_manifest.json').read_text())
    params=manifest['model_parameters']
    score=report['test']
    def score_text(key,format_spec):
        value=score.get(key)
        return format(value,format_spec) if value is not None else 'Not available'
    importance=pd.read_csv(out/'tables/feature_importance.csv')
    top=importance.groupby('factor').importance.sum().sort_values(ascending=False).head(8)
    values={
        'card_date':audit['card_date'],'clock_date':audit['system_date_london'],
        'clock_matches':'Yes' if audit['date_matches_clock'] else 'No',
        'historical_start':audit['date_range'][0],'historical_end':audit['date_range'][1],
        'tuning_start':report['tuning_start'],'test_start':report['test_start'],
        'tuning_end':report.get('tuning_end',str((pd.Timestamp(report['test_start'])-pd.Timedelta(days=1)).date())),
        'test_end':report.get('test_end',report.get('history_end',audit['date_range'][1])),
        'model_rmse':f"{score['prb_rmse']:.4f}",'neutral_rmse':f"{score['neutral_prb_rmse']:.4f}",
        'model_win':f"{score['top_pick_win_rate']:.1%}",'market_win':f"{score['market_favourite_win_rate']:.1%}",
        'rated_races':f"{score.get('fully_rated_races',0):,}",
        'model_rated_prb':score_text('model_mean_prb_fully_rated','.3f'),
        'or_prb':score_text('top_OR_mean_prb_fully_rated','.3f'),
        'model_rated_win':score_text('model_win_rate_fully_rated','.1%'),
        'or_win':score_text('top_OR_win_rate_fully_rated','.1%'),
        'test_races':f"{score['races']:,}",'test_runners':f"{score['runners']:,}",
        'neutral_comparison':('The model improves on the neutral PRB baseline.' if score['prb_rmse']<score['neutral_prb_rmse'] else 'The model does not improve on the neutral PRB baseline in this run.'),
        'market_comparison':('The historical market favourite has a higher winner rate.' if score['market_favourite_win_rate']>score['top_pick_win_rate'] else 'The model top pick matches or exceeds the historical market favourite winner rate in this run.'),
        'top_families':'\n'.join(f'{i}. {family}' for i,family in enumerate(top.index,1)),
        'trees':str(report['iterations']),'seed':str(manifest['seed']),
        'depth':str(params['depth']),'learning_rate':str(params['learning_rate']),
        'borders':str(params['border_count']),'l2':str(params['l2_leaf_reg']),
    }
    counts={
        'input_rows':'input_rows','historical_rows':'historical_rows_used',
        'historical_races':'historical_races_used','today_rows':'today_rows','reserves':'reserves',
        'exact_duplicates':'exact_duplicates_removed','conflicting_races':'conflicting_duplicate_races_removed',
        'invalid_races':'incomplete_or_invalid_result_races_removed',
        'inferred_history':'distance_bands_inferred_history','inferred_today':'distance_bands_inferred_today',
        'unresolved_bands':'distance_bands_still_missing',
    }
    values.update({name:f'{audit[key]:,}' for name,key in counts.items()})
    values['active_rows']=f"{audit['today_rows']-audit['reserves']:,}"
    source=Template(Path(__file__).with_name('notes_template.md').read_text()).substitute(values)
    (out/'notes.md').write_text(source)
    # The page header contains the Markdown title/date; start the article at its first section.
    first_section=re.search(r'^## ',source,re.M)
    body_source=source[first_section.start():] if first_section else source
    renderer=markdown.Markdown(extensions=['tables','fenced_code','toc','sane_lists'],
        extension_configs={'toc':{'toc_depth':2}})
    body=renderer.convert(body_source)
    body=re.sub(r'<table>(.*?)</table>',r'<div class="table-scroll" tabindex="0">\g<0></div>',body,flags=re.S)
    title=source.splitlines()[0].removeprefix('# ').strip()
    friendly=date.fromisoformat(audit['card_date']).strftime('%d %B %Y').lstrip('0')
    page=HTML.replace('__FIGTREE_CSS__',embedded_figtree_css()).replace('__TITLE__',html.escape(title)).replace('__DATE__',html.escape(friendly))
    page=page.replace('__CONTENTS__',renderer.toc).replace('__BODY__',body)
    (out/'notes.html').write_text(page)


HTML='''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__ · Nags</title>
<style>
__FIGTREE_CSS__
:root{--ink:#101533;--blue:#0e86c8;--line:#d5e0e8;--muted:#536577;--paper:#eefaff}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f4f7fa;color:var(--ink);font:18px/1.7 "Figtree"}
a{color:#086b9f;text-underline-offset:3px}a:focus-visible,.table-scroll:focus-visible{outline:3px solid var(--blue);outline-offset:4px}
.page-header{max-width:1240px;margin:auto;padding:40px 28px 28px}.brand{font-size:16px;font-weight:700;color:var(--blue);margin:0 0 10px}h1{font-size:38px;line-height:1.18;margin:0 0 12px}.subtitle{font-size:17px;color:var(--muted);margin:0 0 14px}.actions{display:flex;gap:20px;flex-wrap:wrap;font-size:16px}
.layout{display:grid;grid-template-columns:225px minmax(0,1fr);gap:28px;max-width:1240px;margin:0 auto;padding:0 28px 60px}aside{align-self:start;position:sticky;top:20px;background:white;border:1px solid var(--line);border-radius:8px;padding:18px;max-height:calc(100vh - 40px);overflow:auto;font-size:14px;line-height:1.5}aside h2{font-size:16px;margin:0 0 12px}aside ul{list-style:none;margin:0;padding:0}aside li{margin:0 0 10px}aside a{text-decoration:none}aside a:hover{text-decoration:underline}
article{background:white;border:1px solid var(--line);border-radius:10px;padding:32px 40px;min-width:0}article>h2:first-child{margin-top:0}h2{font-size:27px;line-height:1.3;margin:48px 0 18px;padding-bottom:10px;border-bottom:1px solid var(--line);scroll-margin-top:24px}h3{font-size:21px;line-height:1.35;margin:30px 0 12px;scroll-margin-top:24px}p{margin:0 0 18px}ul,ol{padding-left:25px;margin:0 0 20px}li{padding-left:3px;margin:8px 0}strong{font-weight:700}
.table-scroll{width:100%;overflow:auto;margin:18px 0 26px;border:1px solid var(--line);border-radius:6px}table{width:100%;min-width:470px;border-collapse:collapse;font-size:15px;line-height:1.55}th,td{text-align:left;vertical-align:top;padding:11px 12px;border-bottom:1px solid #e1e7ed}th{background:#eaf3f8;font-weight:700}tbody tr:nth-child(even){background:#f7fafc}tbody tr:last-child td{border-bottom:0}
code{font-family:"Figtree";font-size:.9em;background:#eef4f8;border-radius:3px;padding:2px 5px;overflow-wrap:anywhere}pre{margin:18px 0 26px;padding:18px 20px;background:var(--ink);color:var(--paper);border-radius:6px;overflow:auto;font-size:15px;line-height:1.65}pre code{padding:0;background:none;white-space:pre;overflow-wrap:normal;font-size:inherit}footer{font-size:14px;color:var(--muted);padding-top:28px;margin-top:40px;border-top:1px solid var(--line)}
@media(max-width:900px){.layout{grid-template-columns:1fr;gap:18px}aside{position:static;max-height:none}aside .toc ul{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 18px}article{padding:26px}h1{font-size:32px}}
@media(max-width:540px){body{font-size:17px}.page-header{padding:24px 16px}.layout{padding:0 12px 35px}aside .toc ul{grid-template-columns:1fr}article{padding:22px 18px}h1{font-size:29px}h2{font-size:24px}h3{font-size:20px}.actions{gap:12px;font-size:15px}}
@media print{body{background:white;font-size:11pt}.page-header{padding:0 0 20px}.layout{display:block;padding:0;max-width:none}aside,.actions{display:none}article{border:0;padding:0}h2,h3{break-after:avoid}tr,pre{break-inside:avoid}.table-scroll{overflow:visible}table{min-width:0;font-size:10pt}a{color:inherit}h1{font-size:26pt}}
</style></head><body>
<header class="page-header"><p class="brand">Nags · Model guide</p><h1>__TITLE__</h1><p class="subtitle">Iteration 1 · Card snapshot __DATE__</p><div class="actions"><a href="dildex2.html">Back to race card</a><a href="notes.md" download>Download Markdown</a><a href="run_manifest.json">Run record</a></div></header>
<div class="layout"><aside><nav aria-label="Guide contents"><h2>On this page</h2>__CONTENTS__</nav></aside><article>__BODY__<footer>This guide explains the saved snapshot. Use the linked tables for exact predictor values, results and audit records.</footer></article></div>
</body></html>'''
