"""M4: per-cell summary statistics (231 snake_case keys) staged as Parquet.

Each `2 x 2 mm` cell of the locked Dog ROI gets three `Measurement` rows (one
per technique). A source pixel belongs to the cell that contains its centre in
NW-CRS-v1 millimetres:

* MA-XRF: 0.50 mm/px, so every cell is exactly a 4 x 4 pixel block.
* RIS-SWIR / Visible Colour: native pixel centres are mapped to millimetres
  with the approved thin-plate spline (never resampled, never warped as a whole
  image) and binned into cells, so statistics come from real native pixels.

Statistic keys are read from stat_keys_appendix_a.md (Appendix A of the graph schema,
shipped next to this module) so the Parquet columns match the schema character for character. std is the population
standard deviation (ddof = 0); min / max are integers.
"""
from __future__ import annotations

import glob
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DATA_PROCESSED_DIR, DATA_RAW_DIR, GRID_PARQUET, MM_PER_PX
from .register import RIS_FILES, VIS_DOG_CROP, apply_transform, invert_transform, load_transform, model_from_record

STATS_DIR = DATA_PROCESSED_DIR / "stats"
STATS_SUMMARY_JSON = STATS_DIR / "stats_summary.json"
GRAPH_SCHEMA_MD = Path(__file__).with_name("stat_keys_appendix_a.md")  # Appendix A of the graph schema

TECHNIQUES = {  # technique_code -> (dataset_id, output file name)
    "MAXRF": ("MAB9PV", "measurements_maxrf.parquet"),
    "RISSWIR": ("Y0FDLX", "measurements_risswir.parquet"),
    "VISCOL": ("PJEZO", "measurements_viscol.parquet"),
}
EXPECTED_STAT_KEYS = {"MAXRF": 186, "RISSWIR": 30, "VISCOL": 15}
BASE_COLUMNS = ("grid_id", "technique_code", "dataset_id", "measurement_id")
STAT_SUFFIXES = ("mean", "median", "min", "max", "std", "nonzero_pct")
INT_SUFFIXES = ("min", "max")
RIS_BANDS = {"r1603": ("w1603", "w1201", "w1040"), "r2100": ("w2100", "w1501", "w1099")}
VIS_BANDS = ("r", "g", "b")
CELL_MM = 2.0
RIS_CROP_PAD_PX = 400
LATTICE_STEP_PX = 8


# ------------------------------------------------------------------ schema
def measurement_id(grid_id: str, technique_code: str, dataset_id: str) -> str:
    return f"{grid_id}__{technique_code}__{dataset_id}"


def appendix_keys(schema_md: Path = GRAPH_SCHEMA_MD) -> dict[str, list[str]]:
    """Statistic keys per technique, in Appendix A order (A.1 / A.2 / A.3)."""
    text = schema_md.read_text(encoding="utf-8")
    app = text[text.index("## Appendix A"):]
    parts = {
        "MAXRF": app[app.index("### A.1"):app.index("### A.2")],
        "RISSWIR": app[app.index("### A.2"):app.index("### A.3")],
        "VISCOL": app[app.index("### A.3"):],
    }
    return {t: re.findall(r"^\| `([a-z0-9_]+)` \|", body, flags=re.M) for t, body in parts.items()}


def maxrf_prefix(filename: str) -> str | None:
    """`SK-C-5_MAXRF_GLUED_500um_35ms_PbL_20250818.png` -> `pb_l`; None for non-map files."""
    m = re.match(r"SK-C-5_MAXRF_GLUED_500um_35ms_([A-Za-z]+)(?:_levels[0-9-]+)?_\d{8}\.png$", filename)
    if not m:
        return None
    tok = m.group(1)
    if tok in ("chisq", "continuum"):
        return tok
    if tok == "ySiK":
        return "y_si_k"
    e = re.fullmatch(r"([A-Z][a-z]?)([KLM])", tok)
    if not e:
        raise ValueError(f"unrecognised MA-XRF map token {tok!r}")
    return f"{e.group(1).lower()}_{e.group(2).lower()}"


# ------------------------------------------------------------- pure maths
def cell_stats(cell_idx: np.ndarray, values: np.ndarray, n_cells: int, with_nonzero: bool) -> dict[str, np.ndarray]:
    """Per-cell statistics of 0-255 `values` grouped by `cell_idx` (0 <= idx < n_cells).

    Returns arrays of length n_cells: count, mean, median, min, max, std (ddof=0)
    and, optionally, nonzero_pct. Cells with no pixels get count 0 and NaN/-1.
    """
    idx = np.asarray(cell_idx, dtype=np.int64).ravel()
    v = np.asarray(values).ravel().astype(np.int64)
    counts = np.bincount(idx, minlength=n_cells)
    safe = np.maximum(counts, 1)
    mean = np.bincount(idx, weights=v, minlength=n_cells) / safe
    dev = v - mean[idx]
    std = np.sqrt(np.bincount(idx, weights=dev * dev, minlength=n_cells) / safe)
    key = idx * 256 + v
    key.sort()
    sv = key & 255
    starts = np.cumsum(counts) - counts
    has = counts > 0
    lo = np.where(has, starts + (counts - 1) // 2, 0)
    hi = np.where(has, starts + counts // 2, 0)
    last = np.where(has, starts + counts - 1, 0)
    out = {
        "count": counts,
        "mean": np.where(has, mean, np.nan),
        "median": np.where(has, (sv[lo] + sv[hi]) / 2.0, np.nan),
        "min": np.where(has, sv[np.where(has, starts, 0)], -1),
        "max": np.where(has, sv[last], -1),
        "std": np.where(has, std, np.nan),
    }
    if with_nonzero:
        nz = np.bincount(idx[v > 0], minlength=n_cells)
        out["nonzero_pct"] = np.where(has, nz / safe * 100.0, np.nan)
    return out


def build_table(grid_ids: np.ndarray, technique: str, channels: dict[str, tuple[np.ndarray, np.ndarray]],
                n_cells: int, keys: list[str]) -> tuple[pd.DataFrame, np.ndarray]:
    """channels: prefix -> (cell_idx, values). Columns follow Appendix A order."""
    dataset_id = TECHNIQUES[technique][0]
    cols: dict[str, np.ndarray] = {}
    counts_ref = None
    for prefix, (cidx, vals) in channels.items():
        st = cell_stats(cidx, vals, n_cells, with_nonzero=(technique == "MAXRF"))
        if (st["count"] == 0).any():
            raise RuntimeError(f"{technique}/{prefix}: {(st['count'] == 0).sum()} cells have no pixels")
        counts_ref = st["count"] if counts_ref is None else counts_ref
        for suf in STAT_SUFFIXES:
            if suf in st:
                cols[f"{prefix}_{suf}"] = st[suf].astype(np.int32 if suf in INT_SUFFIXES else np.float64)
    missing = [k for k in keys if k not in cols]
    extra = [k for k in cols if k not in keys]
    if missing or extra:
        raise RuntimeError(f"{technique}: columns differ from Appendix A (missing {missing[:3]}, extra {extra[:3]})")
    df = pd.DataFrame({
        "grid_id": grid_ids,
        "technique_code": technique,
        "dataset_id": dataset_id,
        "measurement_id": [measurement_id(g, technique, dataset_id) for g in grid_ids],
    })
    df = pd.concat([df, pd.DataFrame({k: cols[k] for k in keys})], axis=1)
    return df, counts_ref


# ----------------------------------------------------------------- cells
def load_cells() -> tuple[pd.DataFrame, int, int, int, int]:
    g = pd.read_parquet(GRID_PARQUET).sort_values(["gy", "gx"]).reset_index(drop=True)
    gx0, gy0 = int(g.gx.min()), int(g.gy.min())
    n_gx, n_gy = int(g.gx.max()) - gx0 + 1, int(g.gy.max()) - gy0 + 1
    if len(g) != n_gx * n_gy:
        raise RuntimeError("grid cells are not a full rectangle")
    return g, gx0, gy0, n_gx, n_gy


def mm_to_cell_idx(x_mm: np.ndarray, y_mm: np.ndarray, gx0: int, gy0: int, n_gx: int, n_gy: int):
    """(cell index or -1) for NW-CRS-v1 millimetre positions."""
    gx = np.floor(x_mm / CELL_MM).astype(np.int64) - gx0
    gy = np.floor(y_mm / CELL_MM).astype(np.int64) - gy0
    ok = (gx >= 0) & (gx < n_gx) & (gy >= 0) & (gy < n_gy)
    return np.where(ok, gy * n_gx + gx, -1)


# --------------------------------------------------------------- MA-XRF
def extract_maxrf(gx0, gy0, n_gx, n_gy, log=print) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    ppc = int(round(CELL_MM / MM_PER_PX))  # 4 px per cell side
    r0, r1, c0, c1 = gy0 * ppc, (gy0 + n_gy) * ppc, gx0 * ppc, (gx0 + n_gx) * ppc
    rr, cc = np.meshgrid(np.arange(n_gy * ppc) // ppc, np.arange(n_gx * ppc) // ppc, indexing="ij")
    cell_idx = (rr * n_gx + cc).ravel()
    out = {}
    for f in sorted(glob.glob(str(DATA_RAW_DIR / "maxrf" / "*.png"))):
        prefix = maxrf_prefix(Path(f).name)
        if prefix is None:
            continue
        a = np.array(Image.open(f))[r0:r1, c0:c1, 0].copy()
        out[prefix] = (cell_idx, a.ravel())
        log(f"  maxrf {prefix}: crop {a.shape}")
    return out


# ------------------------------------------------- native-pixel -> cell
def _upsample(coarse: np.ndarray, ys: np.ndarray, xs: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Bilinear interpolation of a lattice (rows at ys, cols at xs) to every pixel."""
    h, w = shape
    cols = np.arange(w)
    tmp = np.empty((coarse.shape[0], w))
    for i in range(coarse.shape[0]):
        tmp[i] = np.interp(cols, xs, coarse[i])
    rows = np.arange(h)
    i1 = np.clip(np.searchsorted(ys, rows, side="right"), 1, len(ys) - 1)
    i0 = i1 - 1
    t = ((rows - ys[i0]) / (ys[i1] - ys[i0]))[:, None]
    return tmp[i0] * (1 - t) + tmp[i1] * t


def native_pixel_cells(model, origin: tuple[int, int], shape: tuple[int, int], grid) -> np.ndarray:
    """Cell index (or -1) of every native pixel centre in a crop; TPS evaluated on a lattice then interpolated."""
    h, w = shape
    ys = np.unique(np.append(np.arange(0, h, LATTICE_STEP_PX), h - 1))
    xs = np.unique(np.append(np.arange(0, w, LATTICE_STEP_PX), w - 1))
    gxx, gyy = np.meshgrid(xs, ys)
    pts = np.stack([gxx.ravel() + origin[0] + 0.5, gyy.ravel() + origin[1] + 0.5], axis=1)
    mm = np.asarray(model(pts)).reshape(len(ys), len(xs), 2)
    x_mm = _upsample(mm[..., 0], ys, xs, shape)
    y_mm = _upsample(mm[..., 1], ys, xs, shape)
    return mm_to_cell_idx(x_mm, y_mm, *grid).ravel()


def _roi_mm(grid):
    gx0, gy0, n_gx, n_gy = grid
    return gx0 * CELL_MM, gy0 * CELL_MM, (gx0 + n_gx) * CELL_MM, (gy0 + n_gy) * CELL_MM


def extract_risswir(grid, log=print):
    import tifffile

    rec = load_transform("risswir")
    model = model_from_record(rec)
    aff_inv = invert_transform(np.array(rec["registration_matrix"]).reshape(3, 3))
    x0, y0, x1, y1 = _roi_mm(grid)
    corners = apply_transform(aff_inv, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]))
    out = {}
    for key, bands in RIS_BANDS.items():
        mm = tifffile.memmap(DATA_RAW_DIR / "ris_swir" / RIS_FILES[key])
        h, w, _ = mm.shape
        u0, v0 = max(0, int(corners[:, 0].min()) - RIS_CROP_PAD_PX), max(0, int(corners[:, 1].min()) - RIS_CROP_PAD_PX)
        u1, v1 = min(w, int(corners[:, 0].max()) + RIS_CROP_PAD_PX), min(h, int(corners[:, 1].max()) + RIS_CROP_PAD_PX)
        crop = np.ascontiguousarray(mm[v0:v1, u0:u1])
        idx = native_pixel_cells(model, (u0, v0), crop.shape[:2], grid)
        keep = idx >= 0
        log(f"  risswir {key}: crop {crop.shape}, {int(keep.sum())} pixels inside ROI cells")
        for ch, prefix in enumerate(bands):
            out[prefix] = (idx[keep], crop[..., ch].ravel()[keep])
        del mm
    return out


def extract_viscol(grid, log=print):
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    rec = load_transform("viscol")
    model = model_from_record(rec)
    name, ox, oy = VIS_DOG_CROP
    crop = np.array(Image.open(DATA_RAW_DIR / "iiif" / name).convert("RGB"))
    idx = native_pixel_cells(model, (ox, oy), crop.shape[:2], grid)
    keep = idx >= 0
    log(f"  viscol: crop {crop.shape}, {int(keep.sum())} pixels inside ROI cells")
    return {p: (idx[keep], crop[..., c].ravel()[keep]) for c, p in enumerate(VIS_BANDS)}


# ------------------------------------------------------------------- run
def run(log=print) -> dict:
    t0 = time.time()
    g, gx0, gy0, n_gx, n_gy = load_cells()
    grid = (gx0, gy0, n_gx, n_gy)
    n_cells = len(g)
    grid_ids = g.grid_id.to_numpy()
    keys = appendix_keys()
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    extractors = {
        "MAXRF": lambda: extract_maxrf(gx0, gy0, n_gx, n_gy, log),
        "RISSWIR": lambda: extract_risswir(grid, log),
        "VISCOL": lambda: extract_viscol(grid, log),
    }
    summary = {"n_cells": n_cells, "tables": {}}
    for tech, fn in extractors.items():
        log(f"{tech}: extracting")
        channels = fn()
        df, ppc = build_table(grid_ids, tech, channels, n_cells, keys[tech])
        path = STATS_DIR / TECHNIQUES[tech][1]
        df.to_parquet(path, index=False)
        summary["tables"][tech] = {
            "file": path.relative_to(DATA_PROCESSED_DIR.parent.parent).as_posix(),
            "rows": len(df), "stat_columns": len(df.columns) - len(BASE_COLUMNS),
            "pixels_per_cell_min": int(ppc.min()), "pixels_per_cell_median": float(np.median(ppc)),
            "pixels_per_cell_max": int(ppc.max()),
        }
        log(f"{tech}: wrote {path.name} rows={len(df)} stat_columns={summary['tables'][tech]['stat_columns']} "
            f"pixels/cell min/med/max={ppc.min()}/{np.median(ppc)}/{ppc.max()} ({time.time() - t0:.0f}s)")
    STATS_SUMMARY_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    run()