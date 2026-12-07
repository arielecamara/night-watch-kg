"""M4 unit tests on synthetic data (no raw files needed)."""
import numpy as np
import pytest

from night_watch_kg.stats import (
    EXPECTED_STAT_KEYS,
    appendix_keys,
    cell_stats,
    maxrf_prefix,
    measurement_id,
    mm_to_cell_idx,
    native_pixel_cells,
)


def test_cell_stats_known_block():
    # one cell of 16 px: eight zeros and values 1..8
    v = np.array([0] * 8 + list(range(1, 9)))
    s = cell_stats(np.zeros(16, int), v, 1, with_nonzero=True)
    assert s["count"][0] == 16
    assert s["mean"][0] == pytest.approx(v.mean())
    assert s["median"][0] == pytest.approx(np.median(v))  # (0 + 1) / 2 = 0.5
    assert s["min"][0] == 0 and s["max"][0] == 8
    assert s["std"][0] == pytest.approx(v.std(ddof=0))
    assert s["nonzero_pct"][0] == pytest.approx(50.0)


def test_cell_stats_matches_numpy_per_cell():
    rng = np.random.default_rng(1)
    idx = rng.integers(0, 7, 500)
    v = rng.integers(0, 256, 500)
    s = cell_stats(idx, v, 8, with_nonzero=True)
    for c in range(7):
        x = v[idx == c]
        assert s["count"][c] == len(x)
        assert s["mean"][c] == pytest.approx(x.mean())
        assert s["median"][c] == pytest.approx(np.median(x))
        assert (s["min"][c], s["max"][c]) == (x.min(), x.max())
        assert s["std"][c] == pytest.approx(x.std(ddof=0))
        assert s["nonzero_pct"][c] == pytest.approx((x > 0).mean() * 100)
    assert s["count"][7] == 0 and np.isnan(s["mean"][7])  # empty cell is flagged, not zero-filled


def test_constant_cell_has_zero_std():
    s = cell_stats(np.zeros(9, int), np.full(9, 200), 1, with_nonzero=False)
    assert s["std"][0] == 0.0 and s["mean"][0] == 200.0 and "nonzero_pct" not in s


def test_measurement_id_format():
    assert measurement_id("cell_2mm_x0250_y1250", "MAXRF", "MAB9PV") == "cell_2mm_x0250_y1250__MAXRF__MAB9PV"


def test_maxrf_prefix_mapping():
    p = "SK-C-5_MAXRF_GLUED_500um_35ms_{}_20250818.png"
    assert maxrf_prefix(p.format("PbL")) == "pb_l"
    assert maxrf_prefix(p.format("ySiK")) == "y_si_k"
    assert maxrf_prefix(p.format("KK")) == "k_k"
    assert maxrf_prefix(p.format("chisq")) == "chisq"
    assert maxrf_prefix("SK-C-5_MAXRF_GLUED_500um_35ms_CaK_levels0-100_20251121.png") == "ca_k"
    assert maxrf_prefix("SK-C-5_MAXRF_Scanplan_20191031.png") is None


def test_mm_to_cell_idx_edges():
    # ROI of 3 x 2 cells starting at gx0=10, gy0=20 (mm 20..26, 40..44)
    x = np.array([20.0, 25.999, 26.0, 19.999, 21.0])
    y = np.array([40.0, 43.999, 40.0, 40.0, 44.0])
    assert mm_to_cell_idx(x, y, 10, 20, 3, 2).tolist() == [0, 5, -1, -1, -1]


def test_native_pixel_cells_identity_model():
    # model: 1 px = 0.5 mm; crop at origin (8, 8) px -> mm 4..; pixel centre rule
    model = lambda p: np.asarray(p) * 0.5
    idx = native_pixel_cells(model, (8, 8), (8, 8), (2, 2, 2, 2)).reshape(8, 8)
    # mm 4..8 = cells gx 2..3; each cell is a 4 x 4 pixel block
    assert idx[0, 0] == 0 and idx[0, 3] == 0 and idx[0, 4] == 1 and idx[4, 0] == 2 and idx[7, 7] == 3


def test_appendix_key_counts_and_snake_case():
    keys = appendix_keys()
    assert {t: len(k) for t, k in keys.items()} == EXPECTED_STAT_KEYS
    assert sum(len(k) for k in keys.values()) == 231
    for ks in keys.values():
        assert len(set(ks)) == len(ks)
        assert all(k == k.lower() and "-" not in k and " " not in k for k in ks)