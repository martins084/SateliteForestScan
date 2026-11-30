"""Stage 8b (PLANS 2.28): s2forest cut vs EFDA class 3 helpers."""

import numpy as np

from mezasargs_risk import features as F
from mezasargs_risk import s2cut as S


def test_overlap_counts():
    s = np.zeros((4, 4), bool)
    e = np.zeros((4, 4), bool)
    s[0, :2] = True
    e[0, 1:3] = True
    dom = np.ones((4, 4), bool)
    r = S.overlap(s, e, dom)
    assert (r["n_s2"], r["n_efda"], r["n_both"]) == (2, 2, 1)
    assert r["precision"] == 0.5 and r["recall"] == 0.5 and abs(r["iou"] - 1 / 3) < 1e-12
    dom[0, 0] = False
    assert S.overlap(s, e, dom)["precision"] == 1.0
    assert np.isnan(S.overlap(np.zeros_like(s), e, dom)["precision"])


def test_size_class_and_patches():
    assert S.size_class([0.1, 0.5, 1.99, 2.0, 7]).tolist() == [0, 1, 1, 2, 2]
    m = np.zeros((5, 5), bool)
    m[0, 0] = m[1, 1] = True            # diagonal: one 8-connected patch of 2 cells
    m[4, 4] = True
    a = S.patch_area_ha(m)
    assert np.isclose(a[0, 0], 0.18) and np.isclose(a[4, 4], 0.09) and a[2, 2] == 0


def test_cut_features_match_year_features():
    rng = np.random.default_rng(1)
    shape = (40, 50)
    efda = {y: np.where(rng.random(shape) < 0.01, 3, 255).astype(np.uint8) for y in range(2010, 2024)}
    ctx = F.Ctx(shape=shape, efda=efda)
    f = F.year_features(ctx, 2024)
    g = S.cut_features({y: a == 3 for y, a in efda.items()}, 2024, shape)
    for k in g:
        assert np.array_equal(f[k], g[k]), k


def test_fixed_classes_and_weighted_quantile():
    p = np.array([0.9, 0.5, 0.3, 0.1])
    c = S.classes_fixed(p, {"top1": 0.8, "top5": 0.4, "top10": 0.2})
    assert c.tolist() == [1, 2, 3, 4]
    x = np.array([1.0, 2.0, 3.0])
    assert S.weighted_quantile(x, np.array([1, 1, 98]), 0.5) == 3.0
    assert S.weighted_quantile(x, np.array([98, 1, 1]), 0.5) == 1.0


def test_efda_cut_features_match_and_drop():
    rng = np.random.default_rng(2)
    shape = (30, 40)
    efda = {y: rng.choice(np.array([1, 2, 3, 255], np.uint8), size=shape, p=[0.01, 0.005, 0.02, 0.965]) for y in range(2005, 2024)}
    f = F.year_features(F.Ctx(shape=shape, efda=efda), 2024)
    g = F.efda_cut_features(efda, 2024, shape)
    for k in g:
        assert np.array_equal(f[k], g[k]), k
    h = F.efda_cut_features(efda, 2024, shape, drop=(2023,))
    e2 = {y: a for y, a in efda.items() if y != 2023}
    f2 = F.year_features(F.Ctx(shape=shape, efda=e2), 2024)     # a missing year reads as zeros (no disturbance)
    for k in h:
        assert np.array_equal(f2[k], h[k]), k
    assert (h["years_since_dist"] >= g["years_since_dist"]).all()
