"""Signed distance from every Grid cell centre to the current Dog outline (graph property).

Graph property added for border-distance queries (tag ``q2-spec-v1``).

- ``Grid.distance_to_dog_border_mm`` (Float): Euclidean distance (mm) from the cell centre
  ``(x_min_mm + 1, y_min_mm + 1)`` to the **boundary** of the ``region_dog`` polygon, **positive inside**
  (the polygon covers the centre, boundary included) and **negative outside**.
- On the ``region_dog`` node: ``distance_outline_version`` (the outline file the polygon came from) and
  ``distance_outline_wkt_sha256`` (SHA-256 of the stored ``polygon_wkt_mm``), so a later redrawn outline is
  detectable and the distances can be recomputed with the new version recorded.

No relationship is added. Writes are ``MATCH ... SET`` on existing nodes, so a second run changes nothing.
The loader calls :func:`write_border_distance`; ``python -m night_watch_kg.border_distance`` is the one-off
migration for an already-loaded database (it prints counts before and after and refuses to run on an empty graph).
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely import wkt

from .config import CELL_SIZE_MM, GRID_PARQUET, REGIONS_JSON, load_neo4j_settings

PROPERTY = "distance_to_dog_border_mm"
DOG_REGION_ID = "region_dog"
OUTLINE_VERSION = "dog_regions_v3"  # docs/figures/dog_regions_v3.json, Dog silhouette v3 (approved 2026-12-04)
HALF_DIAGONAL_MM = math.sqrt(2.0) * CELL_SIZE_MM / 2.0  # 1.414 mm: farthest a touching cell centre can lie outside
BATCH = 5_000


def dog_outline(regions_json: Path = REGIONS_JSON) -> tuple[object, str, str]:
    """(polygon, source file stem, SHA-256 of polygon_wkt_mm) of the current ``region_dog``."""
    data = json.loads(regions_json.read_text(encoding="utf-8"))
    reg = next(r for r in data["regions"] if r["region_id"] == DOG_REGION_ID)
    src = Path(str(data.get("dog_polygon_source", ""))).stem
    if src != OUTLINE_VERSION:
        raise RuntimeError(f"Dog outline source is {src!r}, expected {OUTLINE_VERSION!r}: update OUTLINE_VERSION "
                           "deliberately before recomputing the border distance")
    text = reg["polygon_wkt_mm"]
    return wkt.loads(text), src, hashlib.sha256(text.encode("utf-8")).hexdigest()


def signed_distance_inside_positive(poly, cx: np.ndarray, cy: np.ndarray) -> np.ndarray:
    """Distance (mm) from each point to the polygon boundary; positive when the polygon covers the point."""
    cx, cy = np.asarray(cx, dtype=float), np.asarray(cy, dtype=float)
    pts = shapely.points(np.column_stack([cx.ravel(), cy.ravel()]))
    d = np.asarray(shapely.distance(pts, poly.boundary), dtype=float)
    inside = np.asarray(shapely.covers(poly, pts))
    return np.where(inside, d, -d).reshape(cx.shape)


def distance_table(grid: pd.DataFrame, poly) -> pd.DataFrame:
    """``grid_id`` and the signed distance for every row of the grid table."""
    half = CELL_SIZE_MM / 2.0
    d = signed_distance_inside_positive(poly, grid["x_min_mm"].to_numpy(float) + half,
                                        grid["y_min_mm"].to_numpy(float) + half)
    return pd.DataFrame({"grid_id": grid["grid_id"].to_numpy(), PROPERTY: d})


def write_border_distance(session, grid: pd.DataFrame, log=print) -> dict:
    """SET the distance on every Grid of ``grid`` and the outline version on ``region_dog`` (idempotent)."""
    poly, version, sha = dog_outline()
    tab = distance_table(grid, poly)
    rows = [{"grid_id": str(g), "d": float(v)} for g, v in zip(tab["grid_id"], tab[PROPERTY])]
    n = 0
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        n += session.execute_write(lambda tx, c=chunk: tx.run(
            "UNWIND $rows AS r MATCH (g:Grid {grid_id: r.grid_id}) "
            "SET g." + PROPERTY + " = r.d RETURN count(g) AS n", rows=c).single()["n"])
    session.execute_write(lambda tx: tx.run(
        "MATCH (r:Region {region_id: $rid}) SET r.distance_outline_version = $v, "
        "r.distance_outline_wkt_sha256 = $sha", rid=DOG_REGION_ID, v=version, sha=sha).consume())
    log(f"Grid {PROPERTY}: {n} cells (outline {version}, sha256 {sha[:12]})")
    return {"n_set": n, "version": version, "sha256": sha, "min": float(tab[PROPERTY].min()),
            "max": float(tab[PROPERTY].max())}


SIGN_QUERY = """
MATCH (top:Region)-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid)
WHERE top.region_id IN ['region_dog', 'region_dog_background'] AND coalesce(l.region_group, '') <> 'band_secondary'
WITH top.region_id AS grp, g.distance_to_dog_border_mm AS d
RETURN grp, count(*) AS n, min(d) AS d_min, max(d) AS d_max,
       sum(CASE WHEN grp = 'region_dog' AND d < 0 THEN 1 WHEN grp = 'region_dog_background' AND d > 0 THEN 1
                ELSE 0 END) AS n_sign_mismatch,
       sum(CASE WHEN d = 0 THEN 1 ELSE 0 END) AS n_zero
ORDER BY grp
"""


def graph_summary(session) -> dict:
    """Per Dog / Dog_Background: counts, min / max distance, sign mismatches (read-only)."""
    out = {r["grp"]: dict(r) for r in session.run(SIGN_QUERY)}
    out["n_missing"] = session.run(
        "MATCH (g:Grid) WHERE g." + PROPERTY + " IS NULL RETURN count(g) AS v").single()["v"]
    return out


def main() -> int:
    from neo4j import GraphDatabase

    from .load import count_graph

    s = load_neo4j_settings()
    with GraphDatabase.driver(s.uri, auth=(s.user, s.password)) as driver:
        driver.verify_connectivity()
        before = count_graph(driver)
        if before["total_nodes"] == 0:
            print("Graph is empty: run python -m night_watch_kg.load (it writes the distance too).")
            return 1
        grid = pd.read_parquet(GRID_PARQUET, columns=["grid_id", "x_min_mm", "y_min_mm"])
        with driver.session() as ses:
            res = write_border_distance(ses, grid)
            summ = graph_summary(ses)
        after = count_graph(driver)
    same = before["nodes"] == after["nodes"] and before["rels"] == after["rels"]
    print(f"Before: {before['total_nodes']} nodes, {before['total_rels']} relationships; "
          f"after: {after['total_nodes']} nodes, {after['total_rels']} relationships; unchanged: {same}")
    print(f"distance min {res['min']:.4f} mm, max {res['max']:.4f} mm; missing after: {summ['n_missing']}")
    for k in ("region_dog", "region_dog_background"):
        print(k, summ[k])
    return 0 if same and summ["n_missing"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
