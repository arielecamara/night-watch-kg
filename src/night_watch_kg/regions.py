"""M2b: project the approved Dog polygon into NW-CRS-v1 and assign region memberships.

Since 2026-12-04 the Dog region uses the approved v3 outline in docs/figures/dog_regions_v3.json
(geometry_status = final): vertices in level-0 crop pixels of the IIIF PJEZO dog crop, traced on
Visible Colour only (no MA-XRF / RIS-SWIR / Ca data). Path: crop px + crop origin (10690, 8997)
-> edges densified every DOG_POLYGON_DENSIFY_PX px -> approved viscol TPS -> NW-CRS-v1 mm,
clipped to the locked Dog_ROI rectangle.

The archived draft (docs/figures/dog_regions_draft.json, kept unchanged) still defines the
Decision 1 Dog_ROI rectangle. Coordinate path for those draft geometries:

1. Vertices are in centimetres relative to the top-left of the IIIF PJEZO dog crop,
   using the published IIIF scale of 0.30 mm/px.
2. Crop centimetres are converted to crop pixels, then to full level-0
   Visible Colour pixels by adding the crop origin (10690, 8997).
3. The approved M3 Visible Colour -> MA-XRF thin-plate spline maps those
   level-0 pixels into NW-CRS-v1 millimetres.

Cell rule (Decision 2): a cell whose 2 x 2 mm rectangle is touched by the
Dog polygon is counted as Dog (full-cell inclusion). Every other Dog_ROI
cell is Dog_Background. There is no overlap and no unassigned cell.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import Polygon, box
from shapely.prepared import prep
from shapely.wkt import dumps as wkt_dumps

from .config import (
    CELL_SIZE_MM,
    COVERS_N_ROWS,
    CRS_NAME,
    DOG_CROP_ORIGIN_PX,
    DOG_GEOMETRY_STATUS,
    DOG_POLYGON_DENSIFY_PX,
    DOG_POLYGON_FILE,
    DOG_ROI_CROP_X_MIN_CM,
    DOG_ROI_CROP_Y_MIN_CM,
    DOG_ROI_HEIGHT_MM,
    DOG_ROI_N_CELLS,
    DOG_ROI_WIDTH_MM,
    DRAFT_REGIONS_FILE,
    IIIF_DRAFT_MM_PER_PX,
    QC_DOG_REGIONS_PNG,
    REGION_CELL_COLUMNS,
    REGION_CELLS_PARQUET,
    REGIONS_JSON,
    dog_roi_bounds_mm,
    dog_roi_bounds_mm_provisional,
)
from .grid import build_dog_roi_grid, write_grid_parquet
from .register import load_transform, model_from_record, warp_to_roi_model

WKT_PRECISION = 3
QC_PAD_MM = 20.0


def px_per_cm(mm_per_px: float = IIIF_DRAFT_MM_PER_PX) -> float:
    """Pixels per draft-ruler centimetre on the IIIF dog crop."""
    return 10.0 / mm_per_px


def crop_cm_to_level0_px(
    points_cm,
    origin_px: tuple[int, int] = DOG_CROP_ORIGIN_PX,
    mm_per_px: float = IIIF_DRAFT_MM_PER_PX,
) -> np.ndarray:
    """Crop-relative centimetres -> full level-0 Visible Colour pixels."""
    pts = np.asarray(points_cm, dtype=np.float64).reshape(-1, 2)
    scale = px_per_cm(mm_per_px)
    crop_px = pts * scale
    return crop_px + np.asarray(origin_px, dtype=np.float64)


def project_crop_cm_to_mm(points_cm, model, **kwargs) -> np.ndarray:
    """Crop-relative centimetres -> NW-CRS-v1 millimetres via a callable model."""
    return np.asarray(model(crop_cm_to_level0_px(points_cm, **kwargs)), dtype=np.float64)


def load_draft_geometries(path: Path = DRAFT_REGIONS_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_approved_dog(path: Path = DOG_POLYGON_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def project_crop_px_polygon(points_px, model, roi_bounds, densify_px: float = DOG_POLYGON_DENSIFY_PX) -> Polygon:
    """Crop-pixel polygon -> densified -> TPS -> NW-CRS-v1 mm, clipped to the Dog_ROI rectangle."""
    from shapely import segmentize

    src = as_valid_polygon(points_px, name="Dog (crop px)")
    dense = np.asarray(segmentize(src, densify_px).exterior.coords)[:-1]
    level0 = dense + np.asarray(DOG_CROP_ORIGIN_PX, dtype=np.float64)
    dog = as_valid_polygon(np.asarray(model(level0), dtype=np.float64), name="Dog")
    clipped = dog.intersection(rectangle_polygon(*roi_bounds))
    if not isinstance(clipped, Polygon):
        raise ValueError(f"Dog polygon clipped to Dog_ROI is not a single polygon: {clipped.geom_type}")
    return clipped


def load_viscol_model(path: Path | None = None):
    rec = load_transform("viscol") if path is None else json.loads(Path(path).read_text(encoding="utf-8"))
    if rec.get("registration_transform_type") != "tps":
        raise RuntimeError(
            f"M2b expects the approved viscol TPS; got {rec.get('registration_transform_type')!r}"
        )
    return rec, model_from_record(rec)


def as_valid_polygon(vertices_mm, name: str = "polygon") -> Polygon:
    """Build a simple, valid polygon with positive area (no self-intersections)."""
    from shapely.validation import explain_validity

    pts = np.asarray(vertices_mm, dtype=np.float64).reshape(-1, 2)
    if len(pts) < 3:
        raise ValueError(f"{name} needs at least 3 vertices, got {len(pts)}")
    poly = Polygon(pts)
    if poly.is_empty or not poly.is_valid or not poly.is_simple:
        raise ValueError(f"{name} is not a valid simple polygon: {explain_validity(poly)}")
    if poly.area <= 0:
        raise ValueError(f"{name} has non-positive area {poly.area}")
    return poly


def wkt_mm(geom) -> str:
    return wkt_dumps(geom, rounding_precision=WKT_PRECISION)


def snap_roi_origin_mm(x_mm: float, y_mm: float, size_mm: float = CELL_SIZE_MM) -> tuple[float, float]:
    """Snap a projected origin down onto the 2 mm grid (inclusive lower edges)."""
    return (float(np.floor(x_mm / size_mm) * size_mm), float(np.floor(y_mm / size_mm) * size_mm))


def compute_locked_dog_roi_bounds(model) -> tuple[float, float, float, float]:
    """Axis-aligned 65 x 45 cm rectangle snapped from the projected Decision 1 origin."""
    origin = project_crop_cm_to_mm(
        [[DOG_ROI_CROP_X_MIN_CM, DOG_ROI_CROP_Y_MIN_CM]], model
    )[0]
    x0, y0 = snap_roi_origin_mm(float(origin[0]), float(origin[1]))
    return (x0, y0, x0 + DOG_ROI_WIDTH_MM, y0 + DOG_ROI_HEIGHT_MM)


def rectangle_polygon(x_min: float, y_min: float, x_max: float, y_max: float) -> Polygon:
    return Polygon(
        [(x_min, y_min), (x_max, y_min), (x_max, y_max), (x_min, y_max), (x_min, y_min)]
    )


def classify_cells(grid: pd.DataFrame, dog: Polygon) -> pd.DataFrame:
    """Return a copy of the grid with boolean column is_dog (Decision 2 inclusion)."""
    prepared = prep(dog)
    is_dog = [
        prepared.intersects(box(float(r.x_min_mm), float(r.y_min_mm), float(r.x_max_mm), float(r.y_max_mm)))
        for r in grid.itertuples(index=False)
    ]
    out = grid.copy()
    out["is_dog"] = np.asarray(is_dog, dtype=bool)
    return out


def membership_table(grid: pd.DataFrame) -> pd.DataFrame:
    """(region_id, grid_id) rows for Dog_ROI + Dog + Dog_Background (146,250 rows)."""
    roi = pd.DataFrame(
        {"region_id": "region_dog_roi", "grid_id": grid["grid_id"].to_numpy()}
    )
    dog = pd.DataFrame(
        {
            "region_id": "region_dog",
            "grid_id": grid.loc[grid["is_dog"], "grid_id"].to_numpy(),
        }
    )
    background = pd.DataFrame(
        {
            "region_id": "region_dog_background",
            "grid_id": grid.loc[~grid["is_dog"], "grid_id"].to_numpy(),
        }
    )
    out = pd.concat([roi, dog, background], ignore_index=True)
    return out[list(REGION_CELL_COLUMNS)]


def _bbox(geom) -> tuple[float, float, float, float]:
    x_min, y_min, x_max, y_max = geom.bounds
    return (float(x_min), float(y_min), float(x_max), float(y_max))


def build_region_records(
    grid: pd.DataFrame,
    dog: Polygon,
    roi_bounds: tuple[float, float, float, float],
) -> list[dict]:
    x0, y0, x1, y1 = roi_bounds
    roi_poly = rectangle_polygon(x0, y0, x1, y1)
    n_dog = int(grid["is_dog"].sum())
    n_bg = int((~grid["is_dog"]).sum())
    if n_dog + n_bg != len(grid):
        raise RuntimeError("Dog + Dog_Background must equal the grid length")
    bg_geom = roi_poly.difference(dog)
    dog_bbox = _bbox(dog)
    if n_bg:
        bg_cells = grid.loc[~grid["is_dog"]]
        bg_bbox = (
            float(bg_cells["x_min_mm"].min()),
            float(bg_cells["y_min_mm"].min()),
            float(bg_cells["x_max_mm"].max()),
            float(bg_cells["y_max_mm"].max()),
        )
    else:
        bg_bbox = _bbox(bg_geom)
    return [
        {
            "region_id": "region_dog_roi",
            "name": "Dog_ROI",
            "description": "65 x 45 cm test rectangle on the dog area",
            "cell_count": int(len(grid)),
            "geometry_status": "final",
            "x_min_mm": float(x0),
            "y_min_mm": float(y0),
            "x_max_mm": float(x1),
            "y_max_mm": float(y1),
            "polygon_wkt_mm": wkt_mm(roi_poly),
        },
        {
            "region_id": "region_dog",
            "name": "Dog",
            "description": "Dog silhouette v3, traced on Visible Colour only (approved 2026-12-04)",
            "cell_count": n_dog,
            "geometry_status": DOG_GEOMETRY_STATUS,
            "x_min_mm": dog_bbox[0],
            "y_min_mm": dog_bbox[1],
            "x_max_mm": dog_bbox[2],
            "y_max_mm": dog_bbox[3],
            "polygon_wkt_mm": wkt_mm(dog),
        },
        {
            "region_id": "region_dog_background",
            "name": "Dog_Background",
            "description": "Cells in Dog_ROI not covered by Dog",
            "cell_count": n_bg,
            "geometry_status": DOG_GEOMETRY_STATUS,
            "x_min_mm": bg_bbox[0],
            "y_min_mm": bg_bbox[1],
            "x_max_mm": bg_bbox[2],
            "y_max_mm": bg_bbox[3],
            "polygon_wkt_mm": wkt_mm(bg_geom),
        },
    ]


def validate_partition(grid: pd.DataFrame, dog: Polygon, roi_bounds: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = roi_bounds
    roi_poly = rectangle_polygon(x0, y0, x1, y1)
    if not dog.within(roi_poly.buffer(1e-6)):
        raise RuntimeError("Projected Dog polygon is not inside the locked Dog_ROI rectangle")
    if len(grid) != DOG_ROI_N_CELLS:
        raise RuntimeError(f"Grid has {len(grid)} rows; expected {DOG_ROI_N_CELLS}")
    n_dog = int(grid["is_dog"].sum())
    n_bg = int((~grid["is_dog"]).sum())
    if n_dog + n_bg != DOG_ROI_N_CELLS:
        raise RuntimeError("Dog + Dog_Background does not equal 73,125")
    if n_dog == 0 or n_bg == 0:
        raise RuntimeError("Dog or Dog_Background has zero cells")
    if grid["grid_id"].duplicated().any() or grid["grid_id"].isna().any():
        raise RuntimeError("Grid IDs are not unique or contain nulls")


def write_regions_json(payload: dict, path: Path = REGIONS_JSON) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def write_region_cells_parquet(df: pd.DataFrame, path: Path = REGION_CELLS_PARQUET) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def write_qc_overlay(
    grid: pd.DataFrame,
    dog: Polygon,
    roi_bounds: tuple[float, float, float, float],
    viscol_record: dict,
    path: Path = QC_DOG_REGIONS_PNG,
) -> Path:
    """Warped Visible Colour Dog ROI with the projected polygon and cell mask."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as MplPolygon
    from matplotlib.patches import Rectangle

    x0, y0, x1, y1 = roi_bounds
    pad = QC_PAD_MM
    view = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    model = model_from_record(viscol_record)
    affine = np.array(viscol_record["registration_matrix"], dtype=np.float64).reshape(3, 3)
    rgb = warp_to_roi_model("viscol", "vis", model, affine, roi_mm=view)

    n_gx = int(grid["gx"].nunique())
    n_gy = int(grid["gy"].nunique())
    n_dog = int(grid["is_dog"].sum())
    n_bg = int((~grid["is_dog"]).sum())
    # Cell mask on the 2 mm grid, then shown in millimetre coordinates.
    order = grid.sort_values(["gy", "gx"], kind="mergesort")
    mask = order["is_dog"].to_numpy().reshape(n_gy, n_gx).astype(float)
    # 1 = Dog, 0 = background; hide nothing inside the ROI.
    mask_rgba = np.zeros((n_gy, n_gx, 4), dtype=np.float32)
    mask_rgba[mask == 1] = (0.95, 0.80, 0.10, 0.38)  # Dog: gold
    mask_rgba[mask == 0] = (0.15, 0.55, 0.70, 0.28)  # Background: teal

    fig, axes = plt.subplots(1, 2, figsize=(16.5, 8.2), dpi=120)
    dog_xy = np.asarray(dog.exterior.coords)
    for ax, title, show_photo in (
        (axes[0], "TPS-warped Visible Colour + cell mask + Dog outline", True),
        (axes[1], "Dog vs Dog_Background cell mask", False),
    ):
        if show_photo:
            ax.imshow(rgb, extent=(view[0], view[2], view[3], view[1]), origin="upper")
        else:
            ax.set_facecolor("#1a1a1a")
        ax.imshow(
            mask_rgba,
            extent=(x0, x1, y1, y0),
            origin="upper",
            interpolation="nearest",
            zorder=2,
        )
        ax.add_patch(
            Rectangle(
                (x0, y0),
                x1 - x0,
                y1 - y0,
                fill=False,
                edgecolor="red",
                linewidth=1.8,
                zorder=4,
                label=f"Dog_ROI  {len(grid):,} cells (final)",
            )
        )
        ax.add_patch(
            MplPolygon(
                dog_xy,
                closed=True,
                fill=False,
                edgecolor="yellow",
                linewidth=1.8,
                zorder=5,
                label=f"Dog  {n_dog:,} cells ({DOG_GEOMETRY_STATUS})",
            )
        )
        ax.set_xlim(view[0], view[2])
        ax.set_ylim(view[3], view[1])
        ax.set_xlabel("x (mm, NW-CRS-v1)")
        ax.set_ylabel("y (mm, NW-CRS-v1)")
        ax.set_title(title, fontsize=11)
        ax.legend(loc="lower left", fontsize=8, framealpha=0.92)
        ax.set_aspect("equal")

    fig.suptitle(
        f"M2b region QC  |  Dog_ROI {len(grid):,} cells ({n_gx} x {n_gy} of 2 x 2 mm)  |  "
        f"Dog {n_dog:,}  |  Dog_Background {n_bg:,}  |  COVERS {len(grid) * 2:,}\n"
        f"Locked Dog_ROI  x {x0:.1f}–{x1:.1f} mm,  y {y0:.1f}–{y1:.1f} mm   "
        f"(shift vs M2a provisional: x {x0 - dog_roi_bounds_mm_provisional()[0]:+.1f} mm, y {y0 - dog_roi_bounds_mm_provisional()[1]:+.1f} mm)",
        fontsize=12,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.90))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def run(log=print) -> dict:
    rec, model = load_viscol_model()
    computed = compute_locked_dog_roi_bounds(model)
    expected = dog_roi_bounds_mm()
    if computed != expected:
        raise RuntimeError(
            f"Locked Dog_ROI bounds {computed} do not match the documented constants {expected}"
        )
    approved = load_approved_dog()
    points_px = approved["regions"]["Dog"]["points_px"]
    dog = project_crop_px_polygon(points_px, model, computed)
    provisional = dog_roi_bounds_mm_provisional()
    shift = tuple(computed[i] - provisional[i] for i in range(4))

    grid = build_dog_roi_grid()
    # Confirm the parquet-ready grid uses the locked rectangle.
    if (
        float(grid["x_min_mm"].min()) != computed[0]
        or float(grid["y_min_mm"].min()) != computed[1]
        or float(grid["x_max_mm"].max()) != computed[2]
        or float(grid["y_max_mm"].max()) != computed[3]
    ):
        raise RuntimeError("build_dog_roi_grid() does not match the locked Dog_ROI bounds")

    grid = classify_cells(grid, dog)
    validate_partition(grid, dog, computed)
    regions = build_region_records(grid, dog, computed)
    covers = membership_table(grid)
    if len(covers) != COVERS_N_ROWS:
        raise RuntimeError(f"COVERS rows {len(covers)}; expected {COVERS_N_ROWS}")

    payload = {
        "frame": CRS_NAME,
        "dog_polygon_source": "docs/figures/dog_regions_v3.json",
        "dog_polygon_provenance": approved["provenance"],
        "archived_draft_source": "docs/figures/dog_regions_draft.json",
        "transform": "data/processed/transforms/viscol_to_nwcrsv1.json",
        "transform_type": rec["registration_transform_type"],
        "crop_cm_to_px": {
            "iiif_draft_mm_per_px": IIIF_DRAFT_MM_PER_PX,
            "px_per_cm": px_per_cm(),
            "dog_crop_origin_px": list(DOG_CROP_ORIGIN_PX),
            "rule": "Dog_ROI only: crop_cm * (10 / 0.30) + (10690, 8997) -> viscol TPS -> NW-CRS-v1 mm",
        },
        "crop_px_to_mm": {
            "dog_crop_origin_px": list(DOG_CROP_ORIGIN_PX),
            "densify_px": DOG_POLYGON_DENSIFY_PX,
            "rule": "Dog: crop_px + (10690, 8997) -> densify -> viscol TPS -> NW-CRS-v1 mm, clipped to Dog_ROI",
        },
        "dog_roi_bounds_provisional_mm": list(provisional),
        "dog_roi_bounds_mm": list(computed),
        "dog_roi_bounds_shift_mm": list(shift),
        "dog_polygon_area_mm2": float(dog.area),
        "dog_polygon_area_cm2": float(dog.area / 100.0),
        "dog_polygon_n_vertices": int(len(np.asarray(dog.exterior.coords)) - 1),
        "dog_polygon_n_vertices_source": int(len(points_px)),
        "regions": regions,
    }
    write_regions_json(payload)
    write_region_cells_parquet(covers)
    # Refresh the grid parquet so M2a/M2b share the locked 73,125 cells.
    write_grid_parquet(grid.drop(columns=["is_dog"]))
    qc_path = write_qc_overlay(grid, dog, computed, rec)

    n_dog = int(grid["is_dog"].sum())
    n_bg = int((~grid["is_dog"]).sum())
    log(f"Wrote 3 Region rows to data/processed/regions/regions.json")
    log(
        f"Dog_ROI {len(grid)} cells  |  Dog {n_dog}  |  Dog_Background {n_bg}  |  "
        f"COVERS {len(covers)}"
    )
    log(
        f"Locked Dog_ROI mm {computed}  (provisional {provisional}, shift {shift})"
    )
    log(
        f"Dog polygon area {dog.area:.1f} mm2 ({dog.area / 100.0:.1f} cm2), "
        f"valid={dog.is_valid}, vertices={len(np.asarray(dog.exterior.coords)) - 1}"
    )
    log("output=data/processed/regions/regions.json")
    log("output=data/processed/regions/region_cells.parquet")
    log("output=data/processed/qc/qc_dog_regions_nwcrsv1.png")
    log("output=data/processed/grids/grid_cells_2mm.parquet")
    return payload


def main() -> int:
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
