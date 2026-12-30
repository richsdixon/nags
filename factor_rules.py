"""Shared Card and held-out Success rules for a factor's Yes label."""
import numpy as np

MIN_EFFECT = .1
MIN_SUPPORT = {'Form':2,'Distance':1,'Going':1,'Course':1,'Race type':1,
    'Trainer':20,'Jockey':20,'Partnerships':3,'Draw':30,'Aids':10}
MEASUREMENT_FIELDS = {'Rating':'OR','Weight':'Weight','Age':'Age','Draw':'Draw','Freshness':'rest_days'}


def yes_mask(frame, factor, contribution, support, validated):
    result = (np.asarray(contribution)>MIN_EFFECT) & np.asarray(validated,dtype=bool)
    result &= np.asarray(support)>=MIN_SUPPORT.get(factor,0)
    if 'reserve' in frame:
        result &= ~frame.reserve.to_numpy(dtype=bool)
    column = MEASUREMENT_FIELDS.get(factor)
    if column:
        result &= frame[column].notna().to_numpy()
    return result


EVIDENCE_PHASES = frozenset({'pretest_h1', 'pretest_h2'})


def evidence_gate(evidence, test_start):
    """Require confirmation in both development halves; reject any test-period input."""
    import pandas as pd
    required = {'window','factor','phase','positive_evidence','validation_start',
                'validation_end','model_training_end'}
    if not required.issubset(evidence.columns):
        raise ValueError('Factor evidence lacks pre-test provenance')
    start = pd.to_datetime(evidence.validation_start)
    end = pd.to_datetime(evidence.validation_end)
    trained = pd.to_datetime(evidence.model_training_end)
    if (not evidence.phase.isin(EVIDENCE_PHASES).all() or start.isna().any()
            or end.isna().any() or trained.isna().any()
            or not (start.le(end) & end.lt(pd.Timestamp(test_start)) & trained.lt(start)).all()):
        raise ValueError('Factor evidence must come only from earlier held-out development races')
    return {(window,factor):len(group)==2 and set(group.phase)==EVIDENCE_PHASES
            and group.positive_evidence.eq(True).all()
            for (window,factor),group in evidence.groupby(['window','factor'])}
