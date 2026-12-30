"""Learn what a notably positive contribution looks like before the test year."""
import numpy as np

from factor_rules import MIN_EFFECT, yes_mask

PERCENTILE = .75
MIN_REFERENCE = 200


def centered_effects(frame, values):
    """Compare with the active field's mean contribution, in Index points."""
    import pandas as pd

    series = pd.Series(values, index=frame.index)
    return ((series-series.where(~frame.reserve).groupby(frame.race_key).transform('mean'))*100).to_numpy()


def fit_thresholds(frame, windows, factors, effects, support, reliable, report):
    """Fit only supported, positive effects from the pre-test development rows."""
    import pandas as pd

    start = pd.Timestamp(report['tuning_start'])
    end = pd.Timestamp(report['tuning_end'])
    if end >= pd.Timestamp(report['test_start']) or not frame.RaceDate.between(start, end).all():
        raise ValueError('Yes thresholds can only use pre-test development races')
    windows = np.asarray(windows)
    thresholds = {window:{} for window in sorted(set(windows))}
    records = []
    for i, factor in enumerate(factors):
        valid = np.array([reliable.get((window, factor), False) for window in windows])
        # Pass a neutral above-floor value to apply the shared gate and support checks.
        usable = yes_mask(frame, factor, np.ones(len(frame)), support[:, i], valid)
        positive = usable & (effects[:, i]>0)
        pool = effects[positive, i]
        for window, table in thresholds.items():
            local = effects[positive & (windows==window), i]
            if len(local)>=MIN_REFERENCE:
                values, source = local, 'Factor and window'
            elif len(pool)>=MIN_REFERENCE:
                values, source = pool, 'Factor across windows'
            else:
                values, source = [], 'Absolute floor'
            quantile = float(np.quantile(values,PERCENTILE)) if len(values) else None
            threshold = max(MIN_EFFECT,quantile) if quantile is not None else MIN_EFFECT
            table[factor] = threshold
            records.append({'window':window,'factor':factor,'threshold_points':threshold,'reference_positive':len(values),
                            'window_positive':len(local),'source':source,'development_start':str(start.date()),
                            'development_end':str(end.date())})
    return {'thresholds':thresholds,'records':records,'percentile':PERCENTILE,'minimum_reference':MIN_REFERENCE,
            'absolute_floor':MIN_EFFECT,'development_end':str(end.date())}


def threshold_values(policy, windows, factor):
    return np.array([policy['thresholds'].get(window,{}).get(factor,MIN_EFFECT) for window in windows])


def calibrated_mask(frame, factor, effect, support, valid, thresholds):
    return yes_mask(frame,factor,effect,support,valid) & (np.asarray(effect)>thresholds)
