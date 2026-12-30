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
<p>The table below describes relatively high Index/Yes scores using earlier development data. These reference cutoffs do not establish profitable bets and no longer determine Candidates by themselves. The Candidates tab instead applies the win and each-way screens above.</p>''' + reference + '''
<p><strong>Reserves and ordering.</strong> Reserves are always available in the card and shown with mid-grey names, including details and scatter hovers. They stay visible alongside the Top ranked / Rank within places selections, but remain provisional and unranked; they never qualify as Candidates or affect active-field comparisons. Course, race, search and odds filters still apply. Card and Factors default to race time ascending, then odds ascending within each race, then Index descending for equal odds. The top panel lets you choose race order, runner order and a tie-break independently. Turn off Keep races together for whole-card sorting. Reset restores the default hierarchy; Candidates retain their separate evidence order.</p>
<p><strong>Blue bars behind scores.</strong> Index bars show historical percentile among the frozen test-year runner forecasts: empty at the 1st percentile, half-full at the median and full at the 99th, clamped outside that range and interpolated between percentile reference points. This is linear in percentile, not a linear raw-Index scale or a winning probability. Yes bars are linear from zero to the total factor-family count (16 in this snapshot). The numbers, ranks and eligibility do not change. <a href="tables/score_display_scale.json">Historical bar reference</a>.</p>
<p><strong>The model has already assessed the available evidence.</strong> Form, distance, going, course, draw, weight, official rating and trainer/jockey records already feed the Index and Yes values. You do not need to score those factors again by hand. The detail panel explains the model's assessment; it is not an additional independent recommendation.</p>
<p><strong>What does Yes add?</strong> It counts factor families whose contribution is above its development threshold against this field and whose evidence checks pass. Those contributions already help form the Index. Yes is an eligibility requirement and a tie-break here; it is not added to Index as another independent score. Related factors overlap.</p>
<p><strong>What remains outside this assessment?</strong> Late withdrawals, changed going or other updates missing from the file can make the saved card stale. The Index predicts rivals beaten, rather than a calibrated chance of winning: Index 70 is not a 70% win chance. It therefore does not supply a fair betting price or establish value at the offered odds. These are limits of the available data and model, not a request to redo its form analysis.</p>
<p><strong>Use Success to challenge the shortlist.</strong> Match race type, handicap status, Index, Yes and odds filters. Look at selections and profit %, not just win %. Small filtered samples can flatter a rule, and trying many cutoffs can find lucky patterns. Pick a simple rule and record its future results before treating it as established.</p>
<p class="footnote"><strong>Why the caution?</strong> The Index, Yes gates and combinations above are established using earlier history. The rolling test year assesses them without changing the rules. Choosing new cutoffs after viewing Success results remains exploratory. This season was inspected in earlier project iterations, so forward results are still needed before treating any combination as established or profitable.</p>'''


def bet_candidate_guide(success):
    meta = success.get('meta', {}).get('candidates', {})
    if meta.get('version') not in (3,4):
        return ''
    def stats(record):
        roi = record['profit_pct']
        return f"{record['bets']:,} / {roi:+.1f}%" if roi is not None else '—'
    yes_rows = ''.join(
        f"<tr><td>{escape(row['policy'])}</td><td>{row['mean_test_yes']:.2f}</td>"
        f"<td>{stats(row['totals']['Win'])}</td><td>{stats(row['totals']['Each-way'])}</td></tr>"
        for row in meta.get('yes_comparison',[]))
    yes_comparison = f'''<h3>What earns a Yes</h3>
<p>A factor needs a clear enough advantage over the field average. The required contribution is the upper quartile of positive effects for that factor and form window in the development period, with a minimum of 0.10 Index points. This uses only runners that meet the evidence and data checks. Small groups fall back to the same factor across windows, then to the minimum if there are fewer than 200 positive examples. Select a horse to see the contribution and the threshold side by side.</p>
<div class="table-wrap"><table class="guide-table"><caption>Same betting screens, two Yes definitions on the rolling test</caption><thead><tr><th>Yes rule</th><th>Average Yes per runner</th><th>Win bets / profit %</th><th>Each-way bets / profit %</th></tr></thead><tbody>{yes_rows}</tbody></table></div>
<p>The relative rule measures whether an advantage is large for that factor. The two betting rows use the same shortlist criteria, with development eligibility recalculated under each rule. Returns describe this test year at recorded prices.</p>
<p><a href="tables/yes_thresholds.csv" download>Factor thresholds</a> · <a href="tables/yes_factor_comparison.csv" download>Yes counts by factor and window</a> · <a href="tables/yes_policy_comparison.csv" download>Betting comparison</a></p>''' if yes_rows else ''
    group_rows = ''.join(f"<tr><td>{escape(r['Bet_type'])}</td><td>{escape(r['race_type'])}</td>"
        f"<td>{escape(r['handicap_type'])}</td><td>{stats(r['development'])}</td>"
        f"<td>{stats(r['test'])}</td><td>{'Yes' if r['eligible'] else 'No'}</td></tr>" for r in meta['groups'])
    labels = {
        'All in group':'All races in comparison',
        'Crowding=Close Index lead':'Top two less than 3 Index points apart',
        'Crowding=Clear Index lead':'Top two at least 3 Index points apart',
        'Model_role=Behind Index leader':'Runner behind the Index leader',
        'Model_role=Index leader':'Index leader',
        'Class_move=Up in class':'Up in class',
        'Class_move=Down in class':'Down in class',
        'Class_move=Similar class':'Similar class',
        'Class_move=Unclassified or no prior class':'Unclassified or no prior class',
    }
    standout_rows = ''.join(f"<tr><td>{escape(r['Bet_type'])}</td><td>{escape(r['race_type'])}</td>"
        f"<td>{escape(r['handicap_type'])}</td><td>{stats(r['development'])}</td><td>{stats(r['test'])}</td>"
        f"<td>{'Yes' if r['eligible'] else 'No'}</td></tr>" for r in meta.get('standout_groups',[]))
    standouts = f'''<h3>Standouts with a large lead</h3>
<p>Standouts first pass the race and price checks. A lead of 10 Index points, or at least three more Yeses with a lead of at least three Index points, flags a horse. For win, the Index comparison is the second-ranked horse and the Yes comparison is the highest other Yes count. For each-way, the comparisons are the highest Index and highest Yes among horses ranked outside the paid places. Both leads are preferred when several runners qualify.</p>
<p>Each standout group has its own development results and can earn a shortlist place independently of the regular group. The same 60-bet and −15% development limits apply. The betting shortlist takes a supported standout first, then checks the regular route, with a maximum of one pick per bet type. Purple names are standouts to review when their separate group has insufficient development support. Red names are shortlisted candidates. The historical test year shows the returns for both routes and played no part in their eligibility.</p>
<div class="table-wrap"><table class="guide-table"><caption>Standout screen by race type · selections / profit %</caption><thead><tr><th>Bet</th><th>Race type</th><th>Handicap</th><th>Development</th><th>Rolling test</th><th>Eligible from development</th></tr></thead><tbody>{standout_rows}</tbody></table></div>
<p><a href="tables/standout_diagnostics.csv" download>Compare regular, Index-only, Yes-only and combined-lead results</a> · <a href="tables/standout_backtest.csv.gz" download>Standout bet audit</a></p>''' if standout_rows else ''
    distance = meta.get('distance_review', {})
    distance_text = ''
    if distance.get('paired'):
        examples = [f"{r['race_type']} {r['handicap']} {r['bet']} ({r['distance']}, "
                    f"{r['development_bets']} development bets at {r['development_profit']:+.1f}%, "
                    f"{r['test_bets']} test bets at {r['test_profit']:+.1f}%)" for r in distance['positive_both']]
        distance_text = (f"<p>{distance['covered']} of {distance['paired']} distance groups seen in both periods "
                         f"had at least {meta['minimum_bets']} bets in each. {len(examples)} of those returned a profit in both periods. "
                         + (escape(' · '.join(examples))+'. ' if examples else '')
                         + "This comparison explores many groups and leaves distance outside the candidate screen.</p>")
    for r in meta['diagnostics']:
        name = r['breakdown']
        if name.startswith('Places=') and name.endswith(' / Model_role=Behind Index leader'):
            places = name.split('=',1)[1].split(' / ',1)[0]
            labels[name] = f"Behind Index leader, {int(float(places))} paid places"
    diagnostic_rows = ''.join(f"<tr><td>{escape(r['Bet_type'])}</td><td>{escape(r['sample'])}</td>"
        f"<td>{labels[r['breakdown']]}</td><td>{stats(r)}</td><td>{r['profitable_pct']:.1f}%</td>"
        f"<td>{'Small sample' if r['small_sample'] else ''}</td></tr>"
        for r in meta['diagnostics'] if r['breakdown'] in labels
        and (r['breakdown'].startswith(('Crowding','Class_move')) and r['sample']=='Baseline'
             or r['breakdown'].startswith(('Model_role','Places=')) and r['Bet_type']=='Each-way' and r['sample']=='Screen'
             or r['breakdown']=='All in group'))
    return f'''<h3>Where the latest year goes</h3>
<p>The 12 months from {escape(meta['test_start'])} to {escape(meta['test_end'])} are reserved for testing. The Index models and Yes rules are built with earlier data, and form records for the test and Card stop at the cutoff. As new results arrive, older records roll into training. Current race conditions feed the Index. Odds are used to screen and settle bets.</p>
{yes_comparison}
<h3>How to read Candidates</h3>
<p>Red names are horses shortlisted for a closer look. Each race can have one win candidate and one each-way candidate. Either can be absent. The test bets and profit % in the table describe the historical strategy for that type of race.</p>
<ul><li><strong>Win.</strong> The Index leader is priced below 5/1, leads by at least three Index points and has at least as many Yeses as the second-ranked runner. Stakes are £1.</li>
<li><strong>Each-way.</strong> The horse is priced at 5/1 or longer, ranks within the paid places on raw Index, is within 12 Index points of the leader and has more Yeses than the field median. The highest Index among those horses gets the slot. The race needs at least five runners, a supplied place count and standard place terms. Stakes are 50p win plus 50p place.</li></ul>
<p>Each screen is checked separately by race type and handicap status. To appear on the Card, its group needs at least {meta['minimum_bets']} bets and a return of at least {meta['minimum_development_roi']:+.0f}% in development. That floor permits modest historical losses and removes the requirement for proof of profit. The rolling test measures returns and the share of bets that made a profit. A negative result is visible in the tables. These historical results use recorded prices, which may be starting prices. The test dates overlap earlier analyses, so future bets provide a fresh check.</p>
<div class="table-wrap"><table class="guide-table"><caption>Candidate screens by race type · selections / profit %</caption><thead><tr><th>Bet</th><th>Race type</th><th>Handicap</th><th>Development</th><th>Rolling test</th><th>Eligible from development</th></tr></thead><tbody>{group_rows}</tbody></table></div>
{standouts}
<h3>Close races, outsiders, class and distance</h3>
<p>The baseline takes the Index leader below 5/1 for win bets, or the highest Index among runners at 5/1 or above within the paid places for each-way. The screen adds the checks above. The each-way search considers runners behind the Index leader, with the actual place count setting its rank limit. The diagnostics CSV splits returns by places, market position, odds band, class movement and distance band, within race type and handicap status. Smaller groups are marked and distance does not set another eligibility rule.</p>
<p>Class is already in the Index, including the difference between today’s class and the horse’s average in its form window. Lower class numbers indicate a higher grade. The comparison uses a half-class difference to distinguish moves and keeps missing class separate, including unclassified Irish races. Class stays within the Race conditions factor.</p>
{distance_text}
<div class="table-wrap"><table class="guide-table"><caption>Rolling test diagnostics across race types · selections / profit %</caption><thead><tr><th>Bet</th><th>Sample</th><th>Comparison</th><th>Test</th><th>Profitable tickets</th><th>Coverage</th></tr></thead><tbody>{diagnostic_rows}</tbody></table></div>
<p><a href="tables/candidate_diagnostics.csv" download>Full subgroup diagnostics</a> · <a href="tables/candidate_test_bets.csv.gz" download>Held-out candidate bets</a> · <a href="notes.html">Model notes</a></p>'''
