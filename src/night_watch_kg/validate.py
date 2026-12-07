"""M5: post-load Neo4j validation (exact counts, link structure, key audit, value cross-check).

Queries live in cypher/validate.cypher (one `// check: <name> | expect: <JSON>` header per query).
Run: python -m night_watch_kg.validate   (writes data/processed/validation/post_load_report.md)
"""
from __future__ import annotations

import json
import random
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from neo4j import GraphDatabase

from .config import (CYPHER_DIR, DATA_PROCESSED_DIR, DOG_BACKGROUND_N_CELLS, DOG_N_CELLS, DOG_ROI_N_CELLS,
                     SUBREGION_EXPECTED_COUNTS, load_neo4j_settings)
from .load import STATS_DIR, TECHNIQUES, measurement_columns
from .stats import EXPECTED_STAT_KEYS

VALIDATE_CYPHER = CYPHER_DIR / "validate.cypher"
REPORT_MD = DATA_PROCESSED_DIR / "validation" / "post_load_report.md"
SAMPLE_CELLS = 300
SEED = 20261203
TOL = 1e-6
_HEADER = re.compile(r"^// check: (\w+) \| expect: (.+)$")


def parse_checks(text: str) -> list[tuple[str, object, str]]:
    """[(name, expected, cypher)] from validate.cypher."""
    checks, name, expected, buf = [], None, None, []
    for line in text.splitlines():
        m = _HEADER.match(line)
        if m:
            name, expected, buf = m.group(1), json.loads(m.group(2)), []
        elif name and line.strip() and not line.startswith("//"):
            buf.append(line)
            if line.rstrip().endswith(";"):
                checks.append((name, expected, "\n".join(buf).rstrip().rstrip(";")))
                name, buf = None, []
    return checks


def _same(actual, expected) -> bool:
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(_same(a, e) for a, e in zip(actual, expected))
    if isinstance(expected, float) and isinstance(actual, (int, float)):
        return abs(actual - expected) < 1e-9
    return actual == expected


def run_cypher_checks(session) -> list[dict]:
    out = []
    for name, expected, query in parse_checks(VALIDATE_CYPHER.read_text(encoding="utf-8")):
        actual = session.run(query).single()["v"]
        out.append({"name": name, "expected": expected, "actual": actual, "ok": _same(actual, expected)})
    return out


def check_measurement_keys(session) -> list[dict]:
    """Every Measurement carries exactly the approved keys (dataset_id never stored)."""
    out = []
    for code in TECHNIQUES:
        expected = measurement_columns(code)
        assert len(expected) == 3 + EXPECTED_STAT_KEYS[code]
        bad = session.run(
            "MATCH (m:Measurement {technique_code: $c}) WHERE size(keys(m)) <> $n "
            "OR NOT all(k IN $keys WHERE m[k] IS NOT NULL) RETURN count(m) AS v",
            c=code, n=len(expected), keys=expected).single()["v"]
        out.append({"name": f"measurement_key_set_{code.lower()}", "expected": 0, "actual": bad,
                    "ok": bad == 0, "detail": f"{len(expected)} keys = 3 + {EXPECTED_STAT_KEYS[code]}"})
    return out


def check_event_properties(session) -> list[dict]:
    rows = {r["code"]: r["e"] for r in session.run("MATCH (e:Event) RETURN e.technique_code AS code, e")}
    out = []
    def add(name, ok, detail=""):
        out.append({"name": name, "expected": True, "actual": bool(ok), "ok": bool(ok), "detail": detail})
    required = ["event_id", "name", "technique", "technique_code", "aat_uri", "aat_label", "dataset_id",
                "dataset_url", "source_pixel_size_mm", "source_files", "source_file_count", "value_scale",
                "registration_qc_status", "registration_transform_type"]
    for code, e in rows.items():
        add(f"event_required_keys_{code.lower()}", all(e.get(k) is not None for k in required))
        add(f"event_source_file_count_{code.lower()}", e["source_file_count"] == len(e["source_files"]),
            f"{e['source_file_count']}")
    mx = rows["MAXRF"]
    add("event_maxrf_map_lists", (len(mx["stretched_maps"]), len(mx["unstretched_maps"]),
                                 len(mx["quality_maps"]), len(mx["levels_ranges"])) == (16, 12, 3, 16)
        and mx["source_file_count"] == 31, "16 / 12 / 3 maps, 16 levels, 31 files")
    add("event_maxrf_dates", mx["date_start"].to_native() == date(2019, 7, 8)
        and mx["date_end"].to_native() == date(2019, 10, 31))
    ris = rows["RISSWIR"]
    add("event_risswir_channels", ris["channel_wavelengths_nm"] == [1603, 1201, 1040, 2100, 1501, 1099]
        and ris["source_file_count"] == 2)
    add("event_viscol_source", rows["VISCOL"]["source_file_count"] == 1)
    add("event_authors_present", len(mx["authors"]) > 0 and len(ris["authors"]) > 0 and "authors" not in rows["VISCOL"])
    add("event_risswir_registration", ris["registration_transform_type"] == "tps"
        and ris["registration_qc_status"] == "provisional" and abs(ris["registration_rmse_mm"] - 1.015) < 5e-4
        and len(ris["registration_matrix"]) == 9, f"rmse {ris['registration_rmse_mm']:.3f} mm")
    vis = rows["VISCOL"]
    add("event_viscol_registration", vis["registration_transform_type"] == "tps"
        and vis["registration_qc_status"] == "pass" and abs(vis["registration_rmse_mm"] - 1.301) < 5e-4
        and len(vis["registration_matrix"]) == 9, f"rmse {vis['registration_rmse_mm']:.3f} mm")
    add("event_maxrf_registration", mx["registration_qc_status"] == "reference"
        and mx["registration_transform_type"] == "reference")
    return out


BASE_REGION_COUNTS = {"Dog_ROI": DOG_ROI_N_CELLS, "Dog": DOG_N_CELLS, "Dog_Background": DOG_BACKGROUND_N_CELLS}
EXPECTED_REGION_COUNTS = dict(BASE_REGION_COUNTS)
EXPECTED_REGION_COUNTS.update({
    "Head": SUBREGION_EXPECTED_COUNTS["region_dog_head"],
    "Collar": SUBREGION_EXPECTED_COUNTS["region_dog_collar"],
    "Front leg right": SUBREGION_EXPECTED_COUNTS["region_dog_front_right_leg"],
    "Front leg left": SUBREGION_EXPECTED_COUNTS["region_dog_front_left_leg"],
    "Hind leg right": SUBREGION_EXPECTED_COUNTS["region_dog_hind_right_leg"],
    "Hind leg left": SUBREGION_EXPECTED_COUNTS["region_dog_hind_left_leg"],
    "Body": SUBREGION_EXPECTED_COUNTS["region_dog_body"],
    "Head (upper half)": SUBREGION_EXPECTED_COUNTS["region_dog_head_upper"],
    "Head (lower half)": SUBREGION_EXPECTED_COUNTS["region_dog_head_lower"],
    "Body (upper half)": SUBREGION_EXPECTED_COUNTS["region_dog_body_upper"],
    "Body (lower half)": SUBREGION_EXPECTED_COUNTS["region_dog_body_lower"],
    "Top of skull": SUBREGION_EXPECTED_COUNTS["region_dog_top_of_skull"],
    "Top of back": SUBREGION_EXPECTED_COUNTS["region_dog_top_of_back"],
})
CORE_REGION_KEYS = {"region_id", "name", "description", "cell_count", "geometry_status",
                    "x_min_mm", "y_min_mm", "x_max_mm", "y_max_mm", "polygon_wkt_mm"}
EXTRA_REGION_KEYS = {"region_group", "parent_region_id", "convention_note", "leg_side_convention", "y_split_mm",
                     "distance_outline_version", "distance_outline_wkt_sha256"}  # last two: region_dog only


def check_painting_and_regions(session) -> list[dict]:
    p = session.run("MATCH (p:Painting) RETURN p").single()["p"]
    from .neighbours import VERSION as NEIGHBOUR_VERSION
    from . import museum_record
    exp = {"painting_id": "SK-C-5", "title": "The Night Watch", "crs_name": "NW-CRS-v1",
           "crs_width_mm": 4563.0, "crs_height_mm": 3821.5,
           "aat_uri": "http://vocab.getty.edu/aat/300033618", "aat_label": "paintings (visual works)",
           "neighbour_version": NEIGHBOUR_VERSION,
           **museum_record.PAINTING_MUSEUM_PROPERTIES}
    regs = {r["n"]: r["c"] for r in session.run("MATCH (r:Region) RETURN r.name AS n, r.cell_count AS c")}
    keys = [sorted(r["k"]) for r in session.run("MATCH (r:Region) RETURN keys(r) AS k")]
    return [
        {"name": "painting_properties", "expected": True, "actual": dict(p) == exp, "ok": dict(p) == exp},
        {"name": "region_cell_counts", "expected": True,
         "actual": regs == EXPECTED_REGION_COUNTS,
         "ok": regs == EXPECTED_REGION_COUNTS, "detail": str(regs)},
        {"name": "region_key_count_10", "expected": True,
         "actual": all(CORE_REGION_KEYS <= set(k) and set(k) <= CORE_REGION_KEYS | EXTRA_REGION_KEYS
                       and all(x == x.lower() for x in k) for k in keys),
         "ok": all(CORE_REGION_KEYS <= set(k) and set(k) <= CORE_REGION_KEYS | EXTRA_REGION_KEYS
                   and all(x == x.lower() for x in k) for k in keys)},
    ]


def sample_value_crosscheck(session, n_cells: int = SAMPLE_CELLS, seed: int = SEED) -> list[dict]:
    """Random cells: every Neo4j Measurement value equals the M4 Parquet value to 1e-6."""
    out = []
    for code, (dataset_id, fname) in TECHNIQUES.items():
        df = pd.read_parquet(STATS_DIR / fname)
        cols = measurement_columns(code)
        pick = random.Random(seed).sample(range(len(df)), n_cells)
        sub = df.iloc[pick]
        recs = session.run("MATCH (m:Measurement) WHERE m.measurement_id IN $ids RETURN m",
                           ids=sub["measurement_id"].tolist())
        got = {r["m"]["measurement_id"]: dict(r["m"]) for r in recs}
        worst, missing, n_vals = 0.0, 0, 0
        for _, row in sub.iterrows():
            node = got.get(row["measurement_id"])
            if node is None:
                missing += 1
                continue
            for c in cols:
                v = row[c]
                if isinstance(v, str):
                    if node[c] != v:
                        worst = float("inf")
                else:
                    worst = max(worst, abs(float(node[c]) - float(v)))
                n_vals += 1
        ok = missing == 0 and worst <= TOL
        out.append({"name": f"value_crosscheck_{code.lower()}", "expected": f"max abs diff <= {TOL}",
                    "actual": f"{worst:.2e} over {n_vals} values ({n_cells} cells)", "ok": ok})
    return out


def check_border_distance(session) -> list[dict]:
    """Every Grid distance equals a fresh recomputation from the current Dog outline (1e-9 mm)."""
    from .border_distance import PROPERTY, distance_table, dog_outline
    from .config import GRID_PARQUET
    poly, version, sha = dog_outline()
    exp = distance_table(pd.read_parquet(GRID_PARQUET, columns=["grid_id", "x_min_mm", "y_min_mm"]), poly)
    got = pd.DataFrame([r.data() for r in session.run(
        "MATCH (g:Grid) RETURN g.grid_id AS grid_id, g." + PROPERTY + " AS d")])
    m = exp.merge(got, on="grid_id", how="outer", validate="1:1")
    diff = (m[PROPERTY] - m["d"]).abs()
    worst = float(diff.max()) if diff.notna().all() else float("inf")
    reg = session.run("MATCH (r:Region {region_id: 'region_dog'}) RETURN r.distance_outline_version AS v, "
                      "r.distance_outline_wkt_sha256 AS s").single()
    ok_v = reg["v"] == version and reg["s"] == sha
    return [{"name": "border_distance_recomputed", "expected": "max abs diff <= 1e-9 over 73125 cells",
             "actual": f"{worst:.2e} over {int(diff.notna().sum())} cells", "ok": worst <= 1e-9 and len(m) == 73_125},
            {"name": "border_distance_outline_sha256", "expected": f"{version} / {sha[:12]}",
             "actual": f"{reg['v']} / {str(reg['s'])[:12]}", "ok": ok_v}]



def check_neighbours(session) -> list[dict]:
    """Every NEIGHBOUR_OF relationship equals a fresh recomputation from the grid table."""
    from .neighbours import (GRID_COLS, N_DEGREE_2, N_DEGREE_3, N_DEGREE_4, N_NEIGHBOUR_RELS,
                             VERSION, degree_counts, neighbour_table)
    from .config import GRID_PARQUET
    exp = neighbour_table(pd.read_parquet(GRID_PARQUET, columns=list(GRID_COLS)))
    got = pd.DataFrame([r.data() for r in session.run(
        "MATCH (a:Grid)-[r:NEIGHBOUR_OF]->(b:Grid) "
        "RETURN a.grid_id AS from_id, b.grid_id AS to_id, r.axis AS axis, "
        "r.crosses_seam AS crosses_seam, r.in_corridor_any AS in_corridor_any")])
    m = exp.merge(got, on=["from_id", "to_id"], how="outer", suffixes=("_exp", "_got"), indicator=True)
    n_only = int((m["_merge"] != "both").sum())
    same = (n_only == 0 and len(got) == N_NEIGHBOUR_RELS
            and bool((m["axis_exp"] == m["axis_got"]).all())
            and bool((m["crosses_seam_exp"] == m["crosses_seam_got"]).all())
            and bool((m["in_corridor_any_exp"] == m["in_corridor_any_got"]).all()))
    deg = degree_counts(pd.read_parquet(GRID_PARQUET, columns=list(GRID_COLS)), exp)
    version = session.run("MATCH (p:Painting) RETURN p.neighbour_version AS v").single()["v"]
    return [
        {"name": "neighbours_recomputed", "expected": f"{N_NEIGHBOUR_RELS} pairs, properties equal",
         "actual": f"{len(got)} graph rows, {n_only} mismatched pairs, same={same}", "ok": same},
        {"name": "neighbours_crosses_seam", "expected": int(exp["crosses_seam"].sum()),
         "actual": int(got["crosses_seam"].sum()) if len(got) else 0,
         "ok": len(got) > 0 and int(got["crosses_seam"].sum()) == int(exp["crosses_seam"].sum())},
        {"name": "neighbours_degree_counts", "expected": {2: N_DEGREE_2, 3: N_DEGREE_3, 4: N_DEGREE_4},
         "actual": deg, "ok": deg == {2: N_DEGREE_2, 3: N_DEGREE_3, 4: N_DEGREE_4}},
        {"name": "neighbours_version", "expected": VERSION, "actual": version, "ok": version == VERSION},
    ]


def validate(driver) -> list[dict]:

    with driver.session() as s:
        results = run_cypher_checks(s)
        results += check_painting_and_regions(s)
        results += check_event_properties(s)
        results += check_measurement_keys(s)
        results += sample_value_crosscheck(s)
        results += check_border_distance(s)
        results += check_neighbours(s)
    return results


def write_report(results: list[dict], path: Path = REPORT_MD, extra: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_ok = sum(r["ok"] for r in results)
    lines = ["# Post-load validation report (M5)", "",
             f"**Result: {n_ok}/{len(results)} checks passed.**", "", extra, "",
             "| Check | Expected | Actual | Status |", "|---|---|---|---|"]
    for r in results:
        detail = f" ({r['detail']})" if r.get("detail") else ""
        lines.append(f"| `{r['name']}` | `{r['expected']}` | `{r['actual']}`{detail} | "
                     f"{'PASS' if r['ok'] else 'FAIL'} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    settings = load_neo4j_settings()
    with GraphDatabase.driver(settings.uri, auth=(settings.user, settings.password)) as driver:
        driver.verify_connectivity()
        results = validate(driver)
    write_report(results, extra=" ".join(sys.argv[1:]))
    for r in results:
        print(("PASS " if r["ok"] else "FAIL ") + f"{r['name']}: {r['actual']}")
    failed = [r["name"] for r in results if not r["ok"]]
    print(f"{len(results) - len(failed)}/{len(results)} checks passed; report: {REPORT_MD.relative_to(DATA_PROCESSED_DIR.parent.parent)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())