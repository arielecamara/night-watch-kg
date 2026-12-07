"""M1: apply and verify the approved Neo4j schema (idempotent)."""
from __future__ import annotations

from pathlib import Path

from neo4j import GraphDatabase

from .config import CONSTRAINTS_FILE, Neo4jSettings, load_neo4j_settings

EXPECTED_CONSTRAINTS = {
    "painting_id_unique": ("Painting", ["painting_id"]),
    "region_id_unique": ("Region", ["region_id"]),
    "grid_id_unique": ("Grid", ["grid_id"]),
    "event_id_unique": ("Event", ["event_id"]),
    "meas_id_unique": ("Measurement", ["measurement_id"]),
}
EXPECTED_RANGE_INDEXES = {
    "region_name": ("Region", ["name"]),
    "event_technique": ("Event", ["technique_code"]),
    "grid_position": ("Grid", ["gx", "gy"]),
    "meas_technique": ("Measurement", ["technique_code"]),
    "meas_grid": ("Measurement", ["grid_id"]),
}


def parse_statements(text: str) -> list[str]:
    """Split a .cypher file into statements, dropping // comments and blanks."""
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def read_statements(path: Path = CONSTRAINTS_FILE) -> list[str]:
    return parse_statements(path.read_text(encoding="utf-8"))


def apply_schema(driver, statements: list[str] | None = None) -> int:
    stmts = statements if statements is not None else read_statements()
    with driver.session() as session:
        for stmt in stmts:
            session.run(stmt).consume()
    return len(stmts)


def fetch_schema(driver) -> dict:
    """Return constraints and indexes as {name: (label, [props])} plus index types."""
    with driver.session() as session:
        cons = {r["name"]: (r["labelsOrTypes"][0], list(r["properties"]))
                for r in session.run("SHOW CONSTRAINTS")}
        idx = [(r["name"], r["type"], r["labelsOrTypes"][0], list(r["properties"]), r["owningConstraint"])
               for r in session.run("SHOW INDEXES") if r["type"] != "LOOKUP"]
    return {"constraints": cons, "indexes": idx}


def main() -> None:
    settings: Neo4jSettings = load_neo4j_settings()
    with GraphDatabase.driver(settings.uri, auth=(settings.user, settings.password)) as driver:
        driver.verify_connectivity()
        n = apply_schema(driver)
        schema = fetch_schema(driver)
    print(f"Applied {n} statements; constraints={len(schema['constraints'])}; "
          f"indexes={len(schema['indexes'])}")


if __name__ == "__main__":
    main()