"""Dog sub-regions v1: project the frozen visible-colour partition into NW-CRS-v1.

Source: docs/figures/dog_subregions_v1.json (cut lines and labels drawn on the official
Dog outline v3, Visible Colour only). No MA-XRF / RIS-SWIR / Ca / M6 signal is read,
and no per-region signal statistic is computed.

Run: python -m night_watch_kg.subregions

Writes (git-ignored, under data/processed/):
  regions/subregions_v1.json              Region node records for the loader
  regions/subregion_covers_v1.parquet     (region_id, grid_id) COVERS rows
  regions/dog_subregions_v1.geojson       geometries in NW-CRS-v1 mm
  regions/dog_subregion_cells_v1.parquet  wide per-cell membership flags
  qc/subregions_v1/                       overlay PNG, cells map, numbers.json
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely import segmentize
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box, mapping
from shapely.ops import polygonize, unary_union

from .config import (
    CELL_SIZE_MM,
    DATA_PROCESSED_DIR,
    DATA_RAW_DIR,
    DOG_CROP_ORIGIN_PX,
    DOG_N_CELLS,
    DOG_POLYGON_FILE,
    DOG_ROI_N_CELLS,
    GRID_PARQUET,
    REPO_ROOT,
    SUBREGION_COVERS_PARQUET,
    SUBREGION_SOURCE_FILE,
    SUBREGIONS_JSON,
    dog_roi_bounds_mm,
)
from .regions import classify_cells, project_crop_px_polygon, wkt_mm
from .register import apply_transform, invert_transform, load_transform, model_from_record

SNAP_TOL_PX = 0.02
SLIVER_CM2 = 1.0
TOL_CM2 = 0.001
UP_COS = 0.70710678
TOP_STEP_MM = 3.0
ON_BOUNDARY_MM = 0.05
QC_DIR = DATA_PROCESSED_DIR / "qc" / "subregions_v1"
GEOJSON_PATH = DATA_PROCESSED_DIR / "regions" / "dog_subregions_v1.geojson"
WIDE_CELLS_PATH = DATA_PROCESSED_DIR / "regions" / "dog_subregion_cells_v1.parquet"

# Tie-break order for the partition (largest-overlap assignment).
PART_DEFS = (
    ("head", "region_dog_head", "Head", "#ff6b6b"),
    ("collar", "region_dog_collar", "Collar", "#ffd43b"),
    ("front_right_leg", "region_dog_front_right_leg", "Front leg right", "#51cf66"),
    ("front_left_leg", "region_dog_front_left_leg", "Front leg left", "#339af0"),
    ("hind_right_leg", "region_dog_hind_right_leg", "Hind leg right", "#cc5de8"),
    ("hind_left_leg", "region_dog_hind_left_leg", "Hind leg left", "#20c997"),
    ("body", "region_dog_body", "Body", "#b8825a"),
)
PART_NAME = {p[0]: p[2] for p in PART_DEFS}
PART_ID = {p[0]: p[1] for p in PART_DEFS}
PART_COLOR = {p[0]: p[3] for p in PART_DEFS}
LEG_KEYS = ("front_right_leg", "front_left_leg", "hind_right_leg", "hind_left_leg")

# Main top test: upper vs lower half of Head and of Body.
HALF_DEFS = (
    ("head", "upper", "region_dog_head_upper", "Head (upper half)"),
    ("head", "lower", "region_dog_head_lower", "Head (lower half)"),
    ("body", "upper", "region_dog_body_upper", "Body (upper half)"),
    ("body", "lower", "region_dog_body_lower", "Body (lower half)"),
)

# Secondary 2.5 cm top-edge bands (not the main top test).
BAND_DEFS = (
    ("top_of_skull", "region_dog_top_of_skull", "Top of skull", "head"),
    ("top_of_back", "region_dog_top_of_back", "Top of back", "body"),
)
BAND_NAME = {b[0]: b[2] for b in BAND_DEFS}
BAND_ID = {b[0]: b[1] for b in BAND_DEFS}
BAND_OWNER = {b[0]: b[3] for b in BAND_DEFS}

LEG_SIDE_CONVENTION = "viewer"
LEG_SIDE_NOTE = (
    "Left/right in the part names follow the viewer's side, as drawn. "
    "They are not the dog's own anatomical left/right."
)
HALF_RULE_NOTE = (
    "Split at the vertical midpoint of this part's own polygon y-extent in NW-CRS-v1 mm "
    "(geometry only). A cell of the part is upper when its centre y is strictly less than "
    "y_split_mm, lower when centre y is greater than or equal to y_split_mm. Image y grows downward."
)

CORE_REGION_KEYS = (
    "region_id",
    "name",
    "description",
    "cell_count",
    "geometry_status",
    "x_min_mm",
    "y_min_mm",
    "x_max_mm",
    "y_max_mm",
    "polygon_wkt_mm",
)


def fail(errors: list[str]) -> None:
    print("\nIMPORT STOPPED - fix these in the editor and save again:")
    for err in errors:
        print("  -", err)
    raise SystemExit(1)


def _point_seg(p, a, b):
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2))
    q = [ax + t * dx, ay + t * dy]
    return math.hypot(p[0] - q[0], p[1] - q[1]), q


def snap_cut_ends(dog_px, cuts, ids, errors):
    """Insert every cut end as an exact vertex of the line it lies on (Dog outline or another cut)."""
    ring = [list(p) for p in dog_px] + [list(dog_px[0])]
    lines = [ring] + cuts
    for ci, cut in enumerate(cuts, start=1):
        for end in (0, len(cut) - 1):
            e = cut[end]
            best = None
            for li, ln in enumerate(lines):
                if li == ci:
                    continue
                for k in range(len(ln) - 1):
                    d, q = _point_seg(e, ln[k], ln[k + 1])
                    if d < SNAP_TOL_PX and (best is None or d < best[0]):
                        best = (d, li, k, q)
            if best is None:
                errors.append(
                    f"cut line {ids[ci - 1]}: an end is not on the Dog outline or another cut line "
                    f"(tolerance {SNAP_TOL_PX} px)"
                )
                continue
            _, li, k, q = best
            ln = lines[li]
            a, b = ln[k], ln[k + 1]
            if math.hypot(q[0] - a[0], q[1] - a[1]) < SNAP_TOL_PX:
                new = list(a)
            elif math.hypot(q[0] - b[0], q[1] - b[1]) < SNAP_TOL_PX:
                new = list(b)
            else:
                new = list(q)
                ln.insert(k + 1, new)
            cut[end] = list(new)
    return ring


def build_pieces(dog_px, cuts, ids, errors):
    ring = snap_cut_ends(dog_px, cuts, ids, errors)
    if errors:
        return []
    noded = unary_union([LineString(ring)] + [LineString(c) for c in cuts])
    dog_poly = Polygon(dog_px)
    faces = [f for f in polygonize(noded) if dog_poly.contains(f.representative_point())]
    faces.sort(key=lambda f: (f.representative_point().y, f.representative_point().x))
    cover = abs(sum(f.area for f in faces) - dog_poly.area) / dog_poly.area
    if cover > 1e-6:
        errors.append(
            f"pieces do not cover the Dog outline exactly (relative area difference {cover:.2e}); "
            "check the cut lines"
        )
    return faces


def polys_of(g):
    if g is None or g.is_empty:
        return []
    return [g] if isinstance(g, Polygon) else [p for p in g.geoms if isinstance(p, Polygon)]


def clean(g):
    ps = [p for p in polys_of(g) if not p.is_empty]
    return ps[0] if len(ps) == 1 else MultiPolygon(ps) if ps else Polygon()


def project_geom(geom, model):
    """Crop-px geometry -> NW-CRS-v1 mm (densify 20 px, same route as import_edit.project)."""
    ox, oy = DOG_CROP_ORIGIN_PX

    def pr(coords):
        return model(np.asarray(coords) + [ox, oy])

    def one(p):
        p = segmentize(p, 20.0)
        return Polygon(pr(p.exterior.coords), [pr(i.coords) for i in p.interiors])

    parts = [one(p) for p in polys_of(geom)]
    return parts[0] if len(parts) == 1 else MultiPolygon(parts)


def top_edge_segments(part, dog_line) -> list[LineString]:
    out = []
    dense = segmentize(part, TOP_STEP_MM)
    for poly in polys_of(dense):
        c = np.asarray(poly.exterior.coords)
        for a, b in zip(c[:-1], c[1:]):
            d = b - a
            length = float(np.hypot(*d))
            if length < 1e-9:
                continue
            mid = (a + b) / 2
            if dog_line.distance(Point(mid)) > ON_BOUNDARY_MM:
                continue
            n = np.array([d[1] / length, -d[0] / length])
            in_plus, in_minus = part.contains(Point(mid + 0.01 * n)), part.contains(Point(mid - 0.01 * n))
            if in_plus == in_minus:
                continue
            outward = -n if in_plus else n
            if outward[1] > -UP_COS:
                continue
            ray = LineString([(mid[0], mid[1] - 0.05), (mid[0], mid[1] - 5000.0)])
            if part.intersection(ray).length > 1e-6:
                continue
            out.append(LineString([a, b]))
    return out


def band_of(part, dog_line, width_mm):
    segs = top_edge_segments(part, dog_line)
    if not segs:
        return None, 0
    return part.intersection(unary_union(segs).buffer(width_mm, resolution=16)), len(segs)


def y_split_mm(geom) -> float:
    """Vertical midpoint of a part's own polygon y-extent (NW-CRS-v1 mm, geometry only)."""
    _, y_min, _, y_max = geom.bounds
    return (float(y_min) + float(y_max)) / 2.0


def half_geometries(part_geom, split: float) -> tuple:
    """Clip a part polygon into upper (y < split) and lower (y >= split) pieces."""
    minx, miny, maxx, maxy = part_geom.bounds
    pad = 1.0e6
    upper_clip = box(minx - pad, miny - pad, maxx + pad, split)
    lower_clip = box(minx - pad, split, maxx + pad, maxy + pad)
    return clean(part_geom.intersection(upper_clip)), clean(part_geom.intersection(lower_clip))


def assign_halves(part_keys: np.ndarray, cy: np.ndarray, splits: dict[str, float]) -> dict[str, np.ndarray]:
    """Boolean masks for each half. Upper: centre y < split; lower: centre y >= split."""
    masks = {}
    for owner, side, _, _ in HALF_DEFS:
        in_part = part_keys == owner
        if side == "upper":
            masks[f"{owner}_{side}"] = in_part & (cy < splits[owner])
        else:
            masks[f"{owner}_{side}"] = in_part & (cy >= splits[owner])
    return masks


def _bbox(geom) -> tuple[float, float, float, float]:
    x_min, y_min, x_max, y_max = geom.bounds
    return (float(x_min), float(y_min), float(x_max), float(y_max))


def _area_cm2(geom) -> float:
    return round(float(geom.area) / 100.0, 2)


def build_record(*, region_id, name, description, cell_count, geom, region_group,
                 parent_region_id=None, convention_note=None, leg_side_convention=None,
                 y_split_mm_value=None) -> dict:
    x_min, y_min, x_max, y_max = _bbox(geom)
    rec = {
        "region_id": region_id,
        "name": name,
        "description": description,
        "cell_count": int(cell_count),
        "geometry_status": "final",
        "x_min_mm": x_min,
        "y_min_mm": y_min,
        "x_max_mm": x_max,
        "y_max_mm": y_max,
        "polygon_wkt_mm": wkt_mm(geom),
        "region_group": region_group,
    }
    if parent_region_id is not None:
        rec["parent_region_id"] = parent_region_id
    if convention_note is not None:
        rec["convention_note"] = convention_note
    if leg_side_convention is not None:
        rec["leg_side_convention"] = leg_side_convention
    if y_split_mm_value is not None:
        rec["y_split_mm"] = float(y_split_mm_value)
    return rec


def load_source(path: Path = SUBREGION_SOURCE_FILE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build(source_path: Path = SUBREGION_SOURCE_FILE, log=print) -> dict:
    """Project the frozen JSON, assign cells, derive halves, and return the catalogs (no I/O)."""
    data = load_source(source_path)
    errors: list[str] = []
    notes: list[str] = []
    if data.get("format") != "dog_subregions_v1":
        fail([f"unexpected format {data.get('format')!r}"])
    if data.get("search_area_px"):
        fail(["frozen v1 must not contain a search area (search_area_px must be empty)"])
    meta = data.get("editor_meta", {})
    if tuple(meta.get("crop_origin_px", DOG_CROP_ORIGIN_PX)) != tuple(DOG_CROP_ORIGIN_PX):
        fail([f"unexpected crop origin {meta.get('crop_origin_px')}; expected {list(DOG_CROP_ORIGIN_PX)}"])

    official = json.loads(Path(DOG_POLYGON_FILE).read_text(encoding="utf-8"))["regions"]["Dog"]["points_px"]
    if official and official[0] == official[-1]:
        official = official[:-1]
    saved = data["dog_boundary_px"]
    if len(saved) != len(official) or max(
        abs(a - b) for p, q in zip(saved, official) for a, b in zip(p, q)
    ) > 0.01:
        fail(["the Dog outline in the file is not the official v3 outline (docs/figures/dog_regions_v3.json)"])
    dog_px = [list(map(float, p)) for p in official]
    band_cm = float(data.get("top_band_cm", 2.5))
    if not 1.0 <= band_cm <= 5.0:
        fail([f"band width {band_cm} cm is outside 1-5 cm"])

    cuts = [[list(map(float, p)) for p in c["points"]] for c in data["cut_lines"]]
    ids = [c["id"] for c in data["cut_lines"]]
    faces_px = build_pieces(dog_px, cuts, ids, errors)
    if errors:
        fail(errors)

    known = set(PART_NAME)
    face_part: list[str | None] = [None] * len(faces_px)
    for lab in data["labels"]:
        if lab["part"] not in known or lab["part"] == "body":
            errors.append(f"unknown or non-assignable part {lab['part']!r}")
            continue
        pt = Point(lab["point"])
        hit = [i for i, f in enumerate(faces_px) if f.covers(pt)]
        if not hit:
            errors.append(
                f"label {lab['part']} at {lab['point']} is not inside any piece "
                "(a cut line was probably moved/deleted after naming)"
            )
            continue
        i = hit[0]
        if face_part[i] not in (None, lab["part"]):
            errors.append(f"piece {i + 1} has two different names: {face_part[i]} and {lab['part']}")
        face_part[i] = lab["part"]

    rec = load_transform("viscol")
    model = model_from_record(rec)
    roi = dog_roi_bounds_mm()
    roi_poly = box(*roi)
    dog_mm = project_crop_px_polygon(dog_px, model, roi)
    dog_line = dog_mm.exterior
    faces_mm = [clean(project_geom(f, model).intersection(roi_poly)) for f in faces_px]
    for i, (f, p) in enumerate(zip(faces_mm, face_part)):
        area = f.area / 100
        if area < SLIVER_CM2 and p is None:
            c = f.representative_point()
            errors.append(
                f"piece {i + 1} is an unnamed sliver of {area:.2f} cm2 near "
                f"x={c.x / 10:.1f}, y={c.y / 10:.1f} cm: name it or delete the cut line that made it"
            )
    if errors:
        fail(errors)

    geoms: dict = {}
    for pid, _, _, _ in PART_DEFS:
        sel = [f for f, p in zip(faces_mm, face_part) if (p == pid if pid != "body" else p is None)]
        if sel:
            geoms[pid] = clean(unary_union(sel))
    if "body" not in geoms:
        errors.append("there is no Body: every piece was named (leave the body piece(s) without a name)")
    expected_parts = {p[0] for p in PART_DEFS}
    missing = expected_parts - set(geoms)
    if missing:
        errors.append(f"missing parts: {sorted(missing)}")
    present = list(geoms)
    for i in range(len(present)):
        for j in range(i + 1, len(present)):
            ov = geoms[present[i]].intersection(geoms[present[j]]).area / 100
            if ov > TOL_CM2:
                errors.append(f"parts {present[i]} and {present[j]} overlap by {ov:.4f} cm2")
    union_parts = unary_union(list(geoms.values()))
    diff = union_parts.symmetric_difference(dog_mm).area / 100
    if diff > 0.1:
        errors.append(f"the parts do not cover the Dog: symmetric difference {diff:.3f} cm2")
    elif diff > TOL_CM2:
        notes.append(
            f"parts vs standalone Dog projection differ by {diff:.4f} cm2 "
            "(densification of cut ends; negligible)"
        )
    if errors:
        fail(errors)

    bands: dict = {}
    n_top = {}
    for key, _, _, owner in BAND_DEFS:
        b, n = band_of(geoms[owner], dog_line, band_cm * 10)
        n_top[key] = n
        if b is None or b.is_empty:
            errors.append(f"{owner} has no top edge: {BAND_NAME[key]} not created")
        else:
            bands[key] = clean(b)
    if errors:
        fail(errors)

    splits = {owner: y_split_mm(geoms[owner]) for owner in ("head", "body")}
    half_geoms = {}
    for owner, side, rid, _ in HALF_DEFS:
        upper, lower = half_geometries(geoms[owner], splits[owner])
        half_geoms[f"{owner}_upper"] = upper
        half_geoms[f"{owner}_lower"] = lower
        if upper.is_empty or lower.is_empty:
            errors.append(f"{owner} half geometry is empty at y_split_mm={splits[owner]:.3f}")
    if errors:
        fail(errors)

    grid = pd.read_parquet(GRID_PARQUET)
    x0, y0, x1, y1 = roi
    grid = grid[
        (grid.x_min_mm >= x0) & (grid.x_max_mm <= x1) & (grid.y_min_mm >= y0) & (grid.y_max_mm <= y1)
    ].reset_index(drop=True)
    if len(grid) != DOG_ROI_N_CELLS:
        fail([f"grid has {len(grid)} rows; expected {DOG_ROI_N_CELLS}"])
    is_dog = classify_cells(grid, dog_mm).is_dog.to_numpy()
    if int(is_dog.sum()) != DOG_N_CELLS:
        fail([f"Dog cells = {int(is_dog.sum())}, expected {DOG_N_CELLS} (official v3)"])

    cx = grid.x_min_mm.to_numpy() + CELL_SIZE_MM / 2.0
    cy = grid.y_min_mm.to_numpy() + CELL_SIZE_MM / 2.0
    order = [pid for pid, _, _, _ in PART_DEFS if pid in geoms]
    part_of = np.full(len(grid), -1, dtype=int)
    di = np.flatnonzero(is_dog)
    boxes = shapely.box(
        grid.x_min_mm.to_numpy()[di],
        grid.y_min_mm.to_numpy()[di],
        grid.x_min_mm.to_numpy()[di] + CELL_SIZE_MM,
        grid.y_min_mm.to_numpy()[di] + CELL_SIZE_MM,
    )
    ov = np.stack([shapely.area(shapely.intersection(boxes, geoms[p])) for p in order], 1)
    pick = ov.argmax(1)
    zero = ov.max(1) < 1e-9
    n_zero = int(zero.sum())
    if n_zero:
        dist = np.stack([shapely.distance(boxes[zero], geoms[p]) for p in order], 1)
        pick[zero] = dist.argmin(1)
    part_of[di] = pick
    part_keys = np.array([order[k] if k >= 0 else None for k in part_of], dtype=object)

    half_masks = assign_halves(part_keys, cy, splits)
    for owner in ("head", "body"):
        n_part = int((part_keys == owner).sum())
        n_halves = int(half_masks[f"{owner}_upper"].sum() + half_masks[f"{owner}_lower"].sum())
        if n_part != n_halves:
            fail([f"{owner} halves ({n_halves}) do not partition the part ({n_part})"])

    cells = grid[["grid_id", "gx", "gy", "x_min_mm", "y_min_mm"]].copy()
    cells["is_dog"] = is_dog
    cells["part"] = part_keys
    for key, _, _, owner in BAND_DEFS:
        cells[key] = shapely.contains_xy(bands[key], cx, cy) & (part_keys == owner)
    for owner, side, _, _ in HALF_DEFS:
        cells[f"{owner}_{side}"] = half_masks[f"{owner}_{side}"]

    records = []
    covers_rows = []
    for pid, rid, name, _ in PART_DEFS:
        mask = cells["part"] == pid
        n = int(mask.sum())
        desc = (
            f"{name} of the official Dog outline v3, traced on Visible Colour only. "
            "Group A partition (one part per Dog cell)."
        )
        extra = {}
        if pid in LEG_KEYS:
            extra["convention_note"] = LEG_SIDE_NOTE
            extra["leg_side_convention"] = LEG_SIDE_CONVENTION
            desc += " " + LEG_SIDE_NOTE
        if pid in splits:
            extra["y_split_mm_value"] = splits[pid]
            desc += " " + HALF_RULE_NOTE
        rec_row = build_record(
            region_id=rid,
            name=name,
            description=desc,
            cell_count=n,
            geom=geoms[pid],
            region_group="partition",
            **extra,
        )
        records.append(rec_row)
        covers_rows.append(pd.DataFrame({"region_id": rid, "grid_id": cells.loc[mask, "grid_id"].to_numpy()}))

    for owner, side, rid, name in HALF_DEFS:
        col = f"{owner}_{side}"
        mask = cells[col].to_numpy()
        rec_row = build_record(
            region_id=rid,
            name=name,
            description=(
                f"{name} of the official Dog outline, Visible Colour only. Main top test. "
                + HALF_RULE_NOTE
                + f" y_split_mm={splits[owner]:.3f}."
            ),
            cell_count=int(mask.sum()),
            geom=half_geoms[col],
            region_group="half",
            parent_region_id=PART_ID[owner],
            y_split_mm_value=splits[owner],
        )
        records.append(rec_row)
        covers_rows.append(pd.DataFrame({"region_id": rid, "grid_id": cells.loc[mask, "grid_id"].to_numpy()}))

    for key, rid, name, owner in BAND_DEFS:
        mask = cells[key].to_numpy()
        rec_row = build_record(
            region_id=rid,
            name=name,
            description=(
                f"{name}: secondary {band_cm:g} cm top-edge band of {PART_NAME[owner]}, "
                "Visible Colour only. Not the main top test (the main test is upper half vs lower half)."
            ),
            cell_count=int(mask.sum()),
            geom=bands[key],
            region_group="band_secondary",
            parent_region_id=PART_ID[owner],
        )
        records.append(rec_row)
        covers_rows.append(pd.DataFrame({"region_id": rid, "grid_id": cells.loc[mask, "grid_id"].to_numpy()}))

    covers = pd.concat(covers_rows, ignore_index=True)
    sum_parts = int((cells["part"].notna()).sum())
    if sum_parts != DOG_N_CELLS:
        fail([f"partition cells {sum_parts} != Dog cells {DOG_N_CELLS}"])

    geom_by_id = {}
    for pid, rid, _, _ in PART_DEFS:
        geom_by_id[rid] = geoms[pid]
    for owner, side, rid, _ in HALF_DEFS:
        geom_by_id[rid] = half_geoms[f"{owner}_{side}"]
    for key, rid, _, _ in BAND_DEFS:
        geom_by_id[rid] = bands[key]
    region_nums = {
        rec_row["region_id"]: {
            "name": rec_row["name"],
            "region_group": rec_row["region_group"],
            "cells": rec_row["cell_count"],
            "area_cm2": _area_cm2(geom_by_id[rec_row["region_id"]]),
        }
        for rec_row in records
    }
    numbers = {
        "created": date.today().isoformat(),
        "source": "docs/figures/dog_subregions_v1.json",
        "status": "frozen 2026-12-04 (geometry_status = final)",
        "dog_cells": int(is_dog.sum()),
        "sum_of_part_cells": sum_parts,
        "partition_exact": sum_parts == int(is_dog.sum()),
        "cells_assigned_by_nearest_part_because_zero_overlap": n_zero,
        "n_cut_lines": len(cuts),
        "n_pieces": len(faces_px),
        "n_unnamed_pieces_in_body": sum(1 for p in face_part if p is None),
        "top_band_cm": band_cm,
        "top_edge_pieces": n_top,
        "y_split_mm": {k: round(v, 3) for k, v in splits.items()},
        "leg_side_convention": LEG_SIDE_CONVENTION,
        "leg_side_convention_note": LEG_SIDE_NOTE,
        "search_area": "none (rejected; foreleg test uses Dog_Background)",
        "half_split_rule": data.get("half_split_rule"),
        "regions": region_nums,
        "notes": notes,
        "rules": {
            "partition": "largest-overlap cell assignment (touched Dog cells; fallback nearest part)",
            "halves": (
                "cell centre y vs the part polygon's y-midpoint (upper: y < split; lower: y >= split); "
                "y-extent from geometry only"
            ),
            "bands": "cell centre inside the band and the cell belongs to Head / Body; secondary check",
            "top_edge": "outline on the official Dog boundary, outward normal within 45 deg of up, not shadowed",
            "search_area": "not created",
        },
        "signal_statistics": "none computed (blindness)",
    }

    payload = {
        "frame": "NW-CRS-v1",
        "source": "docs/figures/dog_subregions_v1.json",
        "dog_polygon_source": "docs/figures/dog_regions_v3.json",
        "geometry_status": "final",
        "leg_side_convention": LEG_SIDE_CONVENTION,
        "leg_side_convention_note": LEG_SIDE_NOTE,
        "search_area": "none",
        "half_split_rule": data.get("half_split_rule"),
        "top_band_cm": band_cm,
        "transform": "data/processed/transforms/viscol_to_nwcrsv1.json",
        "regions": records,
        "covers_n_rows": int(len(covers)),
    }
    return {
        "payload": payload,
        "covers": covers,
        "cells": cells,
        "numbers": numbers,
        "geoms": geoms,
        "half_geoms": half_geoms,
        "bands": bands,
        "splits": splits,
        "dog_mm": dog_mm,
        "roi": roi,
        "model": model,
        "transform_record": rec,
        "order": order,
        "band_cm": band_cm,
    }


def write_outputs(built: dict, log=print) -> None:
    payload = built["payload"]
    covers = built["covers"]
    cells = built["cells"]
    numbers = built["numbers"]

    SUBREGIONS_JSON.parent.mkdir(parents=True, exist_ok=True)
    SUBREGIONS_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    covers.to_parquet(SUBREGION_COVERS_PARQUET, index=False)
    cells.to_parquet(WIDE_CELLS_PATH, index=False)

    feats = []
    by_id = {r["region_id"]: r for r in payload["regions"]}
    geom_by_id = {}
    for pid, rid, _, _ in PART_DEFS:
        geom_by_id[rid] = built["geoms"][pid]
    for owner, side, rid, _ in HALF_DEFS:
        geom_by_id[rid] = built["half_geoms"][f"{owner}_{side}"]
    for key, rid, _, _ in BAND_DEFS:
        geom_by_id[rid] = built["bands"][key]
    for rec_row in payload["regions"]:
        props = {
            "region_id": rec_row["region_id"],
            "name": rec_row["name"],
            "region_group": rec_row["region_group"],
            "geometry_status": "final",
            "cells": rec_row["cell_count"],
            "area_cm2": _area_cm2(geom_by_id[rec_row["region_id"]]),
        }
        if "parent_region_id" in rec_row:
            props["parent_region_id"] = rec_row["parent_region_id"]
        if "leg_side_convention" in rec_row:
            props["leg_side_convention"] = rec_row["leg_side_convention"]
        if "y_split_mm" in rec_row:
            props["y_split_mm"] = rec_row["y_split_mm"]
        feats.append({"type": "Feature", "properties": props, "geometry": mapping(geom_by_id[rec_row["region_id"]])})
    gj = {
        "type": "FeatureCollection",
        "name": "dog_subregions_v1",
        "crs": {"type": "name", "properties": {"name": "NW-CRS-v1 (non-geographic, millimetres)"}},
        "metadata": {
            "source": "visible colour only (drawn on the IIIF PJEZO dog crop); no MA-XRF, RIS-SWIR, Ca or M6 data used",
            "route": (
                f"crop px + {list(DOG_CROP_ORIGIN_PX)} -> viscol TPS -> NW-CRS-v1 mm; "
                "edges densified every 20 px; clipped to Dog_ROI"
            ),
            "leg_side_convention": LEG_SIDE_CONVENTION,
            "search_area": "none",
            "script": "src/night_watch_kg/subregions.py",
        },
        "features": feats,
    }
    GEOJSON_PATH.write_text(json.dumps(gj, indent=1), encoding="utf-8")

    QC_DIR.mkdir(parents=True, exist_ok=True)
    (QC_DIR / "numbers.json").write_text(json.dumps(numbers, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    _write_qc_figures(built)
    _assert_no_personal(SUBREGIONS_JSON)
    _assert_no_personal(GEOJSON_PATH)
    _assert_no_personal(QC_DIR / "numbers.json")
    _assert_no_personal(SUBREGION_SOURCE_FILE)

    log(f"Wrote {len(payload['regions'])} Region records to {SUBREGIONS_JSON.relative_to(REPO_ROOT).as_posix()}")
    log(f"COVERS rows: {len(covers)}")
    for rec_row in payload["regions"]:
        area = _area_cm2(geom_by_id[rec_row["region_id"]])
        log(f"  {rec_row['name']:<32} cells={rec_row['cell_count']:>6}  area={area:>8} cm2  group={rec_row['region_group']}")
    log("output=" + SUBREGIONS_JSON.relative_to(REPO_ROOT).as_posix())
    log("output=" + SUBREGION_COVERS_PARQUET.relative_to(REPO_ROOT).as_posix())
    log("output=" + GEOJSON_PATH.relative_to(REPO_ROOT).as_posix())
    log("output=" + WIDE_CELLS_PATH.relative_to(REPO_ROOT).as_posix())
    log("output=" + (QC_DIR / "numbers.json").relative_to(REPO_ROOT).as_posix())


_BANNED_PLACE_SHA256 = (
    (6, "4ee2eb1186d79b31196430a35f9d3523c6cd7e082958cda838ee0a12ae7e3046"),
    (7, "33330d7f7a56262d9ba7bcf833ded1ec7c5fff4af12d8170819a794e975b9f26"),
)


def _assert_no_personal(path: Path) -> None:
    text = path.read_text(encoding="utf-8").lower()
    banned = ("c:\\users", "c:/users", "/users/", "down" + "loads\\", "down" + "loads/")
    hits = [b for b in banned if b in text]
    # Place names are kept as SHA-256 digests so the names themselves are not stored in the code.
    for length, digest in _BANNED_PLACE_SHA256:
        if any(hashlib.sha256(text[i:i + length].encode("utf-8")).hexdigest() == digest
               for i in range(len(text) - length + 1)):
            hits.append(f"place:{digest[:8]}")
    if hits:
        raise RuntimeError(f"personal data in {path.name}: {hits}")


VIS_CROP_PNG = DATA_RAW_DIR / "iiif" / "PJEZO_region_dog_x10690_y8997_w2636_h2431.png"


def _warp_visible_to_roi(model, affine, mm_per_px=0.25, roi=None):
    """Visible Colour dog crop resampled onto the Dog_ROI in NW-CRS-v1 mm (QC background only)."""
    import cv2

    x0, y0, x1, y1 = roi if roi is not None else dog_roi_bounds_mm()
    w, h = int(round((x1 - x0) / mm_per_px)), int(round((y1 - y0) / mm_per_px))
    step = 20
    gx, gy = np.meshgrid(np.arange(0, w + step, step), np.arange(0, h + step, step))
    mm = np.stack([x0 + (gx.ravel() + 0.5) * mm_per_px, y0 + (gy.ravel() + 0.5) * mm_per_px], 1)
    a_inv = invert_transform(affine)
    u = apply_transform(a_inv, mm)
    for _ in range(8):
        u = u + (a_inv[:2, :2] @ (mm - np.asarray(model(u))).T).T
    ox, oy = DOG_CROP_ORIGIN_PX
    mx = cv2.resize((u[:, 0] - 0.5 - ox).reshape(gy.shape).astype(np.float32), (w + step, h + step))[:h, :w]
    my = cv2.resize((u[:, 1] - 0.5 - oy).reshape(gy.shape).astype(np.float32), (w + step, h + step))[:h, :w]
    crop = cv2.imread(str(VIS_CROP_PNG))[..., ::-1]
    rgb = cv2.remap(crop, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    return np.clip((rgb / 255.0) ** 0.6 * 1.25, 0, 1)


def _write_qc_figures(built: dict) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap, to_rgb
    from matplotlib.patches import Patch

    # Visible-photo warp only for QC (Visible Colour crop, no scientific maps).
    warp_visible_to_roi = _warp_visible_to_roi

    rec = built["transform_record"]
    model = built["model"]
    affine = np.array(rec["registration_matrix"]).reshape(3, 3)
    rgb = warp_visible_to_roi(model, affine)
    x0, y0, x1, y1 = built["roi"]
    ext = [x0 / 10, x1 / 10, y1 / 10, y0 / 10]
    geoms = built["geoms"]
    half_geoms = built["half_geoms"]
    bands = built["bands"]
    splits = built["splits"]
    cells = built["cells"]
    numbers = built["numbers"]
    order = built["order"]

    fig, ax = plt.subplots(figsize=(14, 10.2))
    ax.imshow(rgb, extent=ext, interpolation="bilinear")
    for pid in order:
        for p in polys_of(geoms[pid]):
            xs, ys = p.exterior.xy
            ax.fill(np.array(xs) / 10, np.array(ys) / 10, color=PART_COLOR[pid], alpha=0.35, lw=0)
            ax.plot(np.array(xs) / 10, np.array(ys) / 10, color=PART_COLOR[pid], lw=1.4)
    for key, col, hatch in (("top_of_skull", "#ffe600", "////"), ("top_of_back", "#00e5ff", "\\\\\\\\")):
        for p in polys_of(bands[key]):
            xs, ys = p.exterior.xy
            ax.fill(np.array(xs) / 10, np.array(ys) / 10, facecolor="none", edgecolor=col, hatch=hatch, lw=1.0)
    for owner, color in (("head", "white"), ("body", "white")):
        minx, _, maxx, _ = geoms[owner].bounds
        ax.plot([minx / 10, maxx / 10], [splits[owner] / 10, splits[owner] / 10], color=color, ls="--", lw=1.0)
    x, y = built["dog_mm"].exterior.xy
    ax.plot(np.array(x) / 10, np.array(y) / 10, color="white", lw=1.0)
    handles = [
        Patch(color=PART_COLOR[p], alpha=0.5, label=f"{PART_NAME[p]} ({numbers['regions'][PART_ID[p]]['cells']} cells)")
        for p in order
    ]
    for key, col in (("top_of_skull", "#ffe600"), ("top_of_back", "#00e5ff")):
        n = numbers["regions"][BAND_ID[key]]["cells"]
        handles.append(Patch(facecolor="none", edgecolor=col, hatch="////", label=f"{BAND_NAME[key]} ({n} cells, secondary)"))
    ax.legend(handles=handles, loc="lower left", fontsize=8, framealpha=0.85)
    ax.set_xlabel("x (cm, NW-CRS-v1)")
    ax.set_ylabel("y (cm, NW-CRS-v1)")
    ax.set_title(
        "Dog sub-regions v1 (frozen, visible colour only); "
        "dashed white = half-split of Head / Body; hatched bands = secondary 2.5 cm top edge"
    )
    fig.tight_layout()
    fig.savefig(QC_DIR / "overlay_subregions.png", dpi=110)
    plt.close(fig)

    nx = int(cells.gx.max() - cells.gx.min() + 1)
    ny = int(cells.gy.max() - cells.gy.min() + 1)
    gxi = (cells.gx - cells.gx.min()).to_numpy()
    gyi = (cells.gy - cells.gy.min()).to_numpy()
    part_index = {pid: i for i, pid in enumerate(order)}
    img1 = np.full((ny, nx), -1)
    for i, pid in enumerate(cells["part"].tolist()):
        if pid in part_index:
            img1[gyi[i], gxi[i]] = part_index[pid]
    cm1 = ListedColormap([(0.1, 0.1, 0.1)] + [to_rgb(PART_COLOR[p]) for p in order])
    img2 = np.zeros((ny, nx), dtype=int)
    img2[gyi, gxi] = np.where(cells["is_dog"].to_numpy(), 1, 0)
    # Encode halves + bands without using signal data.
    img2[gyi, gxi] = np.where(cells["head_upper"].to_numpy(), 2, img2[gyi, gxi])
    img2[gyi, gxi] = np.where(cells["head_lower"].to_numpy(), 3, img2[gyi, gxi])
    img2[gyi, gxi] = np.where(cells["body_upper"].to_numpy(), 4, img2[gyi, gxi])
    img2[gyi, gxi] = np.where(cells["body_lower"].to_numpy(), 5, img2[gyi, gxi])
    # Bands overdraw their parent half so the secondary check is visible.
    img2[gyi, gxi] = np.where(cells["top_of_skull"].to_numpy(), 6, img2[gyi, gxi])
    img2[gyi, gxi] = np.where(cells["top_of_back"].to_numpy(), 7, img2[gyi, gxi])
    cm2 = ListedColormap([
        (0.1, 0.1, 0.1),
        (0.45, 0.45, 0.45),
        to_rgb("#ff6b6b"),
        to_rgb("#c92a2a"),
        to_rgb("#b8825a"),
        to_rgb("#704214"),
        to_rgb("#ffe600"),
        to_rgb("#00e5ff"),
    ])
    fig, axs = plt.subplots(1, 2, figsize=(18, 6.8))
    axs[0].imshow(img1 + 1, cmap=cm1, vmin=0, vmax=len(order), extent=ext, interpolation="nearest")
    axs[0].set_title("2 mm cells: partition (one part per Dog cell)")
    axs[1].imshow(img2, cmap=cm2, vmin=0, vmax=7, extent=ext, interpolation="nearest")
    axs[1].set_title("2 mm cells: halves (main top test) and secondary top bands")
    for a in axs:
        a.set_xlabel("x (cm)")
        a.set_ylabel("y (cm)")
    axs[0].legend(handles=[Patch(color=PART_COLOR[p], label=PART_NAME[p]) for p in order], fontsize=7, loc="lower left")
    axs[1].legend(
        handles=[
            Patch(color=c, label=l)
            for c, l in (
                (to_rgb("#ff6b6b"), "Head (upper half)"),
                (to_rgb("#c92a2a"), "Head (lower half)"),
                (to_rgb("#b8825a"), "Body (upper half)"),
                (to_rgb("#704214"), "Body (lower half)"),
                (to_rgb("#ffe600"), "Top of skull (secondary)"),
                (to_rgb("#00e5ff"), "Top of back (secondary)"),
            )
        ],
        fontsize=7,
        loc="lower left",
    )
    fig.tight_layout()
    fig.savefig(QC_DIR / "cells_map.png", dpi=100)
    plt.close(fig)


def run(source_path: Path = SUBREGION_SOURCE_FILE, log=print) -> dict:
    built = build(source_path=source_path, log=log)
    write_outputs(built, log=log)
    return built["payload"]


def main() -> int:
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
