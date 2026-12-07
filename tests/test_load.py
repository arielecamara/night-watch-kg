import json
from pathlib import Path

import pandas as pd
import pytest

from night_watch_kg import load, validate
from night_watch_kg.load import (EVENT_STATIC, EXPECTED_NODES, EXPECTED_RELS, df_records,
                                 maxrf_map_lists, measurement_columns, parse_readme)
from night_watch_kg.stats import EXPECTED_STAT_KEYS


def test_expected_totals():
    from night_watch_kg.config import (COVERS_N_ROWS_TOTAL, N_COVERS_RELS, N_NODES_TOTAL, N_REGION_NODES,
                                       N_RELS_TOTAL)
    assert EXPECTED_NODES["Region"] == N_REGION_NODES == 16
    # Membership tables keep 205,505 rows; the graph stores only leaf + secondary-band COVERS (Option A).
    assert COVERS_N_ROWS_TOTAL == 205_505
    assert EXPECTED_RELS["COVERS"] == N_COVERS_RELS == 73_125 + 3_619 == 76_744
    assert EXPECTED_RELS["CONTAINS"] == 16
    assert sum(EXPECTED_NODES.values()) == N_NODES_TOTAL == 292_520
    assert EXPECTED_RELS["NEIGHBOUR_OF"] == 145_700
    assert sum(EXPECTED_RELS.values()) == N_RELS_TOTAL == 661_213


def test_measurement_columns_exclude_staging_dataset_id():
    for code, n in EXPECTED_STAT_KEYS.items():
        cols = measurement_columns(code)
        assert cols[:3] == ["measurement_id", "technique_code", "grid_id"]
        assert "dataset_id" not in cols
        assert len(cols) == 3 + n == len(set(cols))
    assert sum(EXPECTED_STAT_KEYS.values()) == 231


def test_df_records_native_python_types():
    df = pd.DataFrame({"a": pd.array([1, 2], dtype="int32"), "b": [0.5, 1.5], "c": ["x", "y"],
                       "d": [True, False]})
    rows = df_records(df, ["a", "b", "c", "d"])
    assert rows[0] == {"a": 1, "b": 0.5, "c": "x", "d": True}
    assert type(rows[0]["a"]) is int and type(rows[0]["b"]) is float and type(rows[0]["d"]) is bool


def test_parse_readme_authors_and_dates(tmp_path):
    f = tmp_path / "README.txt"
    f.write_text("Name: Dr. Author One \nName: Author Two\nDate research: <29-05-2020> - <23-06-2020>\n"
                 "Name: Author Three\n", encoding="utf-8")
    info = parse_readme(f)
    assert info == {"authors": ["Author One", "Author Two"], "date_start": "2020-05-29",
                    "date_end": "2020-06-23"}
    f.write_text("Name: A B\nDate research: 2019-07-08 - 2019-10-31\n", encoding="utf-8")
    assert parse_readme(f)["date_end"] == "2019-10-31"


def test_maxrf_map_lists_from_filenames():
    names = ["SK-C-5_MAXRF_GLUED_500um_35ms_FeK_levels0-100_20251121.png",
             "SK-C-5_MAXRF_GLUED_500um_35ms_PbL_20250818.png",
             "SK-C-5_MAXRF_GLUED_500um_35ms_ySiK_20250818.png",
             "SK-C-5_MAXRF_Scanplan_20191031.png"]
    lists = maxrf_map_lists([Path(n) for n in names])
    assert lists == {"stretched_maps": ["fe_k"], "unstretched_maps": ["pb_l"], "quality_maps": ["y_si_k"],
                     "levels_ranges": ["fe_k:0-100"]}


def test_event_static_aat_uris_and_ids():
    uris = {e["aat_uri"] for e in EVENT_STATIC.values()}
    assert uris == {"http://vocab.getty.edu/aat/300438508", "http://vocab.getty.edu/aat/300438632",
                    "http://vocab.getty.edu/aat/300134530"}
    assert {e["event_id"] for e in EVENT_STATIC.values()} == {
        "event_maxrf_MAB9PV", "event_risswir_Y0FDLX", "event_viscol_PJEZO"}


def test_validate_cypher_parses_and_covers_approved_counts():
    checks = validate.parse_checks(validate.VALIDATE_CYPHER.read_text(encoding="utf-8"))
    by_name = {n: (e, q) for n, e, q in checks}
    assert len(by_name) == len(checks) >= 27
    assert by_name["nodes_total"][0] == 292_520 and by_name["rels_total"][0] == 661_213
    assert by_name["rels_neighbour_of"][0] == 145_700
    assert by_name["rels_covers"][0] == 76_744
    assert by_name["cells_without_exactly_one_main_leaf"][0] == 0
    assert "painting_contains_only_dog_roi" in by_name and "region_hierarchy_cycles" in by_name
    assert by_name["nodes_region"][0] == 16
    assert "dog_cells_without_exactly_one_partition" in by_name
    assert "search_area_regions" in by_name
    for _, _, q in checks:
        assert ";" not in q and "RETURN" in q


def test_same_helper():
    assert validate._same(1.0151, 1.015) is False
    assert validate._same([["a", [1, None]]], [["a", [1, None]]])