"""4-connected Grid neighbours: pair rule, degree counts, and the saved Cypher checks."""
from __future__ import annotations

import pandas as pd
import pytest

from night_watch_kg import neighbours as N
from night_watch_kg import validate
from night_watch_kg.config import GRID_PARQUET, N_NEIGHBOUR_RELS, N_RELS_TOTAL


def test_constants_agree():
    assert N.N_NEIGHBOUR_RELS == N_NEIGHBOUR_RELS == 145_700 == 324 * 225 + 325 * 224
    assert N_RELS_TOTAL == 515_513 + 145_700 == 661_213
    assert N.N_DEGREE_2 == 4 and N.N_DEGREE_3 == 1092 and N.N_DEGREE_4 == 72_029
    assert N.VERSION == "grid-neighbours-v1" and N.CONNECTIVITY == 4


def test_tiny_grid_pairs_direction_seam_and_corridor():
    # Three cells in a row crossing the vertical seam: centres 3783, 3785, 3787 mm.
    # gx 1891, 1892, 1893; y fixed so not in the horizontal corridor.
    grid = pd.DataFrame({
        "grid_id": ["a", "b", "c"],
        "gx": [1891, 1892, 1893],
        "gy": [1600, 1600, 1600],
        "x_min_mm": [3782.0, 3784.0, 3786.0],
        "y_min_mm": [3200.0, 3200.0, 3200.0],
    })
    # neighbour_table asserts a filled 325 x 225 rectangle; use the helpers only.
    cx, cy = N._centres(grid)
    assert list(cx) == [3783.0, 3785.0, 3787.0]
    # a (3783) and b (3785) sit on opposite sides of 3785.0; b and c do not.
    assert bool(N.crosses_seam(cx[0], cy[0], cx[1], cy[1])) is True
    assert bool(N.crosses_seam(cx[1], cy[1], cx[2], cy[2])) is False
    # a and b are inside the 20 mm vertical corridor; a cell far from both seams is not.
    assert bool(N.in_corridor(cx[0], cy[0])) and bool(N.in_corridor(cx[1], cy[1]))
    assert not bool(N.in_corridor(0.0, 0.0))


def test_validate_cypher_has_neighbour_checks():
    checks = {n: e for n, e, _ in validate.parse_checks(validate.VALIDATE_CYPHER.read_text(encoding="utf-8"))}
    assert checks["rels_neighbour_of"] == 145_700
    assert checks["rels_total"] == 661_213
    assert checks["neighbour_self_loops"] == 0
    assert checks["neighbour_reverse_duplicates"] == 0
    assert checks["neighbour_not_4_adjacent"] == 0
    assert checks["neighbour_wrong_direction"] == 0
    assert checks["neighbour_crosses_seam"] == 550
    assert checks["neighbour_degree_counts"] == [[2, 4], [3, 1092], [4, 72029]]
    assert checks["neighbour_version"] == ["grid-neighbours-v1"]
    assert "NEIGHBOUR_OF" in {n: (e, q) for n, e, q in validate.parse_checks(
        validate.VALIDATE_CYPHER.read_text(encoding="utf-8"))}["rels_with_unexpected_type"][1]


@pytest.fixture(scope="module")
def table():
    if not GRID_PARQUET.exists():
        pytest.skip("processed grid table not present")
    grid = pd.read_parquet(GRID_PARQUET, columns=list(N.GRID_COLS))
    return grid, N.neighbour_table(grid)


def test_full_grid_has_the_expected_pairs(table):
    grid, tab = table
    assert len(tab) == 145_700
    assert set(tab["axis"]) <= {"x", "y"}
    assert int((tab["axis"] == "x").sum()) == 324 * 225
    assert int((tab["axis"] == "y").sum()) == 325 * 224
    assert tab["from_id"].ne(tab["to_id"]).all()
    assert not tab.duplicated(["from_id", "to_id"]).any()
    assert int(tab["crosses_seam"].sum()) == 550
    assert N.degree_counts(grid, tab) == {2: 4, 3: 1092, 4: 72_029}
    # stored direction: x pairs increase gx, y pairs increase gy
    ids = grid.set_index("grid_id")
    x = tab[tab.axis == "x"]
    assert (ids.loc[x.to_id, "gx"].to_numpy() == ids.loc[x.from_id, "gx"].to_numpy() + 1).all()
    assert (ids.loc[x.to_id, "gy"].to_numpy() == ids.loc[x.from_id, "gy"].to_numpy()).all()
    y = tab[tab.axis == "y"]
    assert (ids.loc[y.to_id, "gy"].to_numpy() == ids.loc[y.from_id, "gy"].to_numpy() + 1).all()
    assert (ids.loc[y.to_id, "gx"].to_numpy() == ids.loc[y.from_id, "gx"].to_numpy()).all()
