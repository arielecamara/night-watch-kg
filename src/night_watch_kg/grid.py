"""2 x 2 mm NW-CRS-v1 Grid cells for the Dog ROI (locked in M2b)."""
from __future__ import annotations

import math
from collections.abc import Iterator

import pandas as pd

from .config import (
    CELL_SIZE_MM,
    CRS_HEIGHT_MM,
    CRS_WIDTH_MM,
    DOG_ROI_N_CELLS,
    GRID_COLUMNS,
    GRID_ID_TEMPLATE,
    GRID_PARQUET,
    MACRO_BLOCK_CELLS,
    N_GX_CANVAS,
    N_GY_CANVAS,
    dog_roi_bounds_mm,
    dog_roi_bounds_mm_provisional,
)


def format_grid_id(gx: int, gy: int) -> str:
    """Permanent whole-painting ID: cell_2mm_x{gx:04d}_y{gy:04d}."""
    return GRID_ID_TEMPLATE.format(gx=gx, gy=gy)


def parent_block_indices(gx: int, gy: int, cells_per_block: int = MACRO_BLOCK_CELLS) -> tuple[int, int]:
    """On-the-fly 10 x 10 mm parent block: floor(gx / 5), floor(gy / 5)."""
    return (gx // cells_per_block, gy // cells_per_block)


def cell_edges_mm(gx: int, gy: int, size_mm: float = CELL_SIZE_MM) -> tuple[float, float, float, float]:
    """Return (x_min_mm, y_min_mm, x_max_mm, y_max_mm) with exclusive max edges."""
    x_min = gx * size_mm
    y_min = gy * size_mm
    return (float(x_min), float(y_min), float(x_min + size_mm), float(y_min + size_mm))


def n_cells_along(length_mm: float, size_mm: float = CELL_SIZE_MM) -> int:
    """Number of cells needed to cover a canvas axis, padding a partial last cell."""
    return math.ceil(length_mm / size_mm)


def is_edge_padded_cell(
    gx: int,
    gy: int,
    canvas_width_mm: float = CRS_WIDTH_MM,
    canvas_height_mm: float = CRS_HEIGHT_MM,
    size_mm: float = CELL_SIZE_MM,
) -> bool:
    """True only for padded right/bottom canvas-border cells (Decision 3)."""
    _, _, x_max, y_max = cell_edges_mm(gx, gy, size_mm)
    return x_max > canvas_width_mm or y_max > canvas_height_mm


def canvas_intersection_mm(
    gx: int,
    gy: int,
    canvas_width_mm: float = CRS_WIDTH_MM,
    canvas_height_mm: float = CRS_HEIGHT_MM,
    size_mm: float = CELL_SIZE_MM,
) -> tuple[float, float, float, float] | None:
    """Overlap of the cell with the real canvas, or None if the cell is outside.

    Statistics must use only this intersection (never treat out-of-canvas
    padding as a measured value of 0).
    """
    x_min, y_min, x_max, y_max = cell_edges_mm(gx, gy, size_mm)
    ix_min = max(x_min, 0.0)
    iy_min = max(y_min, 0.0)
    ix_max = min(x_max, canvas_width_mm)
    iy_max = min(y_max, canvas_height_mm)
    if ix_max <= ix_min or iy_max <= iy_min:
        return None
    return (ix_min, iy_min, ix_max, iy_max)


def snap_interval_to_cells(start_mm: float, end_mm: float, size_mm: float = CELL_SIZE_MM) -> tuple[int, int]:
    """Inclusive grid-index range covering [start_mm, end_mm).

    If a region bound enters a cell without reaching its far edge, the cell is
    included (Decision 1 outward expansion). A bound that already lies on a
    grid line is not expanded into the neighbouring cell.
    """
    if end_mm <= start_mm:
        raise ValueError(f"Interval must be non-empty: [{start_mm}, {end_mm})")
    g0 = math.floor(start_mm / size_mm)
    g1 = math.ceil(end_mm / size_mm) - 1
    return (int(g0), int(g1))


def cell_record(
    gx: int,
    gy: int,
    canvas_width_mm: float = CRS_WIDTH_MM,
    canvas_height_mm: float = CRS_HEIGHT_MM,
    size_mm: float = CELL_SIZE_MM,
) -> dict:
    x_min, y_min, x_max, y_max = cell_edges_mm(gx, gy, size_mm)
    return {
        "grid_id": format_grid_id(gx, gy),
        "gx": int(gx),
        "gy": int(gy),
        "x_min_mm": x_min,
        "y_min_mm": y_min,
        "x_max_mm": x_max,
        "y_max_mm": y_max,
        "size_mm": float(size_mm),
        "is_edge_padded": is_edge_padded_cell(
            gx, gy, canvas_width_mm, canvas_height_mm, size_mm
        ),
    }


def iter_cell_records(
    gx0: int,
    gx1: int,
    gy0: int,
    gy1: int,
    canvas_width_mm: float = CRS_WIDTH_MM,
    canvas_height_mm: float = CRS_HEIGHT_MM,
    size_mm: float = CELL_SIZE_MM,
) -> Iterator[dict]:
    for gy in range(gy0, gy1 + 1):
        for gx in range(gx0, gx1 + 1):
            yield cell_record(gx, gy, canvas_width_mm, canvas_height_mm, size_mm)


def build_grid(
    x_min_mm: float,
    y_min_mm: float,
    x_max_mm: float,
    y_max_mm: float,
    canvas_width_mm: float = CRS_WIDTH_MM,
    canvas_height_mm: float = CRS_HEIGHT_MM,
    size_mm: float = CELL_SIZE_MM,
) -> pd.DataFrame:
    """Build a Grid table for a rectangle already expressed in NW-CRS-v1 mm."""
    gx0, gx1 = snap_interval_to_cells(x_min_mm, x_max_mm, size_mm)
    gy0, gy1 = snap_interval_to_cells(y_min_mm, y_max_mm, size_mm)
    rows = list(
        iter_cell_records(gx0, gx1, gy0, gy1, canvas_width_mm, canvas_height_mm, size_mm)
    )
    return pd.DataFrame(rows, columns=list(GRID_COLUMNS))


def build_dog_roi_grid() -> pd.DataFrame:
    """Generate the 73,125 Dog ROI cells on the whole-painting NW-CRS-v1 index."""
    x_min, y_min, x_max, y_max = dog_roi_bounds_mm()
    df = build_grid(x_min, y_min, x_max, y_max)
    if len(df) != DOG_ROI_N_CELLS:
        raise RuntimeError(
            f"Dog ROI grid has {len(df)} rows; expected {DOG_ROI_N_CELLS}"
        )
    return df


def write_grid_parquet(df: pd.DataFrame, path=GRID_PARQUET):
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def main() -> int:
    assert n_cells_along(CRS_WIDTH_MM) == N_GX_CANVAS
    assert n_cells_along(CRS_HEIGHT_MM) == N_GY_CANVAS
    df = build_dog_roi_grid()
    path = write_grid_parquet(df)
    x_min, y_min, x_max, y_max = dog_roi_bounds_mm()
    padded = int(df["is_edge_padded"].sum())
    print(
        f"Wrote {len(df)} Grid rows to data/processed/grids/grid_cells_2mm.parquet"
    )
    print(
        f"gx {int(df['gx'].min())}..{int(df['gx'].max())}, "
        f"gy {int(df['gy'].min())}..{int(df['gy'].max())}"
    )
    print(
        f"x_min_mm {df['x_min_mm'].min()} .. x_max_mm {df['x_max_mm'].max()} "
        f"(ROI [{x_min}, {x_max}))"
    )
    print(
        f"y_min_mm {df['y_min_mm'].min()} .. y_max_mm {df['y_max_mm'].max()} "
        f"(ROI [{y_min}, {y_max}))"
    )
    print(f"size_mm unique={sorted(df['size_mm'].unique().tolist())} is_edge_padded={padded}")
    print("output=data/processed/grids/grid_cells_2mm.parquet")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
