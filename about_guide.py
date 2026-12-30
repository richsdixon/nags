"""Explain frozen pre-test shortlist thresholds and their held-out performance."""
from html import escape


def shortlist_guide(success):
    """Render frozen development thresholds; never derive thresholds from test data."""
    meta = success.get('meta', {})
    rules = meta.get('shortlist_rules', [])
    evaluated = {(r['race_type'],r['handicap_type']):r for r in meta.get('shortlist_results', [])}
    rows = []
    def pct(value):
        return f"{value:.1f}%" if value is not None else '—'
    for rule in rules:
        key = rule['race_type'], rule['handicap_type']
        result = evaluated.get(key, {})
        label = escape(f"{key[0]} · {key[1]}")
        count = f"{rule['development_matches']:,} / {rule['development_top_picks']:,}"
        rows.append(f'<tr><th scope="row">{label}</th><td class="num">{rule["index_min"]}</td>'
            f'<td class="num">{rule["yes_min"]}</td><td class="num">{count}</td>'
            f'<td class="num">{result.get("top_index_runners",0):,}</td>'
            f'<td class="num">{pct(result.get("win_pct"))}</td>'
            f'<td class="num">{pct(result.get("strategy_profit_pct"))}</td></tr>')
    development = escape(f"{meta.get('development_start', '?')} to {meta.get('development_end', '?')}")
    test = escape(f"{meta.get('test_start', '?')} to {meta.get('test_end', '?')}")
    reference = '<p>Frozen shortlist rules are unavailable for this snapshot; do not derive replacement cutoffs from test results.</p>'
    if rows:
        reference = f'''<div class="table-wrap"><table class="guide-table"><caption>Frozen starting filters · development: {development} · test: {test}</caption><thead><tr><th scope="col">Race type</th><th scope="col" class="num">Index at least</th><th scope="col" class="num">Yes at least</th><th scope="col" class="num">Development matches / total</th><th scope="col" class="num">Test selections</th><th scope="col" class="num">Test win %</th><th scope="col" class="num">Test profit %</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p class="footnote">Each cutoff is the development upper quartile (above roughly three quarters of past top picks), rounded up separately for Index and Yes. Use both together. Only groups with at least 100 development top picks qualify. Matching counts describe development coverage, not winners. The cutoffs use no test outcomes or returns; the test columns assess them unchanged. Profit uses the Success convention: £1 win below 5/1, 50p win + 50p place at 5/1+. Losses remain visible. Fewer than 30 test selections is a small sample. <a href="tables/shortlist_rules.csv" download>Rules</a> · <a href="tables/shortlist_test_results.csv" download>Test results</a>.</p>'''
    return '''<h3>A short guide to picking a few candidates</h3>
<p><strong>Start with the highest Index in each race.</strong> Then look for both a strong Index for that race type and a high Yes count. Use the table below as an initial screen, then inspect each horse’s factors. You do not need a selection in every race.</p>''' + reference + '''
<p><strong>Handicap or non-handicap?</strong> Compare like with like: the same Index cutoff is not equally selective across these groups. In handicaps, pay particular attention to Rating, Weight and Allowance together; a low weight alone is not an advantage, because handicapping allocates weight to balance ability (<a href="https://www.britishhorseracing.com/about/handicapping/" target="_blank" rel="noopener">BHA explanation</a>). In non-handicaps, check Prior runs carefully: a high score with little relevant form deserves more caution.</p>
<p><strong>Read the reasons behind the Yes count.</strong> Prefer relevant evidence for today’s distance, going and race type. On the Flat, check draw and course evidence where available; over hurdles and fences, check the horse’s record in that discipline and whether recent runs were completed. Look at trainer/jockey and partnership records, but check how many past runs support them. Several Yes factors can reflect overlapping evidence; ten Yes answers are not ten independent predictions.</p>
<p><strong>Check the competition and the price.</strong> A clear Index lead is more useful for separating candidates than a near tie, but the gap is not a calibrated winning probability. Index 70 estimates 70% of rivals beaten; it does not mean a 70% chance of winning. For a place shortlist, use Rank within places and check Places ÷ Runners: three places in six runners is different from three in sixteen. That fraction describes field coverage, not the horse’s place probability. Check actual each-way terms; 5/1 is the Success page’s staking convention, not an automatic value signal.</p>
<p><strong>Use Success to challenge the shortlist.</strong> Match race type, handicap status, Index, Yes and odds filters. Look at selections and profit %, not just win %. Small filtered samples can flatter a rule, and trying many cutoffs can find lucky patterns. Pick a simple rule and record its future results before treating it as established.</p>
<p class="footnote"><strong>Why the caution?</strong> The Index, Yes gates and combinations above are established using earlier history. The complete test year assesses them without changing the rules. Choosing new cutoffs after viewing Success results remains exploratory. This season was inspected in earlier project iterations, so forward results are still needed before treating any combination as established or profitable.</p>'''


def profit_flag_guide(success):
    report=success.get('meta',{}).get('profit_flags')
    if not report:return ''
    rows=[]
    for rule in report['rules']:
        dev=rule['development'];test=rule['confirmation']
        rows.append('<tr><td>'+escape(rule['tier'].capitalize())+'</td><th scope="row">'+escape(rule['race_type']+' · '+rule['handicap_type'])
            +'</th><td>'+str(rule['index_min'])+' / '+str(rule['yes_min'])+'</td><td>'+str(dev['n'])+' / '+f"{dev['roi']:.1f}%"
            +'</td><td>'+str(test['n'])+' / '+('—' if test['roi'] is None else f"{test['roi']:.1f}%")+'</td><td>'+escape(rule['status'])+'</td></tr>')
    active=sum(r['active'] for r in report['rules'])
    return f'''<h3>Horse-name colours: profit-pattern checks</h3>
<p><strong class="flag-orange">Orange</strong> means a historical Index/Yes combination passed the ordinary profit checks. <strong class="flag-red">Red · Must check</strong> requires stronger evidence. The same colours appear on horse names in Card, Factors, horse details and both scatter hovers. Scatter marker colours still describe odds. Only one top-index horse per race can qualify; reserves and horses without usable odds cannot. Red takes priority when both tiers match.</p>
<p><strong>{active} active colour rules.</strong> These rules differ from the distribution-based shortlist above. No horse is coloured merely for a high Index or Yes count. If every candidate fails, all names retain their normal colour.</p>
<div class="table-wrap"><table class="guide-table"><caption>All pre-test candidates, including failures · development {escape(report['development_start'])}–{escape(report['development_end'])}; confirmation {escape(report['confirmation_start'])}–{escape(report['confirmation_end'])}</caption><thead><tr><th>Tier</th><th>Race type</th><th>Index / Yes at least</th><th>Development bets / profit %</th><th>Confirmation bets / profit %</th><th>Decision</th></tr></thead><tbody>{''.join(rows) or '<tr><td colspan="6">No development combination met the requirements.</td></tr>'}</tbody></table></div>
<p><strong>Orange:</strong> at least 100 settled selections in each year, including 30 in each half; positive returns overall and in both halves of both years. <strong>Red:</strong> at least 200 selections and 60 per half in each year; at least 10% overall profit and 5% in each half; a positive approximate lower profit bound adjusted for the search; and still profitable after removing the best-returning bet. There may be no red candidates.</p>
<p>The fixed search covers Index cutoffs 50–90 in steps of two and Yes cutoffs 5–14, separately by race type and handicap status. Only development data chooses a candidate: the highest approximate 95% lower profit bound, then sample size and cutoffs as deterministic ties. At most one candidate per tier/group is sent to confirmation. A failed candidate is disabled; no runner-up is chosen from confirmation returns. Stakes follow Success: £1 win below 5/1, 50p win plus 50p place at 5/1 and above, with the same historical-price and settlement limitations.</p>
<p class="footnote">The confirmation year is used to accept or reject these colour overlays; its return for the accepted subset is therefore a qualification result, not another independent test. Index predictions, Yes gates and the original shortlist thresholds remain unchanged. Searching many cutoffs can find chance winners, and the normal-approximation bounds do not guarantee profitability. These are prompts to check the race and price, not automatic bets. Future results must confirm any active flag. <a href="tables/horse_colour_rules.csv" download>Colour-rule results</a> · <a href="tables/horse_colour_rules.json">Full policy and half-year checks</a>.</p>'''
