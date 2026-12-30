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
        reference = f'''<div class="table-wrap"><table class="guide-table"><caption>Candidate thresholds · development: {development} · test: {test}</caption><thead><tr><th scope="col">Race type</th><th scope="col" class="num">Index at least</th><th scope="col" class="num">Yes at least</th><th scope="col" class="num">Development matches / total</th><th scope="col" class="num">Test selections</th><th scope="col" class="num">Test win %</th><th scope="col" class="num">Test profit %</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p class="footnote">Each cutoff is the development upper quartile (above roughly three quarters of past top picks), rounded up separately for Index and Yes. Use both together. Only groups with at least 100 development top picks qualify. Matching counts describe development coverage, not winners. The cutoffs use no test outcomes or returns; the test columns assess them unchanged. Profit uses the Success convention: £1 win below 5/1, 50p win + 50p place at 5/1+. Losses remain visible. Fewer than 30 test selections is a small sample. <a href="tables/shortlist_rules.csv" download>Rules</a> · <a href="tables/shortlist_test_results.csv" download>Test results</a>.</p>'''
    return '''<h3>Model-score reference thresholds</h3>
<p>The table below describes relatively high Index/Yes scores using earlier development data. These reference cutoffs do not establish profitable bets and no longer determine Candidates by themselves. The Candidates tab instead applies the price-band historical-return checks above.</p>''' + reference + '''
<p><strong>Reserves and ordering.</strong> Reserves are always available in the card and shown with mid-grey names, including details and scatter hovers. They stay visible alongside the Top ranked / Rank within places selections, but remain provisional and unranked; they never qualify as Candidates or affect active-field comparisons. Course, race, search and odds filters still apply. Card and Factors default to race time ascending, then odds ascending within each race, then Index descending for equal odds. The top panel lets you choose race order, runner order and a tie-break independently. Turn off Keep races together for whole-card sorting. Reset restores the default hierarchy; Candidates retain their separate evidence order.</p>
<p><strong>Blue bars beneath scores.</strong> Index bars show historical percentile among the frozen test-year runner forecasts: empty at the 1st percentile, half-full at the median and full at the 99th, clamped outside that range and interpolated between percentile reference points. This is linear in percentile, not a linear raw-Index scale or a winning probability. Yes bars are linear from zero to the total factor-family count (16 in this snapshot). The numbers, ranks and eligibility do not change. <a href="tables/score_display_scale.json">Historical bar reference</a>.</p>
<p><strong>The model has already assessed the available evidence.</strong> Form, distance, going, course, draw, weight, official rating and trainer/jockey records already feed the Index and Yes values. You do not need to score those factors again by hand. The detail panel explains the model's assessment; it is not an additional independent recommendation.</p>
<p><strong>What does Yes add?</strong> It counts factor families whose contribution is positive against this field and whose evidence checks pass. Those contributions already help form the Index. Yes is an eligibility requirement and a tie-break here; it is not added to Index as another independent score. Related factors overlap.</p>
<p><strong>What remains outside this assessment?</strong> Late withdrawals, changed going or other updates missing from the file can make the saved card stale. The Index predicts rivals beaten, rather than a calibrated chance of winning: Index 70 is not a 70% win chance. It therefore does not supply a fair betting price or establish value at the offered odds. These are limits of the available data and model, not a request to redo its form analysis.</p>
<p><strong>Use Success to challenge the shortlist.</strong> Match race type, handicap status, Index, Yes and odds filters. Look at selections and profit %, not just win %. Small filtered samples can flatter a rule, and trying many cutoffs can find lucky patterns. Pick a simple rule and record its future results before treating it as established.</p>
<p class="footnote"><strong>Why the caution?</strong> The Index, Yes gates and combinations above are established using earlier history. The complete test year assesses them without changing the rules. Choosing new cutoffs after viewing Success results remains exploratory. This season was inspected in earlier project iterations, so forward results are still needed before treating any combination as established or profitable.</p>'''


def bet_candidate_guide(success):
    meta=success.get('meta',{}).get('candidates',{})
    if not meta.get('bands'):return ''
    rows=[]
    for rule in meta.get('rules',[]):
        dev=rule['development'];test=rule['confirmation']
        cuts=('Top Index only' if not rule['index_min'] else str(rule['index_min']))+' / '+('no minimum' if not rule['yes_min'] else str(rule['yes_min']))
        scope=rule['race_type']+(' · '+rule['handicap_type'] if rule['handicap_type'] else '')
        rows.append('<tr><td>'+escape(next((b['heading'] for b in meta['bands'] if b['key']==rule['band']),rule['band']))+'</td><th scope="row">'+escape(scope)+'</th><td>'+escape(cuts)+'</td><td>'+str(dev['n'])+' / '+f"{dev['roi']:.1f}%"+'</td><td>'+str(test['n'])+' / '+('—' if test['roi'] is None else f"{test['roi']:.1f}%")+'</td><td>'+escape(rule['status'])+'</td></tr>')
    active=sum(b['active_rules'] for b in meta['bands'])
    return f'''<h3>Candidates by bet type</h3>
<p>The Candidates tab has three independent sections: <strong>straight win below 5/1</strong>, <strong>50p each-way from 5/1 through 12/1</strong>, and <strong>50p each-way above 12/1</strong>. Total stake is £1 per selection. Exactly 5/1 and 12/1 belong to the middle band. Red names identify qualifying selections; a Stronger badge identifies stricter historical support. No category is filled to meet a quota.</p>
<p><strong>{active} qualified rules.</strong> A price band or high Index alone is insufficient. Each-way evidence excludes races with fewer than five runners, unknown supplied place counts and unverified/nonstandard terms. The historical comparison on Candidates shows top-index horses separately by race type, handicap status and price before strategy filtering, so it can reveal a losing baseline even when a particular filtered rule is profitable. Losing less is not evidence of a sustainable edge.</p>
<div class="table-wrap"><table class="guide-table"><caption>All frozen development candidates, including failed confirmation · {escape(meta['development_start'])}–{escape(meta['development_end'])} development; {escape(meta['confirmation_start'])}–{escape(meta['confirmation_end'])} confirmation</caption><thead><tr><th>Price band</th><th>Race scope</th><th>Index / Yes at least</th><th>Development bets / profit %</th><th>Confirmation bets / profit %</th><th>Decision</th></tr></thead><tbody>{''.join(rows) or '<tr><td colspan="6">No pre-test rule met the minimum evidence requirements.</td></tr>'}</tbody></table></div>
<p><strong>How a rule qualifies:</strong> at least 200 win bets or 100 each-way bets in both years, with at least 60 or 30 respectively in each half-year; positive overall profit and positive profit in both halves; at least three profitable quarters; and still profitable after removing the best-returning bet. Only earlier development results choose cutoffs. A fixed search examines each race-type/handicap group separately, Index 0 or 50–90 in steps of two, and Yes 0 or 6–16. Zero means no additional minimum. One rule per price-band/race-type/handicap group is selected using a conservative development return score; confirmation only accepts or rejects it, without trying runners-up.</p>
<p><strong>Which are the better-supported selections?</strong> Stronger requires a positive one-sided lower bootstrap return bound, adjusted for the number of submitted rules. Calendar months are resampled as blocks; the displayed ordinary interval covers the middle 95% of resampled historical returns. There are no pooled strategy rules or pooled qualification vetoes. A losing race-type/handicap group cannot hide a supported group, and pooled profitability cannot qualify an unsupported group. If no price band qualifies for a race-type/handicap combination, that entire combination is excluded from Candidates. The same group can qualify in one price band and remain excluded in another. Within each section, stronger support comes first, followed by Index, Yes and Index lead. None of these quantities is an individual expected profit or calibrated win chance.</p>
<p class="footnote">The confirmation year qualifies this added strategy layer, so returns for the accepted subset are not another independent test. The year was inspected in earlier iterations. Twelve monthly blocks and two historical seasons cannot prove long-run sustainability; future results are still needed. Prices may be starting prices with unknown capture time, and settlement estimates omit deductions, commission and bookmaker rounding. Index predictions, pre-test Yes gates and form windows are unchanged. <a href="tables/bet_type_performance.csv" download>Bet-type comparison</a> · <a href="tables/bet_type_rules.csv" download>Frozen rule results</a> · <a href="tables/bet_type_policy.json">Full policy and diagnostics</a>.</p>'''
