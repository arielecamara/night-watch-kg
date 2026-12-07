"""M5: idempotent UNWIND ... MERGE loader for the approved 5-label graph.

Every node is MERGEd on its unique ID and every relationship is MERGEd between
two already-loaded nodes, so a second run updates instead of duplicating.
Run: python -m night_watch_kg.load
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import pandas as pd
from neo4j import GraphDatabase

from . import config
from .config import (N_COVERS_RELS, CRS_HEIGHT_MM, CRS_NAME, CRS_WIDTH_MM, DATA_PROCESSED_DIR,
                     DATA_RAW_DIR, GRID_COLUMNS, GRID_PARQUET, N_CONTAINS, N_NODES_TOTAL,
                     N_REGION_NODES, N_RELS_TOTAL, REGION_CELLS_PARQUET, REGION_COLUMNS,
                     REGIONS_JSON, REPO_ROOT, SUBREGION_COVERS_PARQUET, SUBREGION_N_REGIONS,
                     SUBREGIONS_JSON, load_neo4j_settings)
from . import border_distance, hierarchy, museum_record, neighbours
from .stats import TECHNIQUES, appendix_keys, maxrf_prefix

BATCH_NODES = 2_000        # wide Measurement rows (up to 189 properties) per transaction
BATCH_RELS = 5_000         # id-only relationship rows per transaction
STATS_DIR = DATA_PROCESSED_DIR / "stats"
TRANSFORMS_DIR = DATA_PROCESSED_DIR / "transforms"

EXPECTED_NODES = {"Painting": 1, "Region": N_REGION_NODES, "Grid": 73_125, "Event": 3, "Measurement": 219_375}
EXPECTED_RELS = {"CONTAINS": N_CONTAINS, "COVERS": N_COVERS_RELS, "ANALYZES": 3, "PRODUCES": 219_375, "MEASURES": 219_375, "NEIGHBOUR_OF": neighbours.N_NEIGHBOUR_RELS}
assert sum(EXPECTED_NODES.values()) == N_NODES_TOTAL
assert sum(EXPECTED_RELS.values()) == N_RELS_TOTAL

PAINTING = {
    "painting_id": "SK-C-5",
    "title": "The Night Watch",
    "crs_name": CRS_NAME,
    "crs_width_mm": CRS_WIDTH_MM,
    "crs_height_mm": CRS_HEIGHT_MM,
    "aat_uri": "http://vocab.getty.edu/aat/300033618",
    "aat_label": "paintings (visual works)",
    **museum_record.PAINTING_MUSEUM_PROPERTIES,
}

# Static, documented provenance (docs/GRAPH_SCHEMA.md).
EVENT_STATIC = {
    "MAXRF": {
        "event_id": "event_maxrf_MAB9PV", "name": "MA-XRF", "technique": "Macro X-ray Fluorescence",
        "aat_uri": "http://vocab.getty.edu/aat/300438508", "aat_label": "macro x-ray fluorescence",
        "dataset_url": "https://doi.org/10.82382/RIJKS_RD/MAB9PV", "license": "CC BY 4.0",
        "instrument": "Bruker M6 Jetstream", "source_pixel_size_mm": 0.5,
        "value_scale": "relative 8-bit display grey level 0-255",
        "readme": "maxrf/README.txt",
    },
    "RISSWIR": {
        "event_id": "event_risswir_Y0FDLX", "name": "RIS-SWIR",
        "technique": "Reflectance Imaging Spectroscopy (SWIR)",
        "aat_uri": "http://vocab.getty.edu/aat/300438632", "aat_label": "short-wave infrared spectroscopy",
        "dataset_url": "https://doi.org/10.82382/RIJKS_RD/Y0FDLX", "license": "CC BY 4.0",
        "source_pixel_size_mm": 0.158, "value_scale": "8-bit false colour grey level 0-255",
        "channel_wavelengths_nm": [1603, 1201, 1040, 2100, 1501, 1099],
        "readme": "ris_swir/README.txt",
    },
    "VISCOL": {
        "event_id": "event_viscol_PJEZO", "name": "Visible Colour", "technique": "Visible Colour Photography",
        "aat_uri": "http://vocab.getty.edu/aat/300134530", "aat_label": "color photography",
        "dataset_url": "https://iiif.micr.io/PJEZO", "source_pixel_size_mm": 0.3,
        "value_scale": "8-bit display brightness of red, green and blue channels 0-255",
    },
}
TRANSFORM_FILES = {"MAXRF": "maxrf_reference.json", "RISSWIR": "risswir_to_nwcrsv1.json",
                   "VISCOL": "viscol_to_nwcrsv1.json"}


def chunks(rows: list, size: int):
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


def df_records(df: pd.DataFrame, columns: list[str] | tuple[str, ...]) -> list[dict]:
    """Rows as plain Python dicts (native int / float / bool / str) for the driver."""
    cols = {c: df[c].tolist() for c in columns}
    return [dict(zip(cols, vals)) for vals in zip(*cols.values())]


def _to_iso(text: str) -> str:
    text = text.strip().strip("<>")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    d, m, y = text.split("-")
    return f"{y}-{m}-{d}"


def parse_readme(path: Path) -> dict:
    """Authors (`Name:` lines) and acquisition dates from a dataset README."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    authors, dates = [], None
    for ln in lines:
        s = ln.strip()
        if s.startswith("Name:") and dates is None:
            name = re.sub(r"^(Dr\.|Prof\.)\s*", "", s[5:].strip()).strip()
            if name:
                authors.append(name)
        m = re.match(r"Date research:\s*(.+?)\s+-\s+(.+)$", s)
        if m and dates is None:
            dates = (_to_iso(m.group(1)), _to_iso(m.group(2)))
    return {"authors": authors, "date_start": dates[0] if dates else None,
            "date_end": dates[1] if dates else None}


def maxrf_map_lists(files: list[Path]) -> dict:
    stretched, unstretched, quality, levels = [], [], [], []
    for f in files:
        prefix = maxrf_prefix(f.name)
        if prefix is None:
            continue
        lv = re.search(r"_levels(\d+-\d+)_", f.name)
        if prefix in ("chisq", "continuum", "y_si_k"):
            quality.append(prefix)
        elif lv:
            stretched.append(prefix)
            levels.append(f"{prefix}:{lv.group(1)}")
        else:
            unstretched.append(prefix)
    return {"stretched_maps": stretched, "unstretched_maps": unstretched,
            "quality_maps": quality, "levels_ranges": levels}


def build_events(raw_dir: Path = DATA_RAW_DIR, transforms_dir: Path = TRANSFORMS_DIR) -> list[dict]:
    """The 3 Event property maps (identity, provenance and co-registration)."""
    events = []
    for code, (dataset_id, _) in TECHNIQUES.items():
        ev = {k: v for k, v in EVENT_STATIC[code].items() if k != "readme"}
        ev["technique_code"] = code
        ev["dataset_id"] = dataset_id
        readme = EVENT_STATIC[code].get("readme")
        if readme:
            info = parse_readme(raw_dir / readme)
            if info["authors"]:
                ev["authors"] = info["authors"]
            if info["date_start"]:
                ev["date_start"], ev["date_end"] = info["date_start"], info["date_end"]
        if code == "MAXRF":
            files = sorted(p for p in (raw_dir / "maxrf").glob("*.png") if maxrf_prefix(p.name))
            ev.update(maxrf_map_lists(files))
        elif code == "RISSWIR":
            files = sorted((raw_dir / "ris_swir").glob("*.tif"))
        else:
            files = []
        ev["source_files"] = ([f.relative_to(raw_dir.parent.parent).as_posix() for f in files]
                              if files else [ev["dataset_url"]])
        ev["source_file_count"] = len(ev["source_files"])
        reg = json.loads((transforms_dir / TRANSFORM_FILES[code]).read_text(encoding="utf-8"))
        ev["registration_qc_status"] = reg["registration_qc_status"]
        ev["registration_transform_type"] = reg["registration_transform_type"]
        if code != "MAXRF":  # reference frame: rmse, tie points and matrix are omitted (schema 3.4)
            ev["registration_rmse_mm"] = float(reg["registration_rmse_mm"])
            ev["registration_tie_point_count"] = int(reg["registration_tie_point_count"])
            ev["registration_matrix"] = [float(x) for x in reg["registration_matrix"]]
        events.append(ev)
    return events


def measurement_columns(technique: str) -> list[str]:
    """measurement_id, technique_code, grid_id + the Appendix A keys (dataset_id excluded)."""
    return ["measurement_id", "technique_code", "grid_id"] + appendix_keys()[technique]


def _run_batches(session, query: str, rows: list, size: int) -> int:
    n = 0
    for batch in chunks(rows, size):
        session.execute_write(lambda tx, b=batch: tx.run(query, rows=b).consume())
        n += len(batch)
    return n


def count_graph(driver) -> dict:
    with driver.session() as s:
        nodes = {r["l"]: r["c"] for r in s.run("MATCH (n) RETURN labels(n)[0] AS l, count(*) AS c")}
        rels = {r["t"]: r["c"] for r in s.run("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c")}
    return {"nodes": nodes, "rels": rels,
            "total_nodes": sum(nodes.values()), "total_rels": sum(rels.values())}


def load_all(driver, log=print, limit: int | None = None) -> dict:
    """Load everything; limit (tests only) restricts the Grid / COVERS / Measurement row counts."""
    t0 = time.time()
    with driver.session() as s:
        # 1. Painting, Region, Grid, Event nodes
        s.execute_write(lambda tx: tx.run(
            "MERGE (p:Painting {painting_id: $p.painting_id}) SET p += $p", p=PAINTING).consume())
        log("Painting: 1")

        regions = json.loads(REGIONS_JSON.read_text(encoding="utf-8"))["regions"]
        extra = json.loads(SUBREGIONS_JSON.read_text(encoding="utf-8"))["regions"]
        # Base rows keep the original 10 keys; sub-region rows also carry group / convention fields.
        # Missing values are omitted (never stored as null).
        def _region_row(r: dict) -> dict:
            keys = list(REGION_COLUMNS) + [
                k for k in ("region_group", "parent_region_id", "convention_note",
                            "leg_side_convention", "y_split_mm")
                if k in r and r[k] is not None
            ]
            return {k: r[k] for k in keys}
        reg_rows = [_region_row(r) | {"region_id": r["region_id"]} for r in regions + extra]
        _run_batches(s, "UNWIND $rows AS r MERGE (n:Region {region_id: r.region_id}) SET n += r",
                     reg_rows, BATCH_NODES)
        log(f"Region: {len(reg_rows)}")

        grid = pd.read_parquet(GRID_PARQUET).iloc[:limit]
        n = _run_batches(s, "UNWIND $rows AS r MERGE (n:Grid {grid_id: r.grid_id}) SET n += r",
                         df_records(grid, GRID_COLUMNS), BATCH_NODES)
        log(f"Grid: {n}")
        # Signed distance to the current Dog outline (positive inside)
        border_distance.write_border_distance(s, grid, log=log)
        # 4-connected neighbours of every Grid (docs/GRAPH_SCHEMA.md section 3.3)
        neighbours.write_neighbours(s, grid, log=log)

        events = build_events()
        _run_batches(s, "UNWIND $rows AS r MERGE (n:Event {event_id: r.event_id}) SET n += r "
                        "FOREACH (_ IN CASE WHEN r.date_start IS NULL THEN [] ELSE [1] END | "
                        "SET n.date_start = date(r.date_start), n.date_end = date(r.date_end))",
                     events, BATCH_NODES)
        log(f"Event: {len(events)}")

        # 2. CONTAINS (region tree), COVERS (leaf-only membership), ANALYZES
        parents = hierarchy.build_parents(regions + extra)
        edges = hierarchy.contains_edges(parents)
        base_cells = pd.read_parquet(REGION_CELLS_PARQUET)
        extra_cells = pd.read_parquet(SUBREGION_COVERS_PARQUET)
        all_cells = pd.concat([base_cells, extra_cells], ignore_index=True)
        if limit is None:  # stop before touching the graph if the leaves do not partition the cells
            check = hierarchy.check_cell_hierarchy(all_cells, regions + extra, parents, len(grid))
            log(f"Leaf partition: {check['n_cells']} cells in exactly 1 of {check['n_leaves']} leaves")
        cells = hierarchy.covers_rows(all_cells, regions + extra, parents)
        # limit (tests only) still takes the first rows, which are existing memberships.
        if limit is not None:
            cells = cells.iloc[:limit]
        s.execute_write(lambda tx: tx.run(
            "MATCH (p:Painting {painting_id: $pid}) MATCH (r:Region {region_id: $rid}) "
            "MERGE (p)-[:CONTAINS]->(r)",
            pid=PAINTING["painting_id"], rid=hierarchy.ROOT_REGION_ID).consume())
        _run_batches(s, "UNWIND $rows AS r MATCH (a:Region {region_id: r.parent}) "
                        "MATCH (b:Region {region_id: r.child}) MERGE (a)-[:CONTAINS]->(b)", edges, BATCH_RELS)
        log(f"CONTAINS: 1 Painting -> Region + {len(edges)} Region -> Region")
        n = _run_batches(s, "UNWIND $rows AS r MATCH (a:Region {region_id: r.region_id}) "
                            "MATCH (g:Grid {grid_id: r.grid_id}) MERGE (a)-[:COVERS]->(g)",
                         df_records(cells, ("region_id", "grid_id")), BATCH_RELS)
        log(f"COVERS rows: {n}")
        if limit is None:
            # Full reload: drop every CONTAINS / COVERS edge that is not in the new structure
            # (old flat Painting -> Region edges, COVERS of non-leaf regions, cells that switched
            # region after a polygon change) and Region nodes not in the catalog.
            wanted = {f"{e['parent']}>{e['child']}" for e in edges}
            wanted.add(f"{PAINTING['painting_id']}>{hierarchy.ROOT_REGION_ID}")
            stale_contains = s.execute_write(lambda tx: tx.run(
                "MATCH (a)-[c:CONTAINS]->(b:Region) "
                "WHERE NOT coalesce(a.region_id, a.painting_id) + '>' + b.region_id IN $wanted "
                "DELETE c RETURN count(c) AS n", wanted=sorted(wanted)).single()["n"])
            removed = s.execute_write(lambda tx: tx.run(
                "MATCH (a:Region)-[c:COVERS]->(g:Grid) WHERE NOT a.region_id IN $ids "
                "DELETE c RETURN count(c) AS n", ids=sorted(set(cells["region_id"]))).single()["n"])
            for rid, ids in cells.groupby("region_id")["grid_id"]:
                removed += s.execute_write(lambda tx, rid=rid, ids=ids: tx.run(
                    "MATCH (a:Region {region_id: $rid})-[c:COVERS]->(g:Grid) "
                    "WHERE NOT g.grid_id IN $ids DELETE c RETURN count(c) AS n",
                    rid=rid, ids=list(ids)).single()["n"])
            catalog_ids = [r["region_id"] for r in reg_rows]
            dropped = s.execute_write(lambda tx: tx.run(
                "MATCH (r:Region) WHERE NOT r.region_id IN $ids "
                "DETACH DELETE r RETURN count(r) AS n",
                ids=catalog_ids).single()["n"])
            log(f"CONTAINS stale removed: {stale_contains}; COVERS stale removed: {removed}; "
                f"leftover Region nodes removed: {dropped}")
        s.execute_write(lambda tx: tx.run(
            "MATCH (e:Event) MATCH (p:Painting {painting_id: $pid}) MERGE (e)-[:ANALYZES]->(p)",
            pid=PAINTING["painting_id"]).consume())

        # 3. Measurement nodes, PRODUCES, MEASURES (one technique file at a time)
        for code, (dataset_id, fname) in TECHNIQUES.items():
            df = pd.read_parquet(STATS_DIR / fname).iloc[:limit]
            assert (df["dataset_id"] == dataset_id).all()
            cols = measurement_columns(code)  # drops the staging-only dataset_id
            rows = df_records(df, cols)
            _run_batches(s, "UNWIND $rows AS r MERGE (m:Measurement {measurement_id: r.measurement_id}) "
                            "SET m += r", rows, BATCH_NODES)
            ev_id = EVENT_STATIC[code]["event_id"]
            slim = [{"mid": r["measurement_id"], "gid": r["grid_id"]} for r in rows]
            _run_batches(s, "UNWIND $rows AS r MATCH (e:Event {event_id: '" + ev_id + "'}) "
                            "MATCH (m:Measurement {measurement_id: r.mid}) MERGE (e)-[:PRODUCES]->(m)",
                         slim, BATCH_RELS)
            _run_batches(s, "UNWIND $rows AS r MATCH (m:Measurement {measurement_id: r.mid}) "
                            "MATCH (g:Grid {grid_id: r.gid}) MERGE (m)-[:MEASURES]->(g)", slim, BATCH_RELS)
            log(f"Measurement {code}: {len(rows)} ({time.time() - t0:.0f}s elapsed)")
    counts = count_graph(driver)
    counts["seconds"] = round(time.time() - t0, 1)
    return counts


def main() -> None:
    settings = load_neo4j_settings()
    with GraphDatabase.driver(settings.uri, auth=(settings.user, settings.password)) as driver:
        driver.verify_connectivity()
        before = count_graph(driver)
        print(f"Before: {before['total_nodes']} nodes, {before['total_rels']} relationships")
        after = load_all(driver)
        print(f"After:  {after['total_nodes']} nodes, {after['total_rels']} relationships "
              f"in {after['seconds']} s")
        print(f"Added:  {after['total_nodes'] - before['total_nodes']} nodes, "
              f"{after['total_rels'] - before['total_rels']} relationships")
        print("Nodes:", after["nodes"])
        print("Rels: ", after["rels"])


if __name__ == "__main__":
    main()