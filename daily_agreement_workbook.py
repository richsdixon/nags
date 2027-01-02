"""Export held-out daily pick agreement by handicap status to an Excel workbook."""

from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from card_gaps import add_index_gaps


KEYS = ['RaceDate', 'race_key', 'Horse']
GROUPS = ['All', 'Handicap', 'Non-Handicap', 'Unknown']
METHODS = {
    'Win': [('Win %', 'win_chance'), ('Gw', 'Gw'), ('Index', 'Index'), ('Yes', 'Factors_in_favour')],
    'Each-way': [('Place %', 'place_chance'), ('Gp', 'Gp'), ('Index', 'Index'), ('Yes', 'Factors_in_favour')],
}
SUMMARY_COLUMNS = ['Handicap group', 'Daily race limit', 'Rule', 'Required methods',
                   'Methods required', 'Bets', 'Days with a bet', 'Races', 'Wins', 'Placed',
                   'Staked (£)', 'Returned (£)', 'Profit (£)', 'ROI', 'Win rate',
                   'Place rate', 'Median fractional odds']
AUDIT_COLUMNS = ['Bet type', 'Daily race limit', 'Date', 'Course', 'Time', 'Horse',
                 'Race type', 'Handicap group', 'Race key', 'Odds (fractional)', 'Index',
                 'Yes', 'Gw', 'Gp', 'Win %', 'Place %', 'Methods selecting horse',
                 'Number of methods', 'Position', 'Places', 'Runners', 'Won', 'Placed',
                 'Staked (£)', 'Returned (£)', 'Profit (£)']


def load_test(tables):
    columns = ['RaceDate', 'race_key', 'Horse', 'Course', 'Time', 'Race Type + Handicap',
               'handicap_type', 'FPos', 'Places', 'Run', 'Index', 'Rank',
               'odds_fractional', 'Factors_in_favour', 'win', 'placed',
               'settled_bets', 'strategy_stake', 'strategy_return']
    results = pd.read_csv(tables / 'test_success_candidates.csv.gz', usecols=columns)
    chances = pd.read_csv(tables / 'relative_chance_test.csv.gz',
                          usecols=['race_key', 'Horse', 'win_chance', 'place_chance'])
    rows = results.merge(chances, on=['race_key', 'Horse'], validate='one_to_one')
    if len(rows) != len(results) or rows.duplicated(KEYS).any():
        raise ValueError('Held-out chance rows do not match the settlement rows')
    rows['reserve'] = False  # Historical fields contain only runners with a result.
    rows = add_index_gaps(rows).drop(columns='reserve')
    rows['handicap_type'] = rows.handicap_type.fillna('Unknown')
    if not rows.handicap_type.isin(GROUPS[1:]).all():
        raise ValueError('Unrecognised handicap classification in held-out rows')
    return rows


def daily_selection(rows, metric, race_limit):
    eligible = rows.loc[rows[metric].notna()]
    race_best = eligible.groupby(['RaceDate', 'race_key'])[metric].transform('max')
    leaders = eligible.loc[eligible[metric].eq(race_best)].copy()
    races = leaders.groupby(['RaceDate', 'race_key'], as_index=False)[metric].first()
    cutoff = races.groupby('RaceDate')[metric].transform(
        lambda values: values.nlargest(min(race_limit, len(values))).iloc[-1])
    selected_races = races.loc[races[metric].ge(cutoff), ['RaceDate', 'race_key']]
    return leaders.merge(selected_races, on=['RaceDate', 'race_key'], validate='many_to_one')[KEYS]


def summarise(rows, handicap_group, race_limit, rule, methods):
    bets = len(rows)
    stake = float(rows.strategy_stake.sum())
    returned = float(rows.strategy_return.sum())
    return {'Handicap group': handicap_group, 'Daily race limit': race_limit,
            'Rule': rule, 'Required methods': methods,
            'Methods required': len(methods.split(' + ')) if methods != 'Any 2+' else 2,
            'Bets': bets, 'Days with a bet': int(rows.RaceDate.nunique()),
            'Races': int(rows.race_key.nunique()), 'Wins': int(rows.win.sum()),
            'Placed': int(rows.placed.sum()) if rule.startswith('Each-way') else None,
            'Staked (£)': stake, 'Returned (£)': returned, 'Profit (£)': returned - stake,
            'ROI': returned / stake - 1 if stake else None,
            'Win rate': float(rows.win.sum()) / bets if bets else None,
            'Place rate': float(rows.placed.sum()) / bets if bets and rule.startswith('Each-way') else None,
            'Median fractional odds': float(rows.odds_fractional.median()) if bets else None}


def build_results(rows):
    summaries = {'Win': [], 'Each-way': []}
    audits = []
    total_days = rows.RaceDate.nunique()
    for bet_type, method_list in METHODS.items():
        price_ok = (rows.odds_fractional.ge(0) & rows.odds_fractional.lt(5)
                    if bet_type == 'Win' else rows.odds_fractional.ge(5))
        pool = rows.loc[price_ok]
        if not pool.settled_bets.eq(1).all() or not pool.strategy_stake.eq(1).all():
            raise ValueError(f'{bet_type} cohort has an unsettled or non-£1 bet')
        labels = [name for name, _ in method_list]
        for race_limit in (1, 2, 3):
            chosen = []
            for name, metric in method_list:
                picked = daily_selection(pool, metric, race_limit)
                picked['method'] = name
                chosen.append(picked)
            membership = (pd.concat(chosen, ignore_index=True)
                          .groupby(KEYS, sort=False).method
                          .agg(lambda values: tuple(sorted(values)))
                          .reset_index(name='methods'))
            selected = membership.merge(pool, on=KEYS, validate='one_to_one')
            selected['method_count'] = selected.methods.map(len)
            selected['bet_type'] = bet_type
            selected['daily_race_limit'] = race_limit
            audits.append(selected)
            for handicap_group in GROUPS:
                part = (selected if handicap_group == 'All' else
                        selected.loc[selected.handicap_type.eq(handicap_group)])
                for name in labels:
                    standalone = part.loc[part.methods.map(lambda methods: name in methods)]
                    only = part.loc[part.methods.map(lambda methods: methods == (name,))]
                    summaries[bet_type].append(summarise(
                        standalone, handicap_group, race_limit,
                        f'{bet_type}: single method', name))
                    summaries[bet_type].append(summarise(
                        only, handicap_group, race_limit,
                        f'{bet_type}: only this method', name))
                overlap = part.loc[part.method_count.ge(2)]
                summaries[bet_type].append(summarise(
                    overlap, handicap_group, race_limit,
                    f'{bet_type}: any agreement', 'Any 2+'))
                for count in (2, 3, 4):
                    for subset in combinations(labels, count):
                        matched = part.loc[part.methods.map(
                            lambda methods: set(subset).issubset(methods))]
                        summaries[bet_type].append(summarise(
                            matched, handicap_group, race_limit,
                            f'{bet_type}: inclusive agreement', ' + '.join(subset)))
    return summaries, pd.concat(audits, ignore_index=True), total_days


def format_sheet(sheet, headers, currency=(), percent=(), integer=(), widths=None):
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = f'A1:{get_column_letter(len(headers))}{sheet.max_row}'
    sheet.sheet_view.showGridLines = False
    for cell in sheet[1]:
        cell.fill = PatternFill('solid', fgColor='17365D')
        cell.font = Font(color='FFFFFF', bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical='center')
    sheet.row_dimensions[1].height = 30
    for column, header in enumerate(headers, 1):
        letter = get_column_letter(column)
        sheet.column_dimensions[letter].width = (widths or {}).get(header, min(36, max(13, len(header) + 2)))
        for cells in sheet.iter_cols(min_col=column, max_col=column, min_row=2):
            for cell in cells:
                if header in currency:
                    cell.number_format = '£#,##0.00;[Red](£#,##0.00)'
                elif header in percent:
                    cell.number_format = '0.0%;[Red](0.0%)'
                elif header in integer:
                    cell.number_format = '#,##0'
    for row in sheet.iter_rows(min_row=2):
        if row[0].row % 2 == 0:
            for cell in row:
                cell.fill = PatternFill('solid', fgColor='F0F5FA')


def write_workbook(tables, output=None):
    tables = Path(tables)
    rows = load_test(tables)
    summaries, audits, days = build_results(rows)
    start, end = rows.RaceDate.min(), rows.RaceDate.max()
    output = Path(output or tables / f'daily_agreement_handicap_{start}_to_{end}.xlsx')
    output.parent.mkdir(parents=True, exist_ok=True)
    book = Workbook()
    readme = book.active
    readme.title = 'Read Me'
    lines = [
        'Daily pick agreement by handicap status',
        f'Held-out test: {start} to {end}; {days} racing days; {rows.race_key.nunique():,} races.',
        'Each of four methods selects its top 1, 2 or 3 eligible races across each day. Normally one horse per race; all score ties within a selected race or at the daily boundary are included.',
        'The odds gate is applied before daily selection: Win uses fractional odds 0 to less than 5/1; Each-way uses 5/1 or longer.',
        'Gw and Gp use the complete historical race before the odds gate. Gp uses the recorded historical Places, without later bookmaker offers.',
        'Handicap/Non-Handicap is applied after the daily selections. Unknown is retained separately so subgroup totals add to All.',
        'Single method = every horse picked by that one method, even if other methods also picked it. This reproduces the standalone strategies.',
        'Only this method = selected by exactly that one method, useful as an exclusive singleton comparison.',
        'Inclusive agreement = selected by every named method; additional methods are allowed. Thus every triple is contained in its relevant pairs.',
        'Any 2+ = selected by at least two methods. A horse is staked once within a rule, irrespective of method count.',
        'Win stake: £1 win. Each-way stake: 50p win and 50p place, £1 total. Returns include returned stakes and use the saved standard place terms and dead-heat credits.',
        'Returns retain full calculated precision; Excel displays pounds to two decimals. These are historical recorded odds, without promotions or bookmaker payout rounding.',
        'These results are exploratory: multiple rules have been inspected on this same test period. Positive ROI is not an independently confirmed betting rule.',
        'Win and Each-way sheets contain all single and agreement results. Picks Audit contains each selected horse once per bet type and daily limit, with the selecting methods and settlement.',
    ]
    for line in lines:
        readme.append([line])
    readme.column_dimensions['A'].width = 110
    for index, cell in enumerate(readme['A'], 1):
        cell.alignment = Alignment(wrap_text=True, vertical='top')
        readme.row_dimensions[index].height = 30 if index > 2 else 26
    readme['A1'].font = Font(bold=True, size=16, color='17365D')
    for bet_type, sheet_name in [('Win', 'Win ROI'), ('Each-way', 'Each-way ROI')]:
        sheet = book.create_sheet(sheet_name)
        sheet.append(SUMMARY_COLUMNS)
        for item in summaries[bet_type]:
            sheet.append([item[column] for column in SUMMARY_COLUMNS])
        format_sheet(sheet, SUMMARY_COLUMNS,
                     currency={'Staked (£)', 'Returned (£)', 'Profit (£)'},
                     percent={'ROI', 'Win rate', 'Place rate'},
                     integer={'Bets', 'Days with a bet', 'Races', 'Wins', 'Placed'},
                     widths={'Required methods': 42, 'Rule': 33, 'Handicap group': 20})
    audit = book.create_sheet('Picks Audit')
    audit.append(AUDIT_COLUMNS)
    for _, row in audits.iterrows():
        audit.append([row['bet_type'], row['daily_race_limit'], row['RaceDate'],
                      row['Course'], str(row['Time']).zfill(4), row['Horse'],
                      row['Race Type + Handicap'], row['handicap_type'], row['race_key'],
                      row['odds_fractional'], row['Index'], row['Factors_in_favour'],
                      row['Gw'] if pd.notna(row['Gw']) else None,
                      row['Gp'] if pd.notna(row['Gp']) else None,
                      row['win_chance'], row['place_chance'],
                      ' + '.join(row['methods']), row['method_count'],
                      row['FPos'], row['Places'], row['Run'], row['win'], row['placed'],
                      row['strategy_stake'], row['strategy_return'],
                      row['strategy_return'] - row['strategy_stake']])
    format_sheet(audit, AUDIT_COLUMNS,
                 currency={'Staked (£)', 'Returned (£)', 'Profit (£)'},
                 percent={'Win %', 'Place %'},
                 widths={'Race key': 38, 'Methods selecting horse': 44,
                         'Horse': 25, 'Race type': 25, 'Course': 20})
    temporary = output.with_suffix('.tmp.xlsx')
    book.save(temporary)
    temporary.replace(output)
    check = load_workbook(output, read_only=True, data_only=True)
    assert set(check.sheetnames) == {'Read Me', 'Win ROI', 'Each-way ROI', 'Picks Audit'}
    print(f'Wrote {output}: {len(summaries["Win"])} win rows, '
          f'{len(summaries["Each-way"])} each-way rows, {len(audits)} audit selections')
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tables', default='tables', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    write_workbook(args.tables, args.output)
