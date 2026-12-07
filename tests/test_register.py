"""M3 unit tests on synthetic data (no raw files needed)."""
import numpy as np
import pytest

from night_watch_kg.register import (
    HOMOGRAPHY_MIN_IMPROVEMENT,
    TPS,
    Poly2,
    blocked_cv_lambda,
    apply_transform,
    event_fields,
    fit_affine,
    fit_homography,
    gate_status,
    invert_transform,
    mm_to_maxrf_px,
    reference_record,
    residuals_mm,
    rmse,
    split_fit_heldout,
    to_3x3,
    trimmed_fit,
)

TRUE_AFFINE = np.array([[0.1603, 0.001, -12.7], [-0.0013, 0.1600, 23.3], [0, 0, 1.0]])


def _pts(n=200, seed=1):
    rng = np.random.default_rng(seed)
    return rng.uniform([0, 0], [28907, 24219], size=(n, 2))


def test_affine_recovery_noise_free():
    src = _pts()
    dst = apply_transform(TRUE_AFFINE, src)
    m = fit_affine(src, dst)
    assert np.allclose(m, TRUE_AFFINE, atol=1e-9)
    assert rmse(residuals_mm(m, src, dst)) < 1e-6


def test_affine_recovery_with_noise_and_heldout_rmse():
    rng = np.random.default_rng(7)
    src = _pts(400)
    dst = apply_transform(TRUE_AFFINE, src) + rng.normal(0, 0.8, (400, 2))
    fit_i, held_i = split_fit_heldout(len(src))
    m = fit_affine(src[fit_i], dst[fit_i])
    r = rmse(residuals_mm(m, src[held_i], dst[held_i]))
    # isotropic sigma 0.8 mm per axis -> expected 2D RMSE ~ 1.13 mm
    assert 0.9 < r < 1.4


def test_homography_recovery():
    h = np.array([[0.3, 0.002, 86.0], [-0.002, 0.3, 129.0], [1e-8, 2e-8, 1.0]])
    src = _pts(150, 3) / 2
    dst = apply_transform(h, src)
    est = fit_homography(src, dst)
    assert np.allclose(apply_transform(est, src), dst, atol=1e-6)


def test_trimmed_fit_ignores_outliers():
    rng = np.random.default_rng(11)
    src = _pts(300, 5)
    dst = apply_transform(TRUE_AFFINE, src) + rng.normal(0, 0.3, (300, 2))
    dst[:40] += rng.uniform(30, 80, (40, 2))  # 13% gross false matches
    m, keep = trimmed_fit(fit_affine, src, dst)
    assert not keep[:40].any() or keep[:40].sum() < 5
    assert rmse(residuals_mm(m, src[40:], dst[40:])) < 0.6


def test_matrix_inversion_roundtrip_and_shapes():
    inv = invert_transform(TRUE_AFFINE)
    assert inv.shape == (3, 3)
    pts = _pts(20)
    assert np.allclose(apply_transform(inv, apply_transform(TRUE_AFFINE, pts)), pts, atol=1e-6)
    assert to_3x3(TRUE_AFFINE[:2]).shape == (3, 3)
    with pytest.raises(ValueError):
        to_3x3(np.eye(4))


def test_rmse_and_px_conversion():
    assert rmse(np.array([3.0, 4.0])) == pytest.approx(np.sqrt(12.5))
    assert mm_to_maxrf_px(1.0) == pytest.approx(2.0)
    assert np.isnan(rmse(np.array([])))


def test_split_is_disjoint_complete_and_deterministic():
    f1, h1 = split_fit_heldout(100)
    f2, h2 = split_fit_heldout(100)
    assert set(f1).isdisjoint(h1) and len(f1) + len(h1) == 100
    assert (f1 == f2).all() and (h1 == h2).all()
    assert len(h1) == 35


@pytest.mark.parametrize(
    "layer,val,expected",
    [
        ("risswir", 0.99, "pass"), ("risswir", 1.0, "pass"), ("risswir", 1.01, "provisional"),
        ("risswir", 2.5, "provisional"), ("risswir", 2.51, "fail"),
        ("viscol", 1.5, "pass"), ("viscol", 1.51, "provisional"), ("viscol", 2.5, "provisional"),
        ("viscol", 2.6, "fail"), ("viscol", float("nan"), "fail"),
    ],
)
def test_gate_status(layer, val, expected):
    assert gate_status(layer, val) == expected


def test_homography_threshold_constant():
    assert HOMOGRAPHY_MIN_IMPROVEMENT == 0.20


def test_reference_record_and_event_fields():
    ref = reference_record()
    assert ref["registration_qc_status"] == "reference"
    assert ref["registration_transform_type"] == "reference"
    assert ref["registration_rmse_mm"] == 0.0
    assert (ref["width_px"], ref["height_px"], ref["mm_per_px"]) == (9126, 7643, 0.5)
    rec = {
        "registration_qc_status": "provisional", "registration_transform_type": "affine",
        "registration_rmse_mm": 1.2, "registration_tie_point_count": 20,
        "registration_matrix": list(range(9)), "extra": 1,
    }
    f = event_fields(rec)
    assert set(f) == {
        "registration_qc_status", "registration_transform_type", "registration_rmse_mm",
        "registration_tie_point_count", "registration_matrix",
    }

def _warp(p):
    """Smooth synthetic non-linear distortion (mm) on top of an affine map."""
    base = apply_transform(TRUE_AFFINE, p)
    x, y = p[:, 0] / 28907, p[:, 1] / 24219
    return base + np.stack([6.0 * np.sin(2.5 * x) * y, 5.0 * np.cos(2.0 * y) * x], 1)


def test_poly2_recovers_exact_quadratic():
    src = _pts(300, 21)
    x, y = (src[:, 0] / 10000), (src[:, 1] / 10000)
    dst = np.stack([3 + 2 * x - y + 0.5 * x * x - 0.2 * x * y + 0.1 * y * y, 1 + 0.3 * x + 4 * y - 0.4 * y * y], 1)
    assert np.allclose(Poly2(src, dst)(src), dst, atol=1e-6)


def test_tps_interpolates_when_unregularised_and_roundtrips_json():
    src = _pts(80, 2)
    dst = _warp(src)
    m = TPS(src, dst, 0.0)
    assert np.allclose(m(src), dst, atol=1e-5)
    m2 = TPS.from_json(m.to_json())
    probe = _pts(10, 9)
    assert np.allclose(m(probe), m2(probe))


def test_tps_beats_affine_on_heldout_and_has_no_folding():
    rng = np.random.default_rng(5)
    src = _pts(500, 4)
    dst = _warp(src) + rng.normal(0, 0.3, (500, 2))
    fit_i, held_i = split_fit_heldout(500)
    lam, _ = blocked_cv_lambda(src[fit_i], dst[fit_i], (1e-2, 1e-1, 1.0, 10.0))
    tps = TPS(src[fit_i], dst[fit_i], lam)
    aff = fit_affine(src[fit_i], dst[fit_i])
    r_t = rmse(np.linalg.norm(tps(src[held_i]) - dst[held_i], axis=1))
    r_a = rmse(residuals_mm(aff, src[held_i], dst[held_i]))
    assert r_t < 0.7 * r_a
    gx, gy = np.meshgrid(np.linspace(0, 28907, 21), np.linspace(0, 24219, 21))
    z = tps(np.stack([gx.ravel(), gy.ravel()], 1)).reshape(21, 21, 2)
    dx, dy = np.gradient(z, axis=1), np.gradient(z, axis=0)
    assert (dx[..., 0] * dy[..., 1] - dx[..., 1] * dy[..., 0]).min() > 0


def test_lambda_cv_returns_a_candidate_with_finite_scores():
    src = _pts(200, 8)
    dst = _warp(src)
    lam, scores = blocked_cv_lambda(src, dst, (1e-3, 1e-1, 10.0))
    assert lam in scores and all(np.isfinite(v) for v in scores.values())
