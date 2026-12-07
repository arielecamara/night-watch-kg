"""Unit tests for the Dog sub-region half-split rule (geometry only, no signals)."""
import numpy as np
import pandas as pd
from shapely.geometry import Polygon

from night_watch_kg.grid import build_grid
from night_watch_kg.subregions import (
    HALF_RULE_NOTE,
    LEG_SIDE_CONVENTION,
    assign_halves,
    half_geometries,
    y_split_mm,
)


def test_y_split_is_midpoint_of_polygon_y_extent():
    part = Polygon([(0.0, 10.0), (8.0, 10.0), (8.0, 30.0), (0.0, 30.0)])
    assert y_split_mm(part) == 20.0


def test_assign_halves_uses_cell_centre_and_inclusive_lower():
    # 1 x 5 cells of 2 mm: y [0, 10). Centres at 1, 3, 5, 7, 9.
    # Midpoint of the part polygon y-extent [0, 10] is 5. Upper: y < 5; lower: y >= 5.
    grid = build_grid(0.0, 0.0, 2.0, 10.0, canvas_width_mm=2.0, canvas_height_mm=10.0)
    cy = grid["y_min_mm"].to_numpy() + 1.0
    part_keys = np.array(["head"] * len(grid), dtype=object)
    masks = assign_halves(part_keys, cy, {"head": 5.0, "body": 5.0})
    assert int(masks["head_upper"].sum()) == 2
    assert int(masks["head_lower"].sum()) == 3
    assert list(grid.loc[masks["head_upper"], "y_min_mm"]) == [0.0, 2.0]
    assert list(grid.loc[masks["head_lower"], "y_min_mm"]) == [4.0, 6.0, 8.0]
    # A centre exactly on the split belongs to the lower half.
    assert float(cy[masks["head_lower"]][0]) == 5.0
    # Cells of another part are not classified as head halves.
    other = np.array(["collar"] * len(grid), dtype=object)
    empty = assign_halves(other, cy, {"head": 5.0, "body": 5.0})
    assert int(empty["head_upper"].sum() + empty["head_lower"].sum()) == 0


def test_half_geometries_split_area_at_the_midline():
    part = Polygon([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)])
    upper, lower = half_geometries(part, 5.0)
    assert upper.area == 50.0 and lower.area == 50.0
    assert upper.bounds[3] == 5.0
    assert lower.bounds[1] == 5.0


def test_half_split_rule_text_is_documented():
    assert "centre y" in HALF_RULE_NOTE
    assert LEG_SIDE_CONVENTION == "viewer"
