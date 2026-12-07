"""M3: co-registration of RIS-SWIR and Visible Colour onto the MA-XRF frame NW-CRS-v1.

Transform convention: every saved 3 x 3 matrix maps *continuous source pixel
coordinates* (pixel top-left corner = integer, full native resolution) to
NW-CRS-v1 millimetres (x right, y down, origin at the top-left canvas corner).

Honesty rule: RMSE is computed only on tie points that were NOT used to fit the
transform (random held-out split). Nothing here fabricates or rounds in favour
of a gate.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .config import (
    CRS_HEIGHT_MM,
    CRS_HEIGHT_PX,
    CRS_NAME,
    CRS_WIDTH_MM,
    CRS_WIDTH_PX,
    DATA_PROCESSED_DIR,
    DATA_RAW_DIR,
    MM_PER_PX,
)

TRANSFORMS_DIR = DATA_PROCESSED_DIR / "transforms"
QC_DIR = DATA_PROCESSED_DIR / "qc"
CACHE_DIR = DATA_PROCESSED_DIR / "cache"

REF_CHANNELS = ("PbL", "FeK", "continuum", "chisq", "CaK")
CACHE_MM_PER_PX = 1.0  # working resolution for feature matching (reference cache)
RIS_ORIG_SIZE = (28907, 24219)  # (width, height) native pixels
VIS_ORIG_SIZE = (14645, 12158)  # IIIF PJEZO full size
RIS_FILES = {
    "r1603": "SK-C-5_RIS-SWIR_160-um_2020-06-23_R1603nm-G1201nm-B1040nm.tif",
    "r2100": "SK-C-5_RIS-SWIR_160-um_2020-06-23_R2100nm-G1501nm-B1099nm.tif",
}
VIS_JPG = "PJEZO_full_4939x4100.jpg"

# Decision 4 gates: (pass_max_mm, provisional_max_mm)
GATES_MM = {"risswir": (1.0, 2.5), "viscol": (1.5, 2.5)}
MIN_TIE_POINTS = {"risswir": (12, 6), "viscol": (16, 8)}  # (fit, held-out)
GROSS_MISMATCH_MM = 5.0  # held-out points further than this are false matches, reported separately
HOMOGRAPHY_MIN_IMPROVEMENT = 0.20


# ---------------------------------------------------------------- pure maths
def to_3x3(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float64)
    if m.shape == (2, 3):
        m = np.vstack([m, [0.0, 0.0, 1.0]])
    if m.shape != (3, 3):
        raise ValueError(f"expected 2x3 or 3x3 matrix, got {m.shape}")
    return m


def apply_transform(m: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Apply a 3 x 3 (affine or projective) matrix to N x 2 points."""
    m = to_3x3(m)
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
    h = np.hstack([pts, np.ones((len(pts), 1))]) @ m.T
    return h[:, :2] / h[:, 2:3]


def invert_transform(m: np.ndarray) -> np.ndarray:
    inv = np.linalg.inv(to_3x3(m))
    return inv / inv[2, 2]


def residuals_mm(m: np.ndarray, src: np.ndarray, dst_mm: np.ndarray) -> np.ndarray:
    return np.linalg.norm(apply_transform(m, src) - np.asarray(dst_mm, dtype=np.float64), axis=1)


def rmse(res: np.ndarray) -> float:
    res = np.asarray(res, dtype=np.float64)
    return float(math.sqrt(np.mean(res**2))) if len(res) else float("nan")


def mm_to_maxrf_px(mm: float) -> float:
    return mm / MM_PER_PX


def fit_affine(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Least-squares 2D affine (6 dof) as a 3 x 3 matrix."""
    src = np.asarray(src, dtype=np.float64)
    dst = np.asarray(dst, dtype=np.float64)
    if len(src) < 3:
        raise ValueError("affine needs >= 3 points")
    mu, sc = src.mean(0), src.std() or 1.0
    a = np.hstack([(src - mu) / sc, np.ones((len(src), 1))])
    sol, *_ = np.linalg.lstsq(a, dst, rcond=None)  # 3 x 2
    n = np.array([[1 / sc, 0, -mu[0] / sc], [0, 1 / sc, -mu[1] / sc], [0, 0, 1]])
    m = np.vstack([sol.T, [0, 0, 1]]) @ n
    return m


def fit_homography(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    import cv2

    src = np.asarray(src, dtype=np.float64)
    dst = np.asarray(dst, dtype=np.float64)
    if len(src) < 4:
        raise ValueError("homography needs >= 4 points")
    mu, sc = src.mean(0), src.std() or 1.0
    n = np.array([[1 / sc, 0, -mu[0] / sc], [0, 1 / sc, -mu[1] / sc], [0, 0, 1]])
    h, _ = cv2.findHomography(((src - mu) / sc).astype(np.float64), dst, method=0)
    h = h @ n
    return h / h[2, 2]


def trimmed_fit(fitter, src, dst, floor_mm=1.0, k=2.5, max_iter=10):
    """Fit, then iteratively drop points with residual > max(floor, k * robust sigma)."""
    keep = np.ones(len(src), bool)
    m = fitter(src, dst)
    for _ in range(max_iter):
        r = residuals_mm(m, src, dst)
        sigma = 1.4826 * np.median(r[keep]) if keep.any() else 0.0
        thr = max(floor_mm, k * sigma)
        new = r <= thr
        if new.sum() < max(6, 0.3 * len(src)) or (new == keep).all():
            break
        keep = new
        m = fitter(src[keep], dst[keep])
    return m, keep


def split_fit_heldout(n: int, heldout_frac: float = 0.35, seed: int = 20260203):
    rng = np.random.default_rng(seed)
    idx = rng.permutation(n)
    n_h = int(round(n * heldout_frac))
    return np.sort(idx[n_h:]), np.sort(idx[:n_h])


def gate_status(layer: str, rmse_mm: float) -> str:
    p, prov = GATES_MM[layer]
    if not math.isfinite(rmse_mm) or rmse_mm > prov:
        return "fail"
    return "pass" if rmse_mm <= p else "provisional"


def reference_record() -> dict:
    return {
        "registration_qc_status": "reference",
        "registration_transform_type": "reference",
        "registration_rmse_mm": 0.0,
        "frame": CRS_NAME,
        "width_px": CRS_WIDTH_PX,
        "height_px": CRS_HEIGHT_PX,
        "mm_per_px": MM_PER_PX,
        "extent_mm": [CRS_WIDTH_MM, CRS_HEIGHT_MM],
    }


def event_fields(rec: dict) -> dict:
    """The five Event properties (docs/GRAPH_SCHEMA.md) from a transform record."""
    return {
        "registration_qc_status": rec["registration_qc_status"],
        "registration_transform_type": rec["registration_transform_type"],
        "registration_rmse_mm": rec["registration_rmse_mm"],
        "registration_tie_point_count": rec["registration_tie_point_count"],
        "registration_matrix": rec["registration_matrix"],
    }


# ------------------------------------------------------------------ caches
def _cv2():
    import cv2

    return cv2


def build_reference_cache() -> None:
    """MA-XRF channels (grayscale, native 0.5 mm) -> 1 mm/px npy cache."""
    import glob

    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    cv2 = _cv2()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for name in REF_CHANNELS:
        out = CACHE_DIR / f"maxrf_{name}_1mm.npy"
        if out.exists():
            continue
        f = glob.glob(str(DATA_RAW_DIR / "maxrf" / f"*_{name}_*.png"))[0]
        a = np.array(Image.open(f))
        g = a[..., 0] if a.ndim == 3 else a
        if g.shape != (CRS_HEIGHT_PX, CRS_WIDTH_PX):
            raise RuntimeError(f"{name}: unexpected MA-XRF shape {g.shape}")
        np.save(out, cv2.resize(g, (int(CRS_WIDTH_MM), 3822), interpolation=cv2.INTER_AREA))


def ref_scale_mm() -> tuple[float, float]:
    """mm per reference-cache pixel (x, y)."""
    return CRS_WIDTH_MM / int(CRS_WIDTH_MM), CRS_HEIGHT_MM / 3822


def build_ris_cache(key: str, factor: float = 6.33) -> None:
    cv2 = _cv2()
    import tifffile

    out = CACHE_DIR / f"ris_{key}_scale6p33.npy"
    if out.exists():
        return
    m = tifffile.memmap(DATA_RAW_DIR / "ris_swir" / RIS_FILES[key])
    h, w, _ = m.shape
    if (w, h) != RIS_ORIG_SIZE:
        raise RuntimeError(f"unexpected RIS size {(w, h)}")
    ow, oh = int(round(w / factor)), int(round(h / factor))
    res = np.zeros((oh, ow, 3), np.uint8)
    step = 1266
    for y in range(0, h, step):
        blk = np.ascontiguousarray(m[y : y + step])
        y0 = int(round(y / factor))
        y1 = min(oh, int(round((y + blk.shape[0]) / factor)))
        res[y0:y1] = cv2.resize(blk, (ow, y1 - y0), interpolation=cv2.INTER_AREA)
    np.save(out, res)


def load_ref(name: str) -> np.ndarray:
    return np.load(CACHE_DIR / f"maxrf_{name}_1mm.npy")


@dataclass
class Source:
    key: str
    layer: str  # risswir / viscol
    image: np.ndarray  # cache-resolution RGB uint8
    orig_size: tuple[int, int]  # (w, h) native pixels

    @property
    def cache_to_orig(self) -> tuple[float, float]:
        return (self.orig_size[0] / self.image.shape[1], self.orig_size[1] / self.image.shape[0])


def load_sources() -> list[Source]:
    cv2 = _cv2()
    out = []
    for k in RIS_FILES:
        build_ris_cache(k)
        out.append(Source(k, "risswir", np.load(CACHE_DIR / f"ris_{k}_scale6p33.npy"), RIS_ORIG_SIZE))
    vis = cv2.imread(str(DATA_RAW_DIR / "iiif" / VIS_JPG))[..., ::-1].copy()
    out.append(Source("vis", "viscol", vis, VIS_ORIG_SIZE))
    return out


# ------------------------------------------------------- feature matching
def _prep(a: np.ndarray) -> np.ndarray:
    cv2 = _cv2()
    if a.ndim == 3:
        a = cv2.cvtColor(np.ascontiguousarray(a), cv2.COLOR_RGB2GRAY)
    return cv2.createCLAHE(3.0, (8, 8)).apply(a)


def _sift():
    return _cv2().SIFT_create(nfeatures=40000, contrastThreshold=0.02)


def _match(img_a, img_b, ratio):
    cv2 = _cv2()
    s = _sift()
    ka, da = s.detectAndCompute(_prep(img_a), None)
    kb, db = s.detectAndCompute(_prep(img_b), None)
    if da is None or db is None or len(ka) < 2 or len(kb) < 2:
        return np.empty((0, 2), np.float32), np.empty((0, 2), np.float32)
    m = cv2.BFMatcher(cv2.NORM_L2).knnMatch(da, db, k=2)
    g = [p[0] for p in m if len(p) == 2 and p[0].distance < ratio * p[1].distance]
    return (
        np.float32([ka[x.queryIdx].pt for x in g]).reshape(-1, 2),
        np.float32([kb[x.trainIdx].pt for x in g]).reshape(-1, 2),
    )


def initial_affine(sources: list[Source], log=print) -> dict[str, np.ndarray]:
    """Coarse cache-pixel -> reference-cache-pixel affine per source layer (largest RANSAC set)."""
    cv2 = _cv2()
    best: dict[str, tuple[int, np.ndarray]] = {}
    for s in sources:
        for ch in REF_CHANNELS:
            p, q = _match(s.image, load_ref(ch), 0.8)
            if len(p) < 6:
                continue
            m, inl = cv2.estimateAffine2D(p, q, ransacReprojThreshold=6, maxIters=20000, confidence=0.999)
            n = int(inl.sum()) if inl is not None else 0
            log(f"  coarse {s.key}/{ch}: {len(p)} matches, {n} RANSAC inliers")
            if m is not None and n >= 15 and n > best.get(s.layer, (0, None))[0]:
                best[s.layer] = (n, m)
    return {k: v[1] for k, v in best.items()}


def collect_tiepoints(s: Source, m0: np.ndarray, log=print, max_resid_mm=15.0):
    """Tie points after pre-warping with the coarse affine m0.

    Returns src_orig_px (N,2), ref_mm (N,2), channel labels (N,).
    """
    cv2 = _cv2()
    fx, fy = ref_scale_mm()
    cx, cy = s.cache_to_orig
    h_ref, w_ref = load_ref(REF_CHANNELS[0]).shape
    warped = cv2.warpAffine(s.image, m0, (w_ref, h_ref), flags=cv2.INTER_AREA)
    inv = invert_transform(m0)
    sp, rp, lab = [], [], []
    for ch in REF_CHANNELS:
        p, q = _match(warped, load_ref(ch), 0.85)
        if not len(p):
            continue
        back = apply_transform(inv, p)  # cache-source pixel index coords
        sp.append((back + 0.5) * [cx, cy])
        rp.append((q + 0.5) * [fx, fy])
        lab += [ch] * len(p)
        log(f"  {s.key}/{ch}: {len(p)} candidate matches")
    src = np.vstack(sp)
    ref = np.vstack(rp)
    lab = np.array(lab)
    # consistency with the coarse model (mm)
    m0_full = _m0_to_orig_mm(m0, s)
    ok = residuals_mm(m0_full, src, ref) <= max_resid_mm
    src, ref, lab = src[ok], ref[ok], lab[ok]
    # de-duplicate: one tie point per 6 mm cell in reference space
    _, first = np.unique(np.floor(ref / 6.0).astype(int), axis=0, return_index=True)
    first = np.sort(first)
    return src[first], ref[first], lab[first]


def _m0_to_orig_mm(m0: np.ndarray, s: Source) -> np.ndarray:
    """Compose: orig px -> cache idx -> reference cache idx -> mm (continuous coords)."""
    fx, fy = ref_scale_mm()
    cx, cy = s.cache_to_orig
    a = np.array([[1 / cx, 0, -0.5], [0, 1 / cy, -0.5], [0, 0, 1]])  # orig u -> cache idx
    b = np.array([[fx, 0, 0.5 * fx], [0, fy, 0.5 * fy], [0, 0, 1]])  # ref idx -> mm
    return b @ to_3x3(m0) @ a


# ---------------------------------------------------------- full pipeline
def register_layer(layer: str, src: np.ndarray, ref: np.ndarray, labels, log=print) -> dict:
    n = len(src)
    fit_i, held_i = split_fit_heldout(n)
    need_fit, need_held = MIN_TIE_POINTS[layer]
    log(f"  {layer}: {n} tie points -> {len(fit_i)} fit candidates / {len(held_i)} held-out candidates")
    m_aff, keep = trimmed_fit(fit_affine, src[fit_i], ref[fit_i])
    fit_used = fit_i[keep]

    def heldout_stats(m):
        r = residuals_mm(m, src[held_i], ref[held_i])
        good = r <= GROSS_MISMATCH_MM
        return {
            "n_heldout_candidates": int(len(r)),
            "n_heldout_used": int(good.sum()),
            "n_heldout_gross_rejected": int((~good).sum()),
            "rmse_mm": rmse(r[good]),
            "median_mm": float(np.median(r[good])) if good.any() else float("nan"),
            "p95_mm": float(np.percentile(r[good], 95)) if good.any() else float("nan"),
            "rmse_all_heldout_mm": rmse(r),
        }

    h_aff = heldout_stats(m_aff)
    chosen, ttype, stats = m_aff, "affine", h_aff
    comparison = {"affine_heldout_rmse_mm": h_aff["rmse_mm"]}
    if layer == "viscol" and len(fit_used) >= 8:
        m_h, keep_h = trimmed_fit(fit_homography, src[fit_i], ref[fit_i])
        h_h = heldout_stats(m_h)
        comparison["homography_heldout_rmse_mm"] = h_h["rmse_mm"]
        comparison["homography_min_improvement"] = HOMOGRAPHY_MIN_IMPROVEMENT
        if h_h["rmse_mm"] < (1.0 - HOMOGRAPHY_MIN_IMPROVEMENT) * h_aff["rmse_mm"]:
            chosen, ttype, stats, fit_used = m_h, "homography", h_h, fit_i[keep_h]
        comparison["selected"] = ttype
    enough = len(fit_used) >= need_fit and stats["n_heldout_used"] >= need_held
    status = gate_status(layer, stats["rmse_mm"]) if enough else "fail"
    chosen = chosen / chosen[2, 2]
    return {
        "layer": layer,
        "registration_qc_status": status,
        "registration_transform_type": ttype,
        "registration_rmse_mm": stats["rmse_mm"],
        "registration_tie_point_count": int(len(fit_used) + stats["n_heldout_used"]),
        "registration_matrix": [float(v) for v in chosen.reshape(-1)],
        "rmse_maxrf_px": mm_to_maxrf_px(stats["rmse_mm"]),
        "gate_mm": {"pass_max": GATES_MM[layer][0], "provisional_max": GATES_MM[layer][1]},
        "min_required_fit_heldout": list(MIN_TIE_POINTS[layer]),
        "enough_tie_points": bool(enough),
        "n_candidates_total": int(n),
        "n_fit_used": int(len(fit_used)),
        "fit_rmse_mm": rmse(residuals_mm(chosen, src[fit_used], ref[fit_used])),
        "heldout": stats,
        "model_comparison": comparison,
        "gross_mismatch_cut_mm": GROSS_MISMATCH_MM,
        "visual_review": "pending",
        "matrix_convention": "3x3 row-major; native source pixel (continuous, corner origin) -> NW-CRS-v1 mm",
        "frame": CRS_NAME,
        "_fit_idx": fit_used.tolist(),
        "_held_idx": held_i.tolist(),
    }


def tiepoints_to_json(src, ref, labels, rec) -> list[dict]:
    fit = set(rec["_fit_idx"])
    held = set(rec["_held_idx"])
    m = np.array(rec["registration_matrix"]).reshape(3, 3)
    res = residuals_mm(m, src, ref)
    out = []
    for i in range(len(src)):
        role = "fit" if i in fit else ("heldout" if i in held else "rejected_fit")
        out.append(
            {
                "src_px": [round(float(src[i, 0]), 2), round(float(src[i, 1]), 2)],
                "ref_mm": [round(float(ref[i, 0]), 2), round(float(ref[i, 1]), 2)],
                "channel": str(labels[i]),
                "role": role,
                "residual_mm": round(float(res[i]), 3),
            }
        )
    return out


def run(log=print) -> dict:
    """Full M3 run: caches -> coarse -> tie points -> fit -> JSON. QC images via qc_overlays()."""
    TRANSFORMS_DIR.mkdir(parents=True, exist_ok=True)
    build_reference_cache()
    sources = load_sources()
    log("coarse alignment")
    m0 = initial_affine(sources, log)
    results = {}
    by_layer: dict[str, list[Source]] = {}
    for s in sources:
        by_layer.setdefault(s.layer, []).append(s)
    for layer, group in by_layer.items():
        if layer not in m0:
            raise RuntimeError(f"no coarse alignment found for {layer}")
        log(f"tie points for {layer}")
        S, R, L, F = [], [], [], []
        for s in group:
            a, b, c = collect_tiepoints(s, m0[layer], log)
            S.append(a); R.append(b); L += [f"{s.key}:{x}" for x in c]; F += [s.key] * len(a)
        src, ref, lab, files = np.vstack(S), np.vstack(R), np.array(L), np.array(F)
        rec = register_layer(layer, src, ref, lab, log)
        # per-file consistency (RIS-SWIR has two TIFFs sharing one geometry)
        m = np.array(rec["registration_matrix"]).reshape(3, 3)
        held = np.array(rec["_held_idx"])
        rec["per_file_heldout_rmse_mm"] = {
            f: rmse(r[r <= GROSS_MISMATCH_MM])
            for f in sorted(set(files))
            for r in [residuals_mm(m, src[held][files[held] == f], ref[held][files[held] == f])]
        }
        tps = tiepoints_to_json(src, ref, lab, rec)
        rec["_coarse_cache_affine"] = np.asarray(m0[layer]).reshape(-1).tolist()
        results[layer] = (rec, tps)
        name = "risswir_to_nwcrsv1.json" if layer == "risswir" else "viscol_to_nwcrsv1.json"
        body = {k: v for k, v in rec.items() if not k.startswith("_fit") and not k.startswith("_held")}
        body["tie_points"] = tps
        (TRANSFORMS_DIR / name).write_text(json.dumps(body, indent=1))
        log(
            f"{layer}: {rec['registration_transform_type']} status={rec['registration_qc_status']} "
            f"held-out RMSE={rec['registration_rmse_mm']:.3f} mm ({rec['rmse_maxrf_px']:.3f} MA-XRF px), "
            f"fit={rec['n_fit_used']} held-out used={rec['heldout']['n_heldout_used']}/"
            f"{rec['heldout']['n_heldout_candidates']}"
        )
    (TRANSFORMS_DIR / "maxrf_reference.json").write_text(json.dumps(reference_record(), indent=1))
    return results


def load_transform(layer: str) -> dict:
    name = "risswir_to_nwcrsv1.json" if layer == "risswir" else "viscol_to_nwcrsv1.json"
    return json.loads((TRANSFORMS_DIR / name).read_text())


# ------------------------------------------------- Dog-area local refinement
DOG_LOCAL_ROI_MM = {  # padded Dog ROI, (x0, y0, x1, y1) in NW-CRS-v1 mm
    "risswir": (3180.0, 2870.0, 4230.0, 3670.0),
    "viscol": (3340.0, 2870.0, 4090.0, 3550.0),  # limited to the native Dog PNG footprint
}
VIS_DOG_CROP = ("PJEZO_region_dog_x10690_y8997_w2636_h2431.png", 10690, 8997)


def _roi_px(roi):
    return [int(round(v / MM_PER_PX)) for v in roi]


def _load_ref_roi(roi_px, channels=REF_CHANNELS):
    import glob

    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    x0, y0, x1, y1 = roi_px
    out = {}
    for ch in channels:
        f = glob.glob(str(DATA_RAW_DIR / "maxrf" / f"*_{ch}_*.png"))[0]
        out[ch] = np.array(Image.open(f))[y0:y1, x0:x1, 0].copy()
    return out


def _load_source_native(layer: str, key: str, roi_mm, m_global):
    """Return (crop array, crop origin in native px) covering the ROI of the given source."""
    inv = invert_transform(m_global)
    x0, y0, x1, y1 = roi_mm
    corners = apply_transform(inv, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]))
    pad = 40
    if layer == "risswir":
        import tifffile

        mm = tifffile.memmap(DATA_RAW_DIR / "ris_swir" / RIS_FILES[key])
        h, w, _ = mm.shape
        u0, v0 = max(0, int(corners[:, 0].min()) - pad), max(0, int(corners[:, 1].min()) - pad)
        u1, v1 = min(w, int(corners[:, 0].max()) + pad), min(h, int(corners[:, 1].max()) + pad)
        return np.ascontiguousarray(mm[v0:v1, u0:u1]), (u0, v0)
    cv2 = _cv2()
    name, ox, oy = VIS_DOG_CROP
    img = cv2.imread(str(DATA_RAW_DIR / "iiif" / name))[..., ::-1].copy()
    return img, (ox, oy)


def patch_tiepoints(warped, ref, tile=48, stride=24, search=8, min_ncc=0.55):
    """Dense NCC patch matching on gradient magnitude. Returns (warped_xy, ref_xy, ncc) in ROI pixel index coords."""
    cv2 = _cv2()

    def grad(a):
        if a.ndim == 3:
            a = cv2.cvtColor(np.ascontiguousarray(a), cv2.COLOR_RGB2GRAY)
        a = cv2.createCLAHE(3.0, (8, 8)).apply(a).astype(np.float32)
        a = cv2.GaussianBlur(a, (0, 0), 1.2)
        gx, gy = cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1)
        return cv2.magnitude(gx, gy)

    def sub(a, b, c):
        d = a - 2 * b + c
        return 0.0 if abs(d) < 1e-9 else 0.5 * (a - c) / d

    gw, gr = grad(warped), grad(ref)
    h, w = gr.shape
    wp, rp, sc = [], [], []
    half = (tile - 1) / 2.0
    for y in range(search, h - tile - search, stride):
        for x in range(search, w - tile - search, stride):
            t = gr[y : y + tile, x : x + tile]
            area = gw[y - search : y + tile + search, x - search : x + tile + search]
            if t.std() < 1e-3 or area.std() < 1e-3:
                continue
            res = cv2.matchTemplate(area, t, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(res)
            if mx < min_ncc or loc[0] in (0, 2 * search) or loc[1] in (0, 2 * search):
                continue
            dx, dy = loc
            fx = sub(res[dy, dx - 1], res[dy, dx], res[dy, dx + 1])
            fy = sub(res[dy - 1, dx], res[dy, dx], res[dy + 1, dx])
            wp.append([x - search + dx + fx + half, y - search + dy + fy + half])
            rp.append([x + half, y + half])
            sc.append(mx)
    return np.array(wp).reshape(-1, 2), np.array(rp).reshape(-1, 2), np.array(sc)


def local_refine(layer: str, keys: list[str], m_global: np.ndarray, log=print) -> dict:
    """Dog-area local affine refinement from native-resolution tie points (spec 2.2 step 3 / 2.3 step 3)."""
    cv2 = _cv2()
    roi = DOG_LOCAL_ROI_MM[layer]
    rpx = _roi_px(roi)
    refs = _load_ref_roi(rpx)
    w, h = rpx[2] - rpx[0], rpx[3] - rpx[1]
    S, R, L = [], [], []
    for key in keys:
        crop, (ou, ov) = _load_source_native(layer, key, roi, m_global)
        scale = float(np.sqrt(abs(np.linalg.det(m_global[:2, :2]))) / MM_PER_PX)
        blurred = cv2.GaussianBlur(crop, (0, 0), sigmaX=max(0.5, 0.5 / scale))
        to_roi = np.array([[1 / MM_PER_PX, 0, -rpx[0]], [0, 1 / MM_PER_PX, -rpx[1]], [0, 0, 1]]) @ m_global
        shift = np.array([[1, 0, ou], [0, 1, ov], [0, 0, 1]])
        c2 = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1]])
        c3 = np.array([[1, 0, -0.5], [0, 1, -0.5], [0, 0, 1]])
        full = c3 @ to_roi @ shift @ c2  # crop idx -> ROI idx
        warped = cv2.warpAffine(blurred, full[:2], (w, h), flags=cv2.INTER_LINEAR)
        inv = invert_transform(full)
        for ch, ref in refs.items():
            p, q = _match(warped, ref, 0.85)
            if len(p):
                S.append(apply_transform(inv, p) + 0.5 + [ou, ov])
                R.append((q + 0.5 + [rpx[0], rpx[1]]) * MM_PER_PX)
                L += [f"{key}:{ch}"] * len(p)
            pw, pr, nc = patch_tiepoints(warped, ref)
            if len(pw):
                S.append(apply_transform(inv, pw) + 0.5 + [ou, ov])
                R.append((pr + 0.5 + [rpx[0], rpx[1]]) * MM_PER_PX)
                L += [f"{key}:{ch}:ncc"] * len(pw)
            log(f"  local {layer}/{key}/{ch}: {len(p)} SIFT + {len(pw)} NCC-patch candidates")
    src, ref, lab = np.vstack(S), np.vstack(R), np.array(L)
    ok = residuals_mm(m_global, src, ref) <= 6.0
    src, ref, lab = src[ok], ref[ok], lab[ok]
    _, first = np.unique(np.floor(ref / 3.0).astype(int), axis=0, return_index=True)
    first = np.sort(first)
    src, ref, lab = src[first], ref[first], lab[first]
    rec = register_layer(layer, src, ref, lab, log)
    rec["scope"] = "dog_local"
    rec["roi_mm"] = list(roi)
    rec["note"] = "tie points and held-out check points lie inside the padded Dog ROI only"
    rec["tie_points"] = tiepoints_to_json(src, ref, lab, rec)
    held = np.array(rec["_held_idx"])
    r_glob = residuals_mm(m_global, src[held], ref[held])
    rec["global_matrix_rmse_on_same_heldout_mm"] = rmse(r_glob[r_glob <= GROSS_MISMATCH_MM])
    return {k: v for k, v in rec.items() if not k.startswith("_fit") and not k.startswith("_held")}


def run_local(log=print) -> dict:
    out = {}
    for layer, keys in (("risswir", list(RIS_FILES)), ("viscol", ["vis"])):
        d = load_transform(layer)
        d.pop("dog_local_refinement", None)
        m = np.array(d["registration_matrix"]).reshape(3, 3)
        if d["registration_transform_type"] != "affine":
            raise RuntimeError("local refinement assumes an affine global model")
        loc = local_refine(layer, keys, m, log)
        d["dog_local_refinement"] = loc
        name = "risswir_to_nwcrsv1.json" if layer == "risswir" else "viscol_to_nwcrsv1.json"
        (TRANSFORMS_DIR / name).write_text(json.dumps(d, indent=1))
        log(
            f"{layer} DOG-LOCAL: {loc['registration_transform_type']} status={loc['registration_qc_status']} "
            f"held-out RMSE={loc['registration_rmse_mm']:.3f} mm "
            f"(global matrix on same points: {loc['global_matrix_rmse_on_same_heldout_mm']:.3f} mm) "
            f"fit={loc['n_fit_used']} held-out={loc['heldout']['n_heldout_used']}/{loc['heldout']['n_heldout_candidates']}"
        )
        out[layer] = loc
    return out


# --------------------------------------------- smooth global non-linear models
def _norm_feats_poly2(p, mu, sc):
    x, y = ((np.atleast_2d(p) - mu) / sc).T
    return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=1)


class Poly2:
    """Global 2nd-order polynomial: 6 terms per axis on normalised coordinates."""

    kind = "poly2"

    def __init__(self, src, dst):
        src = np.asarray(src, float)
        self.mu, self.sc = src.mean(0), float(src.std()) or 1.0
        self.coef, *_ = np.linalg.lstsq(_norm_feats_poly2(src, self.mu, self.sc), np.asarray(dst, float), rcond=None)

    def __call__(self, p):
        return _norm_feats_poly2(p, self.mu, self.sc) @ self.coef


def _tps_kernel(a, b):
    d2 = ((a[:, None, :] - b[None, :, :]) ** 2).sum(-1)
    return np.where(d2 > 0, 0.5 * d2 * np.log(np.maximum(d2, 1e-300)), 0.0)  # r^2 log r


class TPS:
    """Regularised thin-plate spline (r^2 log r kernel + affine part), pure NumPy.

    lam is the smoothing weight added to the kernel diagonal (lam = 0 interpolates).
    """

    kind = "tps"

    def __init__(self, src, dst, lam, _params=None):
        if _params is not None:
            self.__dict__.update(_params)
            return
        src = np.asarray(src, float)
        self.lam = float(lam)
        self.mu, self.sc = src.mean(0), float(src.std()) or 1.0
        self.ctrl = (src - self.mu) / self.sc
        n = len(self.ctrl)
        q = np.hstack([np.ones((n, 1)), self.ctrl])
        a = np.zeros((n + 3, n + 3))
        a[:n, :n] = _tps_kernel(self.ctrl, self.ctrl) + self.lam * np.eye(n)
        a[:n, n:], a[n:, :n] = q, q.T
        rhs = np.zeros((n + 3, 2))
        rhs[:n] = np.asarray(dst, float)
        self.w = np.linalg.solve(a, rhs)

    def __call__(self, p):
        q = (np.atleast_2d(np.asarray(p, float)) - self.mu) / self.sc
        n = len(self.ctrl)
        out = np.empty((len(q), 2))
        for s in range(0, len(q), 20000):  # chunked: bounded memory on large grids
            qq = q[s : s + 20000]
            out[s : s + 20000] = _tps_kernel(qq, self.ctrl) @ self.w[:n] + np.hstack([np.ones((len(qq), 1)), qq]) @ self.w[n:]
        return out

    def to_json(self) -> dict:
        return {
            "kind": "tps", "lambda": self.lam, "norm_mean_px": self.mu.tolist(), "norm_scale_px": self.sc,
            "control_points_norm": self.ctrl.tolist(), "weights": self.w.tolist(),
            "formula": "mm = K(q, ctrl) @ w[:n] + [1, q] @ w[n:], q = (src_px - mean) / scale, K = 0.5 r^2 ln(r^2)",
        }

    @classmethod
    def from_json(cls, j: dict):
        return cls(None, None, None, _params={
            "lam": j["lambda"], "mu": np.array(j["norm_mean_px"]), "sc": j["norm_scale_px"],
            "ctrl": np.array(j["control_points_norm"]), "w": np.array(j["weights"]),
        })


def model_from_record(rec: dict):
    """Callable mapping N x 2 native source pixels -> NW-CRS-v1 mm for any stored record."""
    if rec["registration_transform_type"] == "tps":
        return TPS.from_json(rec["tps"])
    m = np.array(rec["registration_matrix"]).reshape(3, 3)
    return lambda p, m=m: apply_transform(m, p)


def blocked_cv_lambda(src, dst, lams, block_mm=400.0, k=5):
    """Pick the TPS smoothing lambda by spatially blocked k-fold CV on the FIT set only."""
    key = (np.floor(dst[:, 0] / block_mm).astype(int) * 7 + np.floor(dst[:, 1] / block_mm).astype(int) * 13) % k
    scores = {}
    for lam in lams:
        errs = []
        for f in range(k):
            te = key == f
            if te.sum() < 3 or (~te).sum() < 10:
                continue
            r = np.linalg.norm(TPS(src[~te], dst[~te], lam)(src[te]) - dst[te], axis=1)
            errs.append(r[r < GROSS_MISMATCH_MM])
        scores[lam] = rmse(np.concatenate(errs))
    return min(scores, key=scores.get), scores


TPS_LAMBDAS = (1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0)


def _grid_sanity(model, affine, size, n=41):
    """Jacobian determinant ratio vs the affine baseline and edge/corner displacement."""
    w, h = size
    gx, gy = np.meshgrid(np.linspace(0, w, n), np.linspace(0, h, n))
    pts = np.stack([gx.ravel(), gy.ravel()], 1)
    z = model(pts).reshape(n, n, 2)
    dxu, dyu = np.gradient(z, axis=1) / (w / (n - 1)), np.gradient(z, axis=0) / (h / (n - 1))
    det = (dxu[..., 0] * dyu[..., 1] - dxu[..., 1] * dyu[..., 0]) / np.linalg.det(affine[:2, :2])
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], float)
    shift = np.linalg.norm(model(corners) - apply_transform(affine, corners), axis=1)
    grid_shift = np.linalg.norm(model(pts) - apply_transform(affine, pts), axis=1)
    return {
        "jacobian_det_ratio_min": float(det.min()), "jacobian_det_ratio_max": float(det.max()),
        "folding": bool(det.min() <= 0), "corner_shift_vs_affine_mm": [float(v) for v in shift],
        "max_grid_shift_vs_affine_mm": float(grid_shift.max()),
    }


def _split_pts(tps_list, role):
    sel = [t for t in tps_list if t["role"] == role]
    return np.array([t["src_px"] for t in sel]).reshape(-1, 2), np.array([t["ref_mm"] for t in sel]).reshape(-1, 2)


def run_nonlinear(log=print) -> dict:
    """Compare whole-painting global affine / poly2 / TPS on the SAME held-out points; promote TPS if it clearly helps.

    Fit set = global fit tie points (+ the dense native-resolution Dog-area FIT tie points for the "with Dog-area
    points" variants). Held-out = the M3 held-out sets (whole painting; Dog-area), never used for fitting or for lambda.
    """
    out = {}
    for layer in ("risswir", "viscol"):
        d = load_transform(layer)
        base = d.get("affine_baseline") or {k: d[k] for k in (
            "registration_qc_status", "registration_transform_type", "registration_rmse_mm",
            "registration_tie_point_count", "registration_matrix", "rmse_maxrf_px", "n_fit_used", "heldout",
            "fit_rmse_mm", "model_comparison")}
        affine_m = np.array(base["registration_matrix"]).reshape(3, 3)
        aff = lambda p, m=affine_m: apply_transform(m, p)  # noqa: E731
        loc = d["dog_local_refinement"]
        gfs, gfd = _split_pts(d["tie_points"], "fit")
        hs, hd = _split_pts(d["tie_points"], "heldout")
        lfs, lfd = _split_pts(loc["tie_points"], "fit")
        ls, ld = _split_pts(loc["tie_points"], "heldout")
        hk = residuals_mm(affine_m, hs, hd) <= GROSS_MISMATCH_MM  # same held-out sets as the M3 affine report
        lk = residuals_mm(affine_m, ls, ld) <= GROSS_MISMATCH_MM
        lkeep = residuals_mm(affine_m, lfs, lfd) <= GROSS_MISMATCH_MM
        fs_b, fd_b = np.vstack([gfs, lfs[lkeep]]), np.vstack([gfd, lfd[lkeep]])

        def score(model):
            r_w = residuals_mm_model(model, hs[hk], hd[hk])
            r_d = residuals_mm_model(model, ls[lk], ld[lk])
            return {"whole_rmse_mm": rmse(r_w), "whole_rmse_px": mm_to_maxrf_px(rmse(r_w)), "n_whole": int(hk.sum()),
                    "dog_rmse_mm": rmse(r_d), "dog_rmse_px": mm_to_maxrf_px(rmse(r_d)), "n_dog": int(lk.sum())}

        lam_g, cv_g = blocked_cv_lambda(gfs, gfd, TPS_LAMBDAS)
        lam_b, cv_b = blocked_cv_lambda(fs_b, fd_b, TPS_LAMBDAS)
        models = {
            "affine (global fit points)": aff,
            "poly2 (global fit points)": Poly2(gfs, gfd),
            "tps (global fit points)": TPS(gfs, gfd, lam_g),
            "poly2 (+Dog-area fit points)": Poly2(fs_b, fd_b),
            "tps (+Dog-area fit points)": TPS(fs_b, fd_b, lam_b),
        }
        table = {k: score(m) for k, m in models.items()}
        size = RIS_ORIG_SIZE if layer == "risswir" else VIS_ORIG_SIZE
        chosen = models["tps (+Dog-area fit points)"]
        sanity = {k: _grid_sanity(m, affine_m, size) for k, m in models.items() if k != "affine (global fit points)"}
        cov, _, _ = np.histogram2d(np.vstack([gfd, hd])[:, 0], np.vstack([gfd, hd])[:, 1], bins=[3, 3],
                                   range=[[0, CRS_WIDTH_MM], [0, CRS_HEIGHT_MM]])
        sc = table["tps (+Dog-area fit points)"]
        status = gate_status(layer, sc["whole_rmse_mm"])
        dog_status = gate_status(layer, sc["dog_rmse_mm"])
        d["affine_baseline"] = base
        d["model_comparison_global"] = {
            "table": table, "lambda_global_fit_only": lam_g, "cv_global_fit_only": {str(k): v for k, v in cv_g.items()},
            "lambda_with_dog_points": lam_b, "cv_with_dog_points": {str(k): v for k, v in cv_b.items()},
            "sanity": sanity, "tie_point_coverage_3x3_rows_y_cols_x": cov.T.astype(int).tolist(),
            "heldout_cut_mm": GROSS_MISMATCH_MM, "lambda_selection": "spatially blocked 5-fold CV on the fit set only",
        }
        d["tps"] = chosen.to_json()
        d["registration_transform_type"] = "tps"
        d["registration_rmse_mm"] = sc["whole_rmse_mm"]
        d["rmse_maxrf_px"] = sc["whole_rmse_px"]
        d["registration_qc_status"] = status
        d["registration_tie_point_count"] = int(len(fs_b) + sc["n_whole"])
        d["registration_matrix"] = base["registration_matrix"]  # linear (affine) baseline; TPS parameters in "tps"
        d["registration_matrix_note"] = (
            "For registration_transform_type = tps this 3x3 is the global affine baseline (linear part only); "
            "the full mapping is the thin-plate spline stored under 'tps' (apply with model_from_record)."
        )
        d["n_fit_used"] = int(len(fs_b))
        d["n_fit_global"] = int(len(gfs))
        d["n_fit_dog_area"] = int(lkeep.sum())
        d["dog_area_heldout_rmse_mm"] = sc["dog_rmse_mm"]
        d["dog_area_heldout_n"] = sc["n_dog"]
        d["dog_area_qc_status"] = dog_status
        d["fit_rmse_mm"] = rmse(residuals_mm_model(chosen, fs_b, fd_b))
        d["visual_review"] = "pending"
        name = "risswir_to_nwcrsv1.json" if layer == "risswir" else "viscol_to_nwcrsv1.json"
        (TRANSFORMS_DIR / name).write_text(json.dumps(d, indent=1))
        out[layer] = (table, sanity)
        log(f"{layer}: tps lambda={lam_b} whole {sc['whole_rmse_mm']:.3f} mm ({status}), Dog {sc['dog_rmse_mm']:.3f} mm ({dog_status})")
    return out


def residuals_mm_model(model, src, dst):
    return np.linalg.norm(np.asarray(model(src)) - np.asarray(dst, float), axis=1)


# ------------------------------------------------------------ QC overlays
QC_ROI_MM = (3330.0, 2820.0, 4160.0, 3600.0)  # provisional Dog test area (83 x 78 cm)


def warp_to_roi(layer: str, key: str, matrix: np.ndarray, roi_mm=QC_ROI_MM):
    """Warp a native-resolution source into an ROI of NW-CRS-v1 at 0.5 mm/px. Returns uint8 RGB."""
    cv2 = _cv2()
    rpx = _roi_px(roi_mm)
    w, h = rpx[2] - rpx[0], rpx[3] - rpx[1]
    crop, (ou, ov) = _load_source_native(layer, key, roi_mm, matrix)
    scale = float(np.sqrt(abs(np.linalg.det(matrix[:2, :2]))) / MM_PER_PX)
    blurred = cv2.GaussianBlur(crop, (0, 0), sigmaX=max(0.5, 0.5 / scale))
    to_roi = np.array([[1 / MM_PER_PX, 0, -rpx[0]], [0, 1 / MM_PER_PX, -rpx[1]], [0, 0, 1]]) @ matrix
    shift = np.array([[1, 0, ou], [0, 1, ov], [0, 0, 1]])
    c2 = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1]])
    c3 = np.array([[1, 0, -0.5], [0, 1, -0.5], [0, 0, 1]])
    full = c3 @ to_roi @ shift @ c2
    return cv2.warpAffine(blurred, full[:2], (w, h), flags=cv2.INTER_LINEAR)


def warp_to_roi_model(layer: str, key: str, model, affine: np.ndarray, roi_mm=QC_ROI_MM):
    """Warp a native source into an ROI at 0.5 mm/px through a non-linear model (inverse by fixed-point iteration)."""
    cv2 = _cv2()
    rpx = _roi_px(roi_mm)
    w, h = rpx[2] - rpx[0], rpx[3] - rpx[1]
    step = 10
    gx, gy = np.meshgrid(np.arange(0, w + step, step), np.arange(0, h + step, step))
    mm = (np.stack([gx.ravel(), gy.ravel()], 1) + 0.5 + [rpx[0], rpx[1]]) * MM_PER_PX
    a_inv = invert_transform(affine)
    u = apply_transform(a_inv, mm)
    for _ in range(8):  # u <- u + A^-1 (mm - T(u))
        u = u + (a_inv[:2, :2] @ (mm - np.asarray(model(u))).T).T
    crop, (ou, ov) = _load_source_native(layer, key, roi_mm, affine)
    scale = float(np.sqrt(abs(np.linalg.det(affine[:2, :2]))) / MM_PER_PX)
    blurred = cv2.GaussianBlur(crop, (0, 0), sigmaX=max(0.5, 0.5 / scale))
    mx = (u[:, 0] - 0.5 - ou).reshape(gy.shape).astype(np.float32)
    my = (u[:, 1] - 0.5 - ov).reshape(gy.shape).astype(np.float32)
    mx = cv2.resize(mx, (w + step, h + step), interpolation=cv2.INTER_LINEAR)[:h, :w]
    my = cv2.resize(my, (w + step, h + step), interpolation=cv2.INTER_LINEAR)[:h, :w]
    return cv2.remap(blurred, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)


def _stretch(a):
    a = a.astype(np.float32)
    lo, hi = np.percentile(a[a > 0], [1, 99.5]) if (a > 0).any() else (0, 1)
    return np.clip((a - lo) / max(hi - lo, 1e-6) * 255, 0, 255).astype(np.uint8)


def _metrics_text(layer: str, d: dict, loc: dict) -> str:
    tb = d["model_comparison_global"]["table"]
    af, sp = tb["affine (global fit points)"], tb["tps (+Dog-area fit points)"]
    return (
        f"held-out RMSE (mm | MA-XRF px)\n"
        f"GLOBAL TPS, whole painting: {sp['whole_rmse_mm']:.3f} | {sp['whole_rmse_px']:.2f}\n"
        f"  gate {GATES_MM[layer][0]} mm pass -> {d['registration_qc_status'].upper()}\n"
        f"GLOBAL TPS, Dog area:       {sp['dog_rmse_mm']:.3f} | {sp['dog_rmse_px']:.2f}\n"
        f"  -> {d['dog_area_qc_status'].upper()}\n"
        f"(affine baseline: whole {af['whole_rmse_mm']:.3f}, Dog {af['dog_rmse_mm']:.3f} mm)\n\n"
        f"fit points {d['n_fit_used']} ({d['n_fit_dog_area']} in Dog area), lambda {d['tps']['lambda']}\n"
        f"held-out {sp['n_whole']} whole / {sp['n_dog']} Dog\n\n"
        "Visual review: PENDING (human gate)"
    )


def qc_overlays(log=print) -> list[Path]:
    """Write one review PNG per layer into data/processed/qc/."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cv2 = _cv2()
    QC_DIR.mkdir(parents=True, exist_ok=True)
    rpx = _roi_px(QC_ROI_MM)
    refs = _load_ref_roi(rpx, ("PbL", "CaK"))
    full_pb = load_ref("PbL")
    paths = []
    for layer, key, title, ref_name in (
        ("risswir", "r1603", "RIS-SWIR (Y0FDLX, R1603/G1201/B1040 nm) -> MA-XRF NW-CRS-v1", "PbL"),
        ("viscol", "vis", "Visible Colour (IIIF PJEZO) -> MA-XRF NW-CRS-v1", "PbL"),
    ):
        d = load_transform(layer)
        mg = np.array(d["registration_matrix"]).reshape(3, 3)
        loc = d["dog_local_refinement"]
        # local matrix is stored as 3x3 in the same convention
        model = model_from_record(d)
        src_roi = cv2.cvtColor(warp_to_roi_model(layer, key, model, mg), cv2.COLOR_RGB2GRAY)
        ref = _stretch(refs[ref_name])
        ref_ca = _stretch(refs["CaK"])
        src_s = _stretch(src_roi)
        # checkerboard
        cb = np.zeros_like(ref)
        blk = 100
        yy, xx = np.indices(ref.shape)
        mask = ((yy // blk) + (xx // blk)) % 2 == 0
        cb[mask] = src_s[mask]
        cb[~mask] = ref[~mask]
        # false colour: source magenta, reference green
        fc = np.dstack([src_s, ref, src_s])
        # edge overlay of source over Ca K
        edges = cv2.Canny(cv2.GaussianBlur(src_s, (0, 0), 2.0), 40, 110)
        edges = cv2.dilate(edges, np.ones((2, 2), np.uint8))
        eo = np.dstack([ref_ca] * 3)
        eo[edges > 0] = [255, 40, 40]
        # whole-painting thumbnail with global warp
        fig = plt.figure(figsize=(20, 13.5), dpi=100)
        gs = fig.add_gridspec(2, 3, height_ratios=[1.0, 1.15], hspace=0.12, wspace=0.04)
        ax = fig.add_subplot(gs[0, 0:2])
        ax.imshow(full_pb, cmap="gray", extent=(0, 4563, 3821.5, 0))
        tp = d["tie_points"]
        for t_ in tp:
            t_["residual_mm"] = float(np.linalg.norm(model(np.array([t_["src_px"]]))[0] - t_["ref_mm"]))
        held = [t for t in tp if t["role"] == "heldout" and t["residual_mm"] <= GROSS_MISMATCH_MM]
        fit = [t for t in tp if t["role"] == "fit"]
        for pts, c, lab in ((fit, "deepskyblue", f"fit ({len(fit)})"), (held, "yellow", f"held-out ({len(held)})")):
            if pts:
                a = np.array([t["ref_mm"] for t in pts])
                ax.scatter(a[:, 0], a[:, 1], s=7, c=c, label=lab)
        x0, y0, x1, y1 = QC_ROI_MM
        ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="red", lw=2))
        ax.set_title(f"{title}\nGLOBAL {d['registration_transform_type'].upper()} (one transform for the whole painting) | red box = Dog area below", fontsize=12)
        ax.legend(loc="lower left", fontsize=9)
        axt = fig.add_subplot(gs[0, 2])
        axt.axis("off")
        axt.text(0, 1, _metrics_text(layer, d, loc), va="top", family="monospace", fontsize=12)
        ax.set_xlabel("x (mm, NW-CRS-v1)"); ax.set_ylabel("y (mm)")
        ext = (x0, x1, y1, y0)
        for j, (img, name) in enumerate(
            ((cb, f"checkerboard 50 mm: {layer} vs Pb L"), (fc, f"false colour: source=magenta, Pb L=green"),
             (eo, "source edges (red) over Ca K"))
        ):
            a2 = fig.add_subplot(gs[1, j])
            a2.imshow(img, cmap="gray" if img.ndim == 2 else None, extent=ext)
            a2.set_title(name, fontsize=11)
            a2.set_xlabel("x (mm)")
            if j == 0:
                a2.set_ylabel("y (mm)")
        fig.suptitle("Dog-area panels use the same single global transform | visual review: PENDING", fontsize=12, y=0.93)
        out = QC_DIR / f"qc_{layer}_to_nwcrsv1.png"
        fig.savefig(out, bbox_inches="tight")
        plt.close(fig)
        paths.append(out)
        log(f"wrote {out}")
    return paths

def write_report() -> Path:
    """Short RMSE report (markdown) next to the QC images."""
    QC_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["# M3 co-registration RMSE report", "", "Held-out check points only (never used for fitting or lambda). 1 MA-XRF px = 0.50 mm.", ""]
    lines += ["| Layer | Model | Whole RMSE mm (px) | Dog-area RMSE mm (px) |", "|---|---|---|---|"]
    for layer in ("risswir", "viscol"):
        d = load_transform(layer)
        for name, r in d["model_comparison_global"]["table"].items():
            lines.append(f"| {layer} | {name} | {r['whole_rmse_mm']:.3f} ({r['whole_rmse_px']:.2f}) | {r['dog_rmse_mm']:.3f} ({r['dog_rmse_px']:.2f}) |")
        lines.append(f"| {layer} | **stored: {d['registration_transform_type']}** | {d['registration_rmse_mm']:.3f} -> {d['registration_qc_status']} | {d['dog_area_heldout_rmse_mm']:.3f} -> {d['dog_area_qc_status']} |")
    lines += ["", "Visual review of the QC overlays: PENDING (human gate)."]
    out = QC_DIR / "rmse_report.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    import sys

    if "--qc-only" in sys.argv:
        qc_overlays()
        write_report()
    elif "--nonlinear-only" in sys.argv:
        run_nonlinear()
    elif "--local-only" in sys.argv:
        run_local()
    else:
        run()
        run_local()
        qc_overlays()