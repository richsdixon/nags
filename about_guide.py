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
    return '''<h3>Strong model-score candidates</h3>
<p><strong>Start with the highest Index in each race.</strong> Then look for both a strong Index for that race type and a high Yes count. The Candidates tab lists these horses in Index order, with Yes count and then the lead over the next runner used to break ties. Teal horse names mark the same candidates throughout the card, factors, details and scatter hovers. Candidates are model-score selections, not proven profitable bets.</p>''' + reference + '''
<p><strong>The model has already assessed the available evidence.</strong> Form, distance, going, course, draw, weight, official rating and trainer/jockey records already feed the Index and Yes values. You do not need to score those factors again by hand. The detail panel explains the model's assessment; it is not an additional independent recommendation.</p>
<p><strong>What does Yes add?</strong> It counts factor families whose contribution is positive against this field and whose evidence checks pass. Those contributions already help form the Index. Yes is an eligibility requirement and a tie-break here; it is not added to Index as another independent score. Related factors overlap.</p>
<p><strong>What remains outside this assessment?</strong> Late withdrawals, changed going or other updates missing from the file can make the saved card stale. The Index predicts rivals beaten, rather than a calibrated chance of winning: Index 70 is not a 70% win chance. It therefore does not supply a fair betting price or establish value at the offered odds. These are limits of the available data and model, not a request to redo its form analysis.</p>
<p><strong>Use Success to challenge the shortlist.</strong> Match race type, handicap status, Index, Yes and odds filters. Look at selections and profit %, not just win %. Small filtered samples can flatter a rule, and trying many cutoffs can find lucky patterns. Pick a simple rule and record its future results before treating it as established.</p>
<p class="footnote"><strong>Why the caution?</strong> The Index, Yes gates and combinations above are established using earlier history. The complete test year assesses them without changing the rules. Choosing new cutoffs after viewing Success results remains exploratory. This season was inspected in earlier project iterations, so forward results are still needed before treating any combination as established or profitable.</p>'''
