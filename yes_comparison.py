"""Compare identical shortlist rules under the original and calibrated Yes counts."""
import shutil

import pandas as pd

from candidate_review import build_review


def compare_policies(out, history, report, development, test, class_changes, history_sha, calibrated):
    legacy_dir = out/'.cache'/'legacy_yes_comparison'
    (legacy_dir/'tables').mkdir(parents=True, exist_ok=True)
    for phase in ['tune','test']:
        file = out/'tables'/f'{phase}_predictions.csv.gz'
        shutil.copyfile(file,legacy_dir/'tables'/file.name)

    def old_counts(rows):
        return rows.drop(columns='Factors_in_favour').rename(columns={'Legacy_factors_in_favour':'Factors_in_favour'})

    baseline = build_review(legacy_dir,history,report,old_counts(development),old_counts(test),class_changes,history_sha)
    rows=[]
    summary=[]
    for name, review, count in [('Fixed 0.10',baseline,'Legacy_factors_in_favour'),('Relative',calibrated,'Factors_in_favour')]:
        for bet,stats in review['totals'].items():
            stats = {**stats,'policy':name,'Bet_type':bet}
            rows.append(stats)
        summary.append({'policy':name,'mean_test_yes':float(test[count].mean()),
                        'selected_test_races':review['test_selected_races'],'totals':review['totals']})
    pd.DataFrame(rows).to_csv(out/'tables/yes_policy_comparison.csv',index=False)
    return summary
