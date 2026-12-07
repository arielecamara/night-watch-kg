"""Region hierarchy (Option A): tree of CONTAINS edges, leaf-only COVERS membership."""
import json

import pandas as pd
import pytest

from night_watch_kg import hierarchy as h
from night_watch_kg.config import (REGION_CELLS_PARQUET, REGIONS_JSON, SUBREGION_COVERS_PARQUET,
                                   SUBREGIONS_JSON)

EXPECTED_PARENTS = {
    "region_dog_roi": None,
    "region_dog": "region_dog_roi", "region_dog_background": "region_dog_roi",
    "region_dog_head": "region_dog", "region_dog_collar": "region_dog", "region_dog_body": "region_dog",
    "region_dog_front_right_leg": "region_dog", "region_dog_front_left_leg": "region_dog",
    "region_dog_hind_right_leg": "region_dog", "region_dog_hind_left_leg": "region_dog",
    "region_dog_head_upper": "region_dog_head", "region_dog_head_lower": "region_dog_head",
    "region_dog_body_upper": "region_dog_body", "region_dog_body_lower": "region_dog_body",
    "region_dog_top_of_skull": "region_dog_head", "region_dog_top_of_back": "region_dog_body",
}
EXPECTED_LEAVES = {
    "region_dog_background", "region_dog_collar", "region_dog_front_right_leg", "region_dog_front_left_leg",
    "region_dog_hind_right_leg", "region_dog_hind_left_leg",
    "region_dog_head_upper", "region_dog_head_lower", "region_dog_body_upper", "region_dog_body_lower",
}


def _regions():
    if not (REGIONS_JSON.exists() and SUBREGIONS_JSON.exists()):
        pytest.skip("region catalogs not on disk")
    return (json.loads(REGIONS_JSON.read_text(encoding="utf-8"))["regions"]
            + json.loads(SUBREGIONS_JSON.read_text(encoding="utf-8"))["regions"])


def _cells():
    if not (REGION_CELLS_PARQUET.exists() and SUBREGION_COVERS_PARQUET.exists()):
        pytest.skip("membership tables not on disk")
    return pd.concat([pd.read_parquet(REGION_CELLS_PARQUET), pd.read_parquet(SUBREGION_COVERS_PARQUET)],
                     ignore_index=True)


# ---- static checks on the catalogs (no database) ------------------------------------------------
def test_parents_follow_the_approved_hierarchy():
    assert h.build_parents(_regions()) == EXPECTED_PARENTS


def test_painting_contains_only_dog_roi_and_edges_form_a_tree():
    parents = h.build_parents(_regions())
    edges = h.contains_edges(parents)
    assert h.ROOT_REGION_ID == "region_dog_roi" and parents[h.ROOT_REGION_ID] is None
    assert len(edges) == 15 and len({e["child"] for e in edges}) == 15  # one parent per region, root has none
    assert h.ROOT_REGION_ID not in {e["child"] for e in edges}


def test_leaves_and_bands():
    regions = _regions()
    parents = h.build_parents(regions)
    assert h.leaf_ids(regions, parents) == EXPECTED_LEAVES
    assert h.band_ids(regions) == {"region_dog_top_of_skull", "region_dog_top_of_back"}
    assert not h.band_ids(regions) & h.leaf_ids(regions, parents)


def test_leaves_partition_the_cells_exactly():
    regions, cells = _regions(), _cells()
    parents = h.build_parents(regions)
    info = h.check_cell_hierarchy(cells, regions, parents, 73_125)
    assert info["n_cells"] == 73_125 and info["n_leaves"] == 10
    covers = h.covers_rows(cells, regions, parents)
    assert len(covers) == 73_125 + 3_619
    main = covers[~covers["region_id"].isin(h.band_ids(regions))]
    assert main["grid_id"].is_unique and len(main) == 73_125
    # a band is a subset of its parent's cells (it overlaps that parent's halves)
    by_region = {rid: set(g["grid_id"]) for rid, g in cells.groupby("region_id")}
    for b in h.band_ids(regions):
        assert by_region[b] <= by_region[parents[b]]


def test_check_cell_hierarchy_stops_on_an_overlap_or_a_gap():
    regions = [{"region_id": "region_dog_roi"}, {"region_id": "region_dog"}, {"region_id": "region_dog_background"}]
    parents = h.build_parents(regions)
    ok = pd.DataFrame({"region_id": ["region_dog_roi"] * 3 + ["region_dog"] * 2 + ["region_dog_background"],
                       "grid_id": ["a", "b", "c", "a", "b", "c"]})
    assert h.check_cell_hierarchy(ok, regions, parents, 3)["n_leaves"] == 2
    overlap = pd.concat([ok, pd.DataFrame({"region_id": ["region_dog_background"], "grid_id": ["a"]})])
    with pytest.raises(RuntimeError):
        h.check_cell_hierarchy(overlap, regions, parents, 3)
    with pytest.raises(RuntimeError):
        h.check_cell_hierarchy(ok.iloc[:-1], regions, parents, 3)  # cell c is in no leaf


def test_build_parents_refuses_to_guess():
    base = [{"region_id": "region_dog_roi"}, {"region_id": "region_dog"}]
    with pytest.raises(ValueError):  # a non-base, non-partition region without a parent
        h.build_parents(base + [{"region_id": "x", "region_group": "half"}])
    with pytest.raises(ValueError):  # a parent that is not in the catalog
        h.build_parents(base + [{"region_id": "x", "region_group": "half", "parent_region_id": "nope"}])
    with pytest.raises(ValueError):  # a cycle
        h.build_parents(base + [{"region_id": "x", "region_group": "half", "parent_region_id": "y"},
                                {"region_id": "y", "region_group": "half", "parent_region_id": "x"}])


# ---- live graph ----------------------------------------------------------------------------------
@pytest.mark.neo4j
def test_graph_one_covers_per_cell_from_a_main_leaf(neo4j_driver):
    with neo4j_driver.session() as s:
        total = s.run("MATCH (g:Grid) RETURN count(g) AS v").single()["v"]
        bad = s.run("MATCH (g:Grid) OPTIONAL MATCH (l:Region)-[:COVERS]->(g) "
                    "WHERE coalesce(l.region_group, '') <> 'band_secondary' "
                    "WITH g, count(l) AS n WHERE n <> 1 RETURN count(g) AS v").single()["v"]
        non_leaf = s.run("MATCH (r:Region)-[:COVERS]->(:Grid) "
                         "WHERE coalesce(r.region_group, '') <> 'band_secondary' "
                         "AND EXISTS { (r)-[:CONTAINS]->(c:Region) WHERE coalesce(c.region_group, '') <> 'band_secondary' } "
                         "RETURN count(DISTINCT r) AS v").single()["v"]
        leaves = {r["id"] for r in s.run("MATCH (r:Region)-[:COVERS]->(:Grid) "
                                         "WHERE coalesce(r.region_group, '') <> 'band_secondary' "
                                         "RETURN DISTINCT r.region_id AS id")}
    assert total == 73_125 and bad == 0 and non_leaf == 0
    assert leaves == EXPECTED_LEAVES


@pytest.mark.neo4j
def test_graph_painting_contains_only_dog_roi(neo4j_driver):
    with neo4j_driver.session() as s:
        ids = [r["id"] for r in s.run("MATCH (:Painting)-[:CONTAINS]->(r:Region) RETURN r.region_id AS id")]
        parent_of = {r["c"]: r["p"] for r in s.run(
            "MATCH (p:Region)-[:CONTAINS]->(c:Region) RETURN c.region_id AS c, p.region_id AS p")}
    assert ids == ["region_dog_roi"]
    assert parent_of == {k: v for k, v in EXPECTED_PARENTS.items() if v is not None}


@pytest.mark.neo4j
def test_graph_hierarchy_has_no_cycles_and_bands_keep_their_cells(neo4j_driver):
    with neo4j_driver.session() as s:
        cycles = s.run("MATCH (r:Region)-[:CONTAINS*1..]->(r) RETURN count(r) AS v").single()["v"]
        bands = {r["id"]: r["n"] for r in s.run(
            "MATCH (r:Region {region_group: 'band_secondary'})-[c:COVERS]->(:Grid) "
            "RETURN r.region_id AS id, count(c) AS n")}
    assert cycles == 0
    assert bands == {"region_dog_top_of_skull": 1_195, "region_dog_top_of_back": 2_424}


@pytest.mark.neo4j
def test_walk_down_the_dog_gives_the_same_cells_as_before(neo4j_driver):
    with neo4j_driver.session() as s:
        n = s.run("MATCH (:Region {region_id: 'region_dog'})-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) "
                  "WHERE coalesce(l.region_group, '') <> 'band_secondary' RETURN count(g) AS v").single()["v"]
        both = s.run("MATCH (:Region {region_id: 'region_dog_roi'})-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) "
                     "WHERE coalesce(l.region_group, '') <> 'band_secondary' RETURN count(g) AS v").single()["v"]
    assert n == 31_575 and both == 73_125
