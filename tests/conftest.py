import pytest
from neo4j import GraphDatabase

from night_watch_kg.config import load_neo4j_settings


@pytest.fixture(scope="session")
def neo4j_driver():
    try:
        s = load_neo4j_settings()
        driver = GraphDatabase.driver(s.uri, auth=(s.user, s.password))
        driver.verify_connectivity()
    except Exception as exc:  # unreachable DB or missing .env -> skip
        pytest.skip(f"Neo4j not reachable: {type(exc).__name__}")
    yield driver
    driver.close()