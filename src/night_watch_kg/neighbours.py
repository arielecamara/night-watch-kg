"""4-connected neighbour relationships between Grid cells (graph relationship NEIGHBOUR_OF).

Approved by the project owner on 6 Dec 2026 (tag ``graph-neighbours-v1``).

- ``(:Grid)-[:NEIGHBOUR_OF]->(:Grid)``: one relationship per unordered pair of 4-connected cells
  (left/right or up/down; no diagonals). The stored direction is from the cell with the lower index
  to the cell with the higher index (lower ``gx`` for an ``x`` pair, lower ``gy`` for a ``y`` pair).
  Queries must use the undirected pattern ``-[:NEIGHBOUR_OF]-``.
- Properties (every relationship): ``axis`` (``'x'`` or ``'y'``), ``crosses_seam`` (true when the two
  cell centres sit on opposite sides of the vertical seam ``x = 3785.0`` mm or the horizontal seam
  ``y = 3241.5`` mm), ``in_corridor_any`` (true when either cell centre is in the seam corridor,
  ``|cx - 3785.0| <= 10`` or ``|cy - 3241.5| <= 10`` mm). Centres are ``(x_min_mm + 1, y_min_mm + 1)``.
  The corridor and seam flags are attributes of the pair; they do not decide whether the relationship
  is stored. Every adjacent pair in the 325 x 225 Dog_ROI grid is stored.
- On the ``Painting`` node: ``neighbour_version`` (the constant ``grid-neighbours-v1``), so a later
  change of the rule is detectable.

Writes are ``MATCH ... MERGE ... SET``, so a second run updates properties and does not duplicate.
The loader calls :func:`write_neighbours`. ``python -m night_watch_kg.neighbours`` is the one-off
migration for an already-loaded database (it prints counts before and after and refuses to run on an
empty graph). It does not delete or rebuild any other node or relationship.
"""
from __future__ import annotations

import time

import pandas as pd

from .config import GRID_PARQUET, load_neo4j_settings

REL_TYPE = "NEIGHBOUR_OF"
VERSION = "grid-neighbours-v1"
CONNECTIVITY = 4
SEAM_X_MM, SEAM_Y_MM, HALF_MM = 3785.0, 3241.5, 10.0
# The Dog_ROI grid is a filled 325 x 225 rectangle (docs/GRAPH_SCHEMA.md).
N_GX, N_GY = 325, 225
N_NEIGHBOUR_RELS = (N_GX - 1) * N_GY + N_GX * (N_GY - 1)  # 145,700
N_DEGREE_2, N_DEGREE_3, N_DEGREE_4 = 4, 2 * (N_GX - 2) + 2 * (N_GY - 2), N_GX * N_GY - 4 - (2 * (N_GX - 2) + 2 * (N_GY - 2))
BATCH = 5_000
GRID_COLS = ("grid_id", "gx", "gy", "x_min_mm", "y_min_mm")


def _centres(d: pd.DataFrame, suffix: str = "") -> tuple[pd.Series, pd.Series]:
    return d["x_min_mm" + suffix] + 1.0, d["y_min_mm" + suffix] + 1.0


def in_corridor(cx, cy):
    return (abs(cx - SEAM_X_MM) <= HALF_MM) | (abs(cy - SEAM_Y_MM) <= HALF_MM)


def crosses_seam(cx_a, cy_a, cx_b, cy_b):
    """True when the two centres sit on opposite sides of either seam (low side = strictly below)."""
    return ((cx_a < SEAM_X_MM) != (cx_b < SEAM_X_MM)) | ((cy_a < SEAM_Y_MM) != (cy_b < SEAM_Y_MM))


def neighbour_table(grid: pd.DataFrame) -> pd.DataFrame:
    """One row per 4-connected pair, directed from the lower index to the higher index."""
    g = grid[list(GRID_COLS)].copy()
    assert g["grid_id"].is_unique
    gx0, gx1 = int(g["gx"].min()), int(g["gx"].max())
    gy0, gy1 = int(g["gy"].min()), int(g["gy"].max())
    assert (gx1 - gx0 + 1) * (gy1 - gy0 + 1) == len(g) == N_GX * N_GY

    def pairs(shift_gx: int, shift_gy: int, axis: str) -> pd.DataFrame:
        left = g.rename(columns={c: c + "_a" for c in g.columns})
        right = g.rename(columns={c: c + "_b" for c in g.columns})
        left["jx"] = left["gx_a"] + shift_gx
        left["jy"] = left["gy_a"] + shift_gy
        out = left.merge(right, left_on=["jx", "jy"], right_on=["gx_b", "gy_b"], how="inner")
        cx_a, cy_a = _centres(out, "_a")
        cx_b, cy_b = _centres(out, "_b")
        return pd.DataFrame({
            "from_id": out["grid_id_a"].to_numpy(),
            "to_id": out["grid_id_b"].to_numpy(),
            "axis": axis,
            "crosses_seam": crosses_seam(cx_a, cy_a, cx_b, cy_b).to_numpy(),
            "in_corridor_any": (in_corridor(cx_a, cy_a) | in_corridor(cx_b, cy_b)).to_numpy(),
        })

    tab = pd.concat([pairs(1, 0, "x"), pairs(0, 1, "y")], ignore_index=True)
    assert len(tab) == N_NEIGHBOUR_RELS
    assert tab["from_id"].ne(tab["to_id"]).all()
    assert tab.duplicated(["from_id", "to_id"]).sum() == 0
    return tab


def degree_counts(grid: pd.DataFrame, tab: pd.DataFrame) -> dict[int, int]:
    deg = pd.concat([tab["from_id"], tab["to_id"]]).value_counts()
    # isolated cells would be missing; the filled rectangle has none
    assert len(deg) == len(grid)
    return {int(k): int(v) for k, v in deg.value_counts().sort_index().items()}


def write_neighbours(session, grid: pd.DataFrame, log=print) -> dict:
    """MERGE every 4-connected pair and SET the properties (idempotent)."""
    # Always build the pairs from the full Dog_ROI grid (not a load-limit slice).
    if len(grid) != N_GX * N_GY:
        grid = pd.read_parquet(GRID_PARQUET, columns=list(GRID_COLS))
    tab = neighbour_table(grid)
    rows = [{"from_id": str(a), "to_id": str(b), "axis": ax,
             "crosses_seam": bool(cs), "in_corridor_any": bool(ic)}
            for a, b, ax, cs, ic in zip(tab["from_id"], tab["to_id"], tab["axis"],
                                        tab["crosses_seam"], tab["in_corridor_any"])]
    n = 0
    t0 = time.time()
    q = ("UNWIND $rows AS r MATCH (a:Grid {grid_id: r.from_id}) MATCH (b:Grid {grid_id: r.to_id}) "
         "MERGE (a)-[n:NEIGHBOUR_OF]->(b) "
         "SET n.axis = r.axis, n.crosses_seam = r.crosses_seam, n.in_corridor_any = r.in_corridor_any "
         "RETURN count(n) AS n")
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        n += session.execute_write(lambda tx, c=chunk: tx.run(q, rows=c).single()["n"])
    session.execute_write(lambda tx: tx.run(
        "MATCH (p:Painting) SET p.neighbour_version = $v", v=VERSION).consume())
    secs = time.time() - t0
    deg = degree_counts(grid, tab)
    log(f"NEIGHBOUR_OF: {n} relationships (version {VERSION}) in {secs:.1f} s")
    return {"n_set": n, "seconds": round(secs, 2), "version": VERSION,
            "n_crosses_seam": int(tab["crosses_seam"].sum()),
            "n_in_corridor_any": int(tab["in_corridor_any"].sum()),
            "n_axis_x": int((tab["axis"] == "x").sum()),
            "n_axis_y": int((tab["axis"] == "y").sum()),
            "degree_counts": deg}


def graph_summary(session) -> dict:
    """Read-only counts of NEIGHBOUR_OF and the version on Painting."""
    n = session.run("MATCH ()-[r:NEIGHBOUR_OF]->() RETURN count(r) AS v").single()["v"]
    props = session.run(
        "MATCH ()-[r:NEIGHBOUR_OF]->() RETURN "
        "sum(CASE WHEN r.crosses_seam THEN 1 ELSE 0 END) AS n_crosses_seam, "
        "sum(CASE WHEN r.in_corridor_any THEN 1 ELSE 0 END) AS n_in_corridor_any, "
        "sum(CASE WHEN r.axis = 'x' THEN 1 ELSE 0 END) AS n_axis_x, "
        "sum(CASE WHEN r.axis = 'y' THEN 1 ELSE 0 END) AS n_axis_y, "
        "sum(CASE WHEN r.axis IS NULL OR r.crosses_seam IS NULL OR r.in_corridor_any IS NULL THEN 1 ELSE 0 END) "
        "AS n_missing_props"
    ).single()
    version = session.run("MATCH (p:Painting) RETURN p.neighbour_version AS v").single()["v"]
    deg = [r.data() for r in session.run(
        "MATCH (g:Grid) OPTIONAL MATCH (g)-[:NEIGHBOUR_OF]-(n) "
        "WITH g, count(n) AS d WITH d, count(g) AS n ORDER BY d RETURN d, n")]
    return {"n": n, "version": version, "degree": {r["d"]: r["n"] for r in deg}, **dict(props)}


def main() -> int:
    from neo4j import GraphDatabase

    from .load import count_graph

    s = load_neo4j_settings()
    with GraphDatabase.driver(s.uri, auth=(s.user, s.password)) as driver:
        driver.verify_connectivity()
        before = count_graph(driver)
        if before["total_nodes"] == 0:
            print("Graph is empty: run python -m night_watch_kg.load (it writes the neighbours too).")
            return 1
        grid = pd.read_parquet(GRID_PARQUET, columns=list(GRID_COLS))
        with driver.session() as ses:
            res = write_neighbours(ses, grid)
            summ = graph_summary(ses)
        after = count_graph(driver)
    print(f"Before: {before['total_nodes']} nodes, {before['total_rels']} relationships")
    print(f"After:  {after['total_nodes']} nodes, {after['total_rels']} relationships")
    print(f"Added:  {after['total_rels'] - before['total_rels']} relationships "
          f"(NEIGHBOUR_OF now {after['rels'].get('NEIGHBOUR_OF', 0)})")
    print(f"nodes unchanged: {before['total_nodes'] == after['total_nodes'] == 292520}")
    print(f"version {res['version']}; write {res['seconds']} s; "
          f"crosses_seam {res['n_crosses_seam']}; in_corridor_any {res['n_in_corridor_any']}; "
          f"axis x/y {res['n_axis_x']}/{res['n_axis_y']}")
    print("degree (Python):", res["degree_counts"])
    print("graph summary:", summ)
    ok = (after["total_nodes"] == before["total_nodes"]
          and after["rels"].get("NEIGHBOUR_OF") == N_NEIGHBOUR_RELS
          and summ["n"] == N_NEIGHBOUR_RELS
          and summ["version"] == VERSION
          and summ["n_missing_props"] == 0
          and summ["n_crosses_seam"] == res["n_crosses_seam"]
          and summ["degree"] == res["degree_counts"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
