import pytest

from night_watch_kg.schema import (EXPECTED_CONSTRAINTS, EXPECTED_RANGE_INDEXES,
                                   apply_schema, fetch_schema)

pytestmark = pytest.mark.neo4j


def test_schema_idempotent_and_exact(neo4j_driver):
    apply_schema(neo4j_driver)
    apply_schema(neo4j_driver)  # second run must not fail or duplicate
    schema = fetch_schema(neo4j_driver)
    assert schema["constraints"] == EXPECTED_CONSTRAINTS
    range_idx = {n: (l, p) for n, t, l, p, owner in schema["indexes"] if owner is None}
    assert range_idx == EXPECTED_RANGE_INDEXES
    backing = [i for i in schema["indexes"] if i[4] is not None]
    assert len(backing) == 5


def test_database_only_has_approved_labels(neo4j_driver):
    with neo4j_driver.session() as s:
        labels = {r["l"] for r in s.run("MATCH (n) RETURN DISTINCT labels(n)[0] AS l")}
    assert labels <= {"Painting", "Region", "Grid", "Event", "Measurement"}