from night_watch_kg.config import CRS_HEIGHT_MM, CRS_WIDTH_MM
from night_watch_kg.grid import (
    build_dog_roi_grid,
    build_grid,
    canvas_intersection_mm,
    is_edge_padded_cell,
    n_cells_along,
)


def test_synthetic_partial_border_cells_are_flagged():
    # Canvas 5.0 x 3.5 mm with 2 mm cells: right remainder 1.0 mm, bottom 1.5 mm.
    width, height, size = 5.0, 3.5, 2.0
    assert n_cells_along(width, size) == 3
    assert n_cells_along(height, size) == 2
    # Cover the padded cell extents (6 x 4 mm) so right/bottom border cells are included.
    df = build_grid(0.0, 0.0, 6.0, 4.0, canvas_width_mm=width, canvas_height_mm=height, size_mm=size)
    assert len(df) == 6
    padded = {(int(r.gx), int(r.gy)) for r in df.itertuples() if r.is_edge_padded}
    unpadded = {(int(r.gx), int(r.gy)) for r in df.itertuples() if not r.is_edge_padded}
    assert unpadded == {(0, 0), (1, 0)}
    assert padded == {(2, 0), (0, 1), (1, 1), (2, 1)}


def test_canvas_intersection_uses_only_real_painting_extent():
    width, height, size = 5.0, 3.5, 2.0
    # Full interior cell is unchanged.
    assert canvas_intersection_mm(0, 0, width, height, size) == (0.0, 0.0, 2.0, 2.0)
    # Right padded cell: only 1.0 mm of real width.
    assert canvas_intersection_mm(2, 0, width, height, size) == (4.0, 0.0, 5.0, 2.0)
    # Bottom padded cell: only 1.5 mm of real height.
    assert canvas_intersection_mm(0, 1, width, height, size) == (0.0, 2.0, 2.0, 3.5)
    # Corner padded cell: 1.0 x 1.5 mm of real canvas.
    assert canvas_intersection_mm(2, 1, width, height, size) == (4.0, 2.0, 5.0, 3.5)
    for gx, gy in ((2, 0), (0, 1), (1, 1), (2, 1)):
        ix_min, iy_min, ix_max, iy_max = canvas_intersection_mm(gx, gy, width, height, size)
        assert 0.0 <= ix_min < ix_max <= width
        assert 0.0 <= iy_min < iy_max <= height
        # The padded remainder is not part of the intersection (never treated as 0).
        assert (ix_max - ix_min) * (iy_max - iy_min) < 2.0 * 2.0


def test_whole_painting_remainders_match_decision_3():
    assert CRS_WIDTH_MM == 4563.0
    assert CRS_HEIGHT_MM == 3821.5
    assert 4563.0 % 2.0 == 1.0
    assert round(3821.5 % 2.0, 1) == 1.5
    assert is_edge_padded_cell(2281, 0) is True   # right border
    assert is_edge_padded_cell(0, 1910) is True   # bottom border
    assert is_edge_padded_cell(2281, 1910) is True
    assert is_edge_padded_cell(0, 0) is False
    assert is_edge_padded_cell(2280, 1909) is False
    # Real extent of the padded right/bottom cells.
    right = canvas_intersection_mm(2281, 0)
    assert right == (4562.0, 0.0, 4563.0, 2.0)
    bottom = canvas_intersection_mm(0, 1910)
    assert bottom == (0.0, 3820.0, 2.0, 3821.5)


def test_dog_roi_does_not_touch_the_padded_canvas_border():
    df = build_dog_roi_grid()
    assert int(df["is_edge_padded"].sum()) == 0
    assert df["x_max_mm"].max() <= CRS_WIDTH_MM
    assert df["y_max_mm"].max() <= CRS_HEIGHT_MM
    assert df["x_min_mm"].min() >= 0.0
    assert df["y_min_mm"].min() >= 0.0
