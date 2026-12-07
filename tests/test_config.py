import pytest

from night_watch_kg.config import load_neo4j_settings


def test_missing_env_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    with pytest.raises(RuntimeError):
        load_neo4j_settings(tmp_path / "nope.env")


def test_placeholder_rejected(tmp_path, monkeypatch):
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    f = tmp_path / ".env"
    f.write_text("NEO4J_PASSWORD=change-me-local-only\n")
    with pytest.raises(RuntimeError):
        load_neo4j_settings(f)


def test_loads_values_and_hides_password(tmp_path, monkeypatch):
    for k in ("NEO4J_PASSWORD", "NEO4J_URI", "NEO4J_USER"):
        monkeypatch.delenv(k, raising=False)
    f = tmp_path / ".env"
    f.write_text("NEO4J_PASSWORD=unit-test-secret\n")
    s = load_neo4j_settings(f)
    assert s.user == "neo4j" and s.uri == "bolt://127.0.0.1:7687"
    assert "unit-test-secret" not in repr(s)