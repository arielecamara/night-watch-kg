"""Layer-1 unit tests for M2b region projection and full-cell inclusion."""
import numpy as np
import pytest
from shapely.geometry import Polygon
from shapely.wkt import loads as wkt_loads

from night_watch_kg.grid import build_grid
from night_watch_kg.regions import (
    as_valid_polygon,
    build_region_records,
    classify_cells,
    crop_cm_to_level0_px,
    membership_table,
    project_crop_cm_to_mm,
    px_per_cm,
    snap_roi_origin_mm,
    wkt_mm,
)


def _identity_model(mm_per_px=0.30):
    """Native pixels -> mm at a uniform scale, origin at (0, 0)."""

    def model(pts):
        return np.asarray(pts, dtype=np.float64) * mm_per_px

    return model


def test_crop_cm_to_level0_px_adds_origin_and_uses_published_scale():
    # 0.30 mm/px => 10 mm / 0.30 = 33.333... px per cm
    assert px_per_cm(0.30) == pytest.approx(10.0 / 0.30)
    pts = crop_cm_to_level0_px([[0, 0], [5, 25], [70, 70]], origin_px=(10690, 8997), mm_per_px=0.30)
    assert list(pts[0]) == pytest.approx([10690.0, 8997.0])
    assert pts[1, 0] == pytest.approx(10690.0 + 5 * (10.0 / 0.30))
    assert pts[1, 1] == pytest.approx(8997.0 + 25 * (10.0 / 0.30))
    assert pts[2, 0] == pytest.approx(10690.0 + 70 * (10.0 / 0.30))


def test_project_crop_cm_through_synthetic_transform():
    # origin_px = (0, 0), 0.30 mm/px: 1 cm on the crop = 10 mm in the frame.
    mm = project_crop_cm_to_mm([[5, 25], [8.5, 26.5]], _identity_model(0.30), origin_px=(0, 0), mm_per_px=0.30)
    assert mm[0] == pytest.approx([50.0, 250.0])
    assert mm[1] == pytest.approx([85.0, 265.0])


def test_as_valid_polygon_rejects_self_intersection_and_accepts_simple():
    simple = as_valid_polygon([[0, 0], [10, 0], [10, 8], [0, 8]], name="simple")
    assert simple.is_valid and simple.is_simple and simple.area == 80.0
    with pytest.raises(ValueError, match="not a valid simple polygon"):
        as_valid_polygon([[0, 0], [10, 0], [0, 8], [10, 8]], name="bowtie")


def test_wkt_roundtrip_is_valid_and_closed():
    poly = as_valid_polygon([[0, 0], [4, 0], [4, 2], [0, 2]])
    text = wkt_mm(poly)
    assert text.startswith("POLYGON")
    loaded = wkt_loads(text)
    assert loaded.is_valid and loaded.area == pytest.approx(poly.area)


def test_snap_roi_origin_floors_to_2mm():
    assert snap_roi_origin_mm(3382.13, 3064.35) == (3382.0, 3064.0)
    assert snap_roi_origin_mm(3382.0, 3064.0) == (3382.0, 3064.0)
    assert snap_roi_origin_mm(3381.99, 3063.99) == (3380.0, 3062.0)


def test_full_cell_inclusion_on_a_boundary_cutting_polygon():
    # 3 x 2 cells of 2 mm: x [0, 6), y [0, 4).
    grid = build_grid(0.0, 0.0, 6.0, 4.0, canvas_width_mm=6.0, canvas_height_mm=4.0)
    # Vertical strip that fully covers x [0, 3) and cuts the middle column [2, 4).
    dog = Polygon([(0.0, 0.0), (3.0, 0.0), (3.0, 4.0), (0.0, 4.0)])
    classified = classify_cells(grid, dog)
    dog_ids = set(classified.loc[classified["is_dog"], "grid_id"])
    bg_ids = set(classified.loc[~classified["is_dog"], "grid_id"])
    # Left column gx=0 ([0, 2)) is interior; middle gx=1 ([2, 4)) is cut; right gx=2 is outside.
    assert {f"cell_2mm_x000{g}_y000{y}" for g in (0, 1) for y in (0, 1)} <= dog_ids
    assert {f"cell_2mm_x0002_y000{y}" for y in (0, 1)} == bg_ids
    assert dog_ids.isdisjoint(bg_ids)
    assert dog_ids | bg_ids == set(classified["grid_id"])
    assert len(classified) == 6


def test_membership_is_a_partition_and_covers_is_double_the_grid():
    grid = build_grid(0.0, 0.0, 6.0, 4.0, canvas_width_mm=6.0, canvas_height_mm=4.0)
    dog = Polygon([(0.5, 0.5), (3.5, 0.5), (3.5, 3.5), (0.5, 3.5)])
    classified = classify_cells(grid, dog)
    members = membership_table(classified)
    assert list(members.columns) == ["region_id", "grid_id"]
    assert len(members) == 2 * len(classified)
    by = members.groupby("region_id")["grid_id"].apply(set)
    assert by["region_dog_roi"] == set(classified["grid_id"])
    assert by["region_dog"] == set(classified.loc[classified["is_dog"], "grid_id"])
    assert by["region_dog_background"] == set(classified.loc[~classified["is_dog"], "grid_id"])
    assert by["region_dog"].isdisjoint(by["region_dog_background"])
    assert by["region_dog"] | by["region_dog_background"] == by["region_dog_roi"]
    # A cell whose interior is only half covered still counts as Dog.
    assert classified.loc[classified["gx"] == 1, "is_dog"].all()


def test_region_records_have_ten_snake_case_keys_and_valid_wkt():
    grid = build_grid(0.0, 0.0, 6.0, 4.0, canvas_width_mm=6.0, canvas_height_mm=4.0)
    dog = as_valid_polygon([[0.0, 0.0], [3.0, 0.0], [3.0, 4.0], [0.0, 4.0]])
    classified = classify_cells(grid, dog)
    records = build_region_records(classified, dog, (0.0, 0.0, 6.0, 4.0))
    assert [r["name"] for r in records] == ["Dog_ROI", "Dog", "Dog_Background"]
    keys = (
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
    for rec in records:
        assert tuple(rec.keys()) == keys
        geom = wkt_loads(rec["polygon_wkt_mm"])
        assert geom.is_valid and not geom.is_empty
        assert rec["cell_count"] > 0
    assert records[0]["geometry_status"] == "final"
    assert records[1]["geometry_status"] == "final"
    assert records[2]["geometry_status"] == "final"
    assert records[0]["cell_count"] == len(classified)
    assert records[1]["cell_count"] + records[2]["cell_count"] == records[0]["cell_count"]
    assert records[1]["region_id"] == "region_dog"
    assert records[2]["region_id"] == "region_dog_background"
