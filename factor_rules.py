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
