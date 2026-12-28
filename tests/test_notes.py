import copy
import json
import re
import shutil
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from model_notes import write_readable_notes


class GuideHTML(HTMLParser):
    def __init__(self):
        super().__init__();self.ids=[];self.anchors=[];self.tables=0;self.scripts=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if 'id' in attrs:self.ids.append(attrs['id'])
        if tag=='a' and attrs.get('href','').startswith('#'):self.anchors.append(attrs['href'][1:])
        self.tables+=tag=='table';self.scripts+=tag=='script'


class NotesTests(unittest.TestCase):
    def setUp(self):
        self.manifest=json.loads((ROOT/'run_manifest.json').read_text())
        self.report=self.manifest['validation']
        self.audit=json.loads((ROOT/'tables/data_audit.json').read_text())
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.out=Path(self.tmp.name);(self.out/'tables').mkdir()
        shutil.copy2(ROOT/'run_manifest.json',self.out/'run_manifest.json')
        shutil.copy2(ROOT/'tables/feature_importance.csv',self.out/'tables/feature_importance.csv')
        write_readable_notes(self.out,self.report,self.audit)
        self.text=(self.out/'notes.md').read_text();self.html=(self.out/'notes.html').read_text()

    def test_source_fields_results_and_thresholds_are_retained(self):
        for column in self.audit['input_columns']:
            self.assertIn('`'+column+'`',self.text)
        score=self.report['test']
        for value in [f"{score['prb_rmse']:.4f}",f"{score['neutral_prb_rmse']:.4f}",
            f"{score['top_pick_win_rate']:.1%}",f"{score['market_favourite_win_rate']:.1%}",
            f"{score['model_mean_prb_fully_rated']:.3f}",f"{score['top_OR_mean_prb_fully_rated']:.3f}",
            f"{self.audit['historical_rows_used']:,}",f"{self.audit['historical_races_used']:,}",
            '1,000','1.96','1,200','0.10','-999','5–8','20–40','180','730',
            'one permutation','no multiple-testing correction','future holdout','not a return-on-investment backtest']:
            self.assertIn(value,self.text)
        self.assertNotRegex(self.text,r'\$[a-z_]+')

    def test_html_has_real_tables_and_valid_contents_links(self):
        parsed=GuideHTML();parsed.feed(self.html)
        self.assertGreaterEqual(parsed.tables,15)
        self.assertEqual(len(parsed.anchors),11)
        self.assertTrue(set(parsed.anchors).issubset(parsed.ids))
        self.assertEqual(len(parsed.ids),len(set(parsed.ids)))
        self.assertEqual(parsed.scripts,0)
        self.assertIn('Download Markdown',self.html)
        self.assertIn('<pre><code',self.html)

    def test_generation_is_repeatable_and_leaves_inputs_unchanged(self):
        before=copy.deepcopy((self.report,self.audit))
        write_readable_notes(self.out,self.report,self.audit)
        self.assertEqual(self.text,(self.out/'notes.md').read_text())
        self.assertEqual(self.html,(self.out/'notes.html').read_text())
        self.assertEqual(before,(self.report,self.audit))

    def test_guide_describes_changed_validation_without_old_claims(self):
        report=copy.deepcopy(self.report)
        report['test']['prb_rmse']=report['test']['neutral_prb_rmse']+0.1
        write_readable_notes(self.out,report,self.audit)
        self.assertIn('does not improve on the neutral PRB baseline',(self.out/'notes.md').read_text())


if __name__=='__main__':unittest.main()
