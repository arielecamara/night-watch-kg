from night_watch_kg.schema import (EXPECTED_CONSTRAINTS, EXPECTED_RANGE_INDEXES,
                                   parse_statements, read_statements)


def test_ten_statements_all_idempotent():
    stmts = read_statements()
    assert len(stmts) == 10
    assert all("IF NOT EXISTS" in s for s in stmts)


def test_five_constraints_and_five_indexes():
    stmts = read_statements()
    cons = [s for s in stmts if s.startswith("CREATE CONSTRAINT")]
    idx = [s for s in stmts if s.startswith("CREATE INDEX")]
    assert len(cons) == 5 and len(idx) == 5
    assert all("IS UNIQUE" in s for s in cons)


def test_expected_names_present():
    text = " ".join(read_statements())
    for name in list(EXPECTED_CONSTRAINTS) + list(EXPECTED_RANGE_INDEXES):
        assert name in text


def test_parse_drops_comments():
    assert parse_statements("// c\nRETURN 1;\n\n// d\nRETURN 2;") == ["RETURN 1", "RETURN 2"]