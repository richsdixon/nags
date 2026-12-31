import unittest

import pandas as pd

from bookmaker_offers import offered_races, parse_offers


PAGE = '''<h1>Extra Place Offers Today</h1><h2>Thursday 31st December 2026</h2>
<h2 class="mbb-offer-list__extra-places__race">13:15 Warwick (14 runners)</h2>
<p class="mbb-offer-list__extra-places__places"><strong>(5 places, 1/5 odds)</strong></p>
<p class="mbb-offer-list__extra-places__bookmakers">Sky Bet (12+)<br>Ladbrokes (16+)<br>William Hill (12+)<br>bet365</p>
<p class="mbb-offer-list__extra-places__places"><strong>(4 places, 1/4 odds)</strong></p>
<p class="mbb-offer-list__extra-places__bookmakers">Ladbrokes (11+)</p>'''


class BookmakerOffersTests(unittest.TestCase):
    def test_date_gate_and_separate_bookmaker_terms(self):
        offers, error = parse_offers(PAGE, '2026-12-31')
        self.assertIsNone(error)
        key = ('warwick', '1315')
        self.assertEqual(offers[(key, 'Sky Bet')]['places'], 5)
        self.assertEqual(offers[(key, 'Ladbrokes')]['places'], 4)
        self.assertEqual(offers[(key, 'Ladbrokes')]['fraction'], .25)
        self.assertEqual(offers[(key, 'William Hill')]['places'], 5)
        self.assertEqual(offers[(key, 'bet365')]['minimum_runners'], 0)
        self.assertEqual(parse_offers(PAGE, '2027-01-01')[0], {})
        self.assertEqual(parse_offers('<h1>Extra Place Offers Today</h1>', '2026-12-31')[0], {})

    def test_course_and_time_match_with_runner_gate(self):
        offers, _ = parse_offers(PAGE, '2026-12-31')
        card = pd.DataFrame([{'race_key':'a','Course':'Warwick','Time':1315,'Places':3,
            'reserve':False} for _ in range(14)] + [{'race_key':'b','Course':'Warwick',
            'Time':1400,'Places':3,'reserve':False}])
        self.assertEqual(offered_races(card, offers, 'Sky Bet')['a']['places'], 5)
        self.assertEqual(offered_races(card, offers, 'Ladbrokes')['a']['places'], 4)
        self.assertEqual(offered_races(card, offers, 'William Hill')['a']['places'], 5)
        self.assertEqual(offered_races(card, offers, 'bet365')['a']['places'], 5)
        smaller = card.iloc[:10]
        self.assertEqual(offered_races(smaller, offers, 'Sky Bet'), {})


if __name__ == '__main__':
    unittest.main()
