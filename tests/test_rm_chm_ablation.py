"""Stage 9a (PLANS 2.30): CHM ablation variants and decision rule."""

import pandas as pd

from mezasargs_risk import models as M


def _pairs(lo_ii, lo_iii):
    rows = []
    for name, los in (("ii", lo_ii), ("iii", lo_iii)):
        for y, lo in zip((2021, 2022, 2023, 2024), los):
            rows.append({"pair": name, "subset": "jaunie", "year": y, "d_hit10": lo + 0.01, "d_hit10_lo": lo})
            rows.append({"pair": name, "subset": "visi", "year": y, "d_hit10": 0.05, "d_hit10_lo": 0.04})
    return pd.DataFrame(rows)


def test_chm_rule_needs_both_variants_in_3_of_4_years():
    r = M.chm_rule(_pairs([0.01, 0.01, 0.01, -0.01], [0.02, -0.001, 0.01, 0.01]))
    assert r["chm_gain_real"] and r["years_counting"]["ii"] == [2021, 2022, 2023]
    r = M.chm_rule(_pairs([0.01, 0.01, 0.01, 0.01], [0.02, -0.001, -0.01, 0.01]))
    assert not r["chm_gain_real"] and r["years_counting"]["iii"] == [2021, 2024]
    r = M.chm_rule(_pairs([0.0, 0.01, 0.01, 0.01], [0.01] * 4))          # lower bound exactly 0 does not count
    assert r["years_counting"]["ii"] == [2022, 2023, 2024]


def test_variants9a_feature_sets():
    b = M.VARIANTS9A["B_mono"]
    assert M.VARIANTS9A["B_chm_mono"] == M.VARIANTS7B["B_chm_mono"] and b == M.VARIANTS7B["B_mono"]
    assert M.VARIANTS9A["B_era_mono"] == b + ["era"] and M.VARIANTS9A["B_chm_imp_mono"] == b + M.CHM_IMP
    assert all(a in M.VARIANTS9A and c in M.VARIANTS9A for a, c in M.PAIRS9A.values())
    assert "era" not in M.MONO7B
