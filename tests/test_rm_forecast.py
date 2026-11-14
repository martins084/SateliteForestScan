"""Stage 8a: risk classes of the forecast map (models.risk_classes)."""
import numpy as np

from mezasargs_risk import models as M


def test_risk_classes_percentiles_and_unscored_classes():
    p = np.r_[np.linspace(0, 1, 1000), np.nan, np.nan]
    in_set = np.r_[np.ones(1000), 0, 1]
    same = np.r_[np.zeros(1000), 0, 1]
    pct, cls = M.risk_classes(p, in_set, same)
    assert pct[999] == 100 and pct[0] == 0 and np.isnan(pct[1000:]).all()
    assert cls[1000] == 6 and cls[1001] == 5               # not scored: recently disturbed / existing focus t-1
    c = cls[:1000]
    assert (c == 1).sum() == 10 and (c == 2).sum() == 40 and (c == 3).sum() == 50 and (c == 4).sum() == 900
    assert (np.diff(c[::-1].astype(int)) >= 0).all()      # class never improves as the score falls


def test_risk_classes_ties_share_the_lowest_rank():
    pct, cls = M.risk_classes(np.r_[np.zeros(98), 1.0, 1.0], np.ones(100), np.zeros(100))
    assert (pct[:98] == 0).all() and (cls[:98] == 4).all()          # a big tied group at the bottom stays low
    assert pct[-1] == pct[-2] < 99 and (cls[-2:] == 2).all()        # a tie across the 1 % line goes to the lower class
