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
