"""Live post-load checks (need the local Neo4j loaded by `python -m night_watch_kg.load`)."""
import pytest

from night_watch_kg import load, validate
from night_watch_kg.config import (GRID_PARQUET, REGION_CELLS_PARQUET, REGIONS_JSON, SUBREGION_COVERS_PARQUET,
                                   SUBREGIONS_JSON)
from night_watch_kg.load import EXPECTED_NODES, EXPECTED_RELS, STATS_DIR, TECHNIQUES, count_graph

pytestmark = pytest.mark.neo4j


@pytest.fixture(scope="module")
def loaded(neo4j_driver):
    counts = count_graph(neo4j_driver)
    if counts["total_nodes"] == 0:
        pytest.skip("graph not loaded yet (run python -m night_watch_kg.load)")
    return counts


def _require_processed_data():
    """validate() and load_all() read the git-ignored data/processed tables; skip when they are absent."""
    needed = [REGIONS_JSON, SUBREGIONS_JSON, GRID_PARQUET, REGION_CELLS_PARQUET, SUBREGION_COVERS_PARQUET]
    needed += [STATS_DIR / fname for _, fname in TECHNIQUES.values()]
    if not all(p.exists() for p in needed):
        pytest.skip("processed data tables not on disk (data/ is not part of the repository)")


def test_exact_node_counts(loaded):
    assert loaded["nodes"] == EXPECTED_NODES
    assert loaded["total_nodes"] == 292_520


def test_exact_relationship_counts(loaded):
    assert loaded["rels"] == EXPECTED_RELS
    assert loaded["total_rels"] == 661_213


def test_full_validation_suite_passes(neo4j_driver, loaded):
    _require_processed_data()
    results = validate.validate(neo4j_driver)
    failed = [r for r in results if not r["ok"]]
    assert not failed, failed
    names = {r["name"] for r in results}
    assert {"property_keys_with_uppercase", "measurements_with_staging_dataset_id",
            "value_crosscheck_maxrf", "value_crosscheck_risswir", "value_crosscheck_viscol"} <= names


def test_partial_reload_is_idempotent(neo4j_driver, loaded):
    _require_processed_data()
    before = count_graph(neo4j_driver)
    after = load.load_all(neo4j_driver, log=lambda *_: None, limit=3000)
    assert after["nodes"] == before["nodes"] and after["rels"] == before["rels"]
    assert after["total_nodes"] == 292_520 and after["total_rels"] == 661_213