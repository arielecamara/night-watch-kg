from night_watch_kg.config import (
    CELL_SIZE_MM,
    CRS_HEIGHT_MM,
    CRS_WIDTH_MM,
    DOG_ROI_HEIGHT_MM,
    DOG_ROI_N_CELLS,
    DOG_ROI_N_GX,
    DOG_ROI_N_GY,
    DOG_ROI_WIDTH_MM,
    GRID_COLUMNS,
    N_GX_CANVAS,
    N_GY_CANVAS,
    dog_roi_bounds_mm,
    dog_roi_bounds_mm_provisional,
)
from night_watch_kg.grid import (
    build_dog_roi_grid,
    build_grid,
    cell_edges_mm,
    format_grid_id,
    n_cells_along,
    parent_block_indices,
    snap_interval_to_cells,
)


def test_grid_id_zero_padding_and_example():
    assert format_grid_id(250, 1250) == "cell_2mm_x0250_y1250"
    assert format_grid_id(0, 0) == "cell_2mm_x0000_y0000"
    assert format_grid_id(2281, 1910) == "cell_2mm_x2281_y1910"


def test_edges_and_indices_are_snapped_to_2mm():
    x_min, y_min, x_max, y_max = cell_edges_mm(250, 1250)
    assert (x_min, y_min, x_max, y_max) == (500.0, 2500.0, 502.0, 2502.0)
    assert x_min / CELL_SIZE_MM == 250
    assert y_min / CELL_SIZE_MM == 1250
    assert x_max - x_min == CELL_SIZE_MM
    assert y_max - y_min == CELL_SIZE_MM


def test_grid_id_is_permanent_for_the_same_indices():
    assert format_grid_id(1690, 1535) == format_grid_id(1690, 1535)
    assert format_grid_id(1690, 1535) == "cell_2mm_x1690_y1535"


def test_parent_block_is_floor_division_by_five():
    assert parent_block_indices(250, 1250) == (50, 250)
    assert parent_block_indices(0, 0) == (0, 0)
    assert parent_block_indices(4, 9) == (0, 1)
    assert parent_block_indices(5, 10) == (1, 2)


def test_canvas_cell_counts_match_schema():
    assert n_cells_along(CRS_WIDTH_MM) == N_GX_CANVAS == 2282
    assert n_cells_along(CRS_HEIGHT_MM) == N_GY_CANVAS == 1911


def test_snap_on_exact_grid_lines_does_not_expand():
    assert snap_interval_to_cells(3380.0, 4030.0) == (1690, 2014)
    assert snap_interval_to_cells(3070.0, 3520.0) == (1535, 1759)
    assert 2014 - 1690 + 1 == DOG_ROI_N_GX
    assert 1759 - 1535 + 1 == DOG_ROI_N_GY


def test_snap_expands_outward_when_a_bound_cuts_a_cell():
    # 3381 mm sits inside cell gx=1690 ([3380, 3382)); include that cell.
    assert snap_interval_to_cells(3381.0, 4030.0)[0] == 1690
    # 4029 mm sits inside cell gx=2014 ([4028, 4030)); include that cell.
    assert snap_interval_to_cells(3380.0, 4029.0)[1] == 2014


def test_provisional_dog_roi_bounds():
    x_min, y_min, x_max, y_max = dog_roi_bounds_mm_provisional()
    assert (x_min, y_min, x_max, y_max) == (3380.0, 3070.0, 4030.0, 3520.0)
    assert x_max - x_min == DOG_ROI_WIDTH_MM
    assert y_max - y_min == DOG_ROI_HEIGHT_MM


def test_synthetic_grid_schema_and_count():
    df = build_grid(0.0, 0.0, 6.0, 4.0, canvas_width_mm=6.0, canvas_height_mm=4.0)
    assert list(df.columns) == list(GRID_COLUMNS)
    assert len(df) == 6  # 3 x 2 cells
    assert set(df["gx"]) == {0, 1, 2}
    assert set(df["gy"]) == {0, 1}
    assert df["grid_id"].is_unique
    assert (df["size_mm"] == 2.0).all()
    assert not df.isna().any().any()


def test_build_dog_roi_grid_count_and_ids():
    df = build_dog_roi_grid()
    x_min, y_min, x_max, y_max = dog_roi_bounds_mm()
    assert (x_min, y_min, x_max, y_max) == (3382.0, 3064.0, 4032.0, 3514.0)
    assert len(df) == DOG_ROI_N_CELLS == 73125
    assert list(df.columns) == list(GRID_COLUMNS)
    assert df["grid_id"].is_unique
    assert not df.isna().any().any()
    assert int(df["gx"].min()) == 1691 and int(df["gx"].max()) == 2015
    assert int(df["gy"].min()) == 1532 and int(df["gy"].max()) == 1756
    assert df["x_min_mm"].min() == x_min
    assert df["x_max_mm"].max() == x_max
    assert df["y_min_mm"].min() == y_min
    assert df["y_max_mm"].max() == y_max
    assert (df["size_mm"] == 2.0).all()
    assert int(df["is_edge_padded"].sum()) == 0
    first = df.iloc[0]
    assert first["grid_id"] == "cell_2mm_x1691_y1532"
    assert first["x_min_mm"] == first["gx"] * 2.0
    assert first["y_min_mm"] == first["gy"] * 2.0
