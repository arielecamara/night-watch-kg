"""Build the README / docs figures in docs/img/ from the live local Neo4j graph.

Run from the repository root with the graph loaded (see README.md, Quick start):

    python scripts/make_doc_images.py

Connection settings come from .env (or real environment variables) through
night_watch_kg.config.load_neo4j_settings; the password is never printed.
Every query runs in a read-only session, so the graph is not changed.

Outputs (overwritten on every run; same graph -> same pictures):
    docs/img/dog_regions_grid.png         leaf regions of the dog area on the 2 mm grid
    docs/img/measurement_map_pb_l.png     one MA-XRF map (pb_l_mean) per 2 mm cell and per 10 mm block
    docs/img/region_hierarchy.png         the CONTAINS tree with cell counts
    docs/img/cell_neighbourhood.png       one cell, its 4 neighbours, leaf region and measurements
    docs/img/example_query_04.md          result of cypher/examples/04_subregion_summary.cypher
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle  # noqa: E402
from neo4j import GraphDatabase  # noqa: E402
from shapely import wkt  # noqa: E402

from night_watch_kg.config import CELL_SIZE_MM, MACRO_BLOCK_CELLS, load_neo4j_settings  # noqa: E402
from night_watch_kg.schema import parse_statements  # noqa: E402

OUT_DIR = REPO_ROOT / "docs" / "img"
EXAMPLE_04 = REPO_ROOT / "cypher" / "examples" / "04_subregion_summary.cypher"
EXAMPLE_CELL = "cell_2mm_x1850_y1650"
MAP_KEY = "pb_l_mean"  # one MA-XRF statistic, shown as stored (0-255 display scale)
DPI = 110
PNG_META = {"Software": None}  # keep the PNG bytes independent of the matplotlib version

# Fixed colours per leaf region (main hierarchy), so the figure is stable between runs.
LEAF_COLOURS = {
    "region_dog_background": "#e6e6e6",
    "region_dog_head_upper": "#1f77b4",
    "region_dog_head_lower": "#9ecae1",
    "region_dog_collar": "#d62728",
    "region_dog_body_upper": "#2ca02c",
    "region_dog_body_lower": "#a1d99b",
    "region_dog_front_right_leg": "#ff7f0e",
    "region_dog_front_left_leg": "#fdae6b",
    "region_dog_hind_right_leg": "#9467bd",
    "region_dog_hind_left_leg": "#c5b0d5",
}
BAND_COLOURS = {"region_dog_top_of_skull": "#08306b", "region_dog_top_of_back": "#00441b"}


def run(session, query: str, **params) -> list[dict]:
    return [r.data() for r in session.run(query, **params)]


def roi_frame(session) -> dict:
    row = run(session, "MATCH (g:Grid) RETURN min(g.gx) AS gx0, max(g.gx) AS gx1, min(g.gy) AS gy0, max(g.gy) AS gy1")[0]
    row["nx"], row["ny"] = row["gx1"] - row["gx0"] + 1, row["gy1"] - row["gy0"] + 1
    row["extent"] = [row["gx0"] * CELL_SIZE_MM, (row["gx1"] + 1) * CELL_SIZE_MM,
                     (row["gy1"] + 1) * CELL_SIZE_MM, row["gy0"] * CELL_SIZE_MM]
    return row


def dog_outline(session):
    w = run(session, "MATCH (r:Region {region_id: 'region_dog'}) RETURN r.polygon_wkt_mm AS w")[0]["w"]
    geom = wkt.loads(w)
    return list(geom.geoms) if hasattr(geom, "geoms") else [geom]


def draw_outline(ax, polys, **kw) -> None:
    for p in polys:
        x, y = p.exterior.xy
        ax.plot(x, y, **kw)


def fig_regions(session, frame: dict, polys) -> Path:
    rows = run(session, """
        MATCH (r:Region)-[:COVERS]->(g:Grid)
        WHERE coalesce(r.region_group, '') <> 'band_secondary'
        RETURN r.region_id AS region_id, r.name AS name, g.gx AS gx, g.gy AS gy""")
    bands = run(session, """
        MATCH (r:Region {region_group: 'band_secondary'})-[:COVERS]->(g:Grid)
        RETURN r.region_id AS region_id, r.name AS name, g.gx AS gx, g.gy AS gy""")
    order = list(LEAF_COLOURS)
    names = {r["region_id"]: r["name"] for r in rows}
    idx = np.full((frame["ny"], frame["nx"]), -1, dtype=int)
    for r in rows:
        idx[r["gy"] - frame["gy0"], r["gx"] - frame["gx0"]] = order.index(r["region_id"])
    fig, ax = plt.subplots(figsize=(10, 7.4))
    ax.imshow(np.ma.masked_less(idx, 0), cmap=ListedColormap([LEAF_COLOURS[k] for k in order]),
              vmin=0, vmax=len(order) - 1, extent=frame["extent"], interpolation="nearest")
    for rid, colour in BAND_COLOURS.items():
        m = np.zeros((frame["ny"], frame["nx"]))
        for b in bands:
            if b["region_id"] == rid:
                m[b["gy"] - frame["gy0"], b["gx"] - frame["gx0"]] = 1
        xs = (np.arange(frame["nx"]) + frame["gx0"] + 0.5) * CELL_SIZE_MM  # cell centres in mm
        ys = (np.arange(frame["ny"]) + frame["gy0"] + 0.5) * CELL_SIZE_MM
        ax.contour(xs, ys, m, levels=[0.5], colors=[colour], linewidths=1.2, linestyles="--")
    draw_outline(ax, polys, color="black", linewidth=0.8)
    x0, x1, y1, y0 = frame["extent"]
    block = CELL_SIZE_MM * MACRO_BLOCK_CELLS * 10  # 10 cm guide lines (every 10th 10 mm block)
    ax.set_xticks(np.arange(np.ceil(x0 / block) * block, x1 + 1, block))
    ax.set_yticks(np.arange(np.ceil(y0 / block) * block, y1 + 1, block))
    ax.grid(color="white", linewidth=0.4, alpha=0.7)
    handles = [Patch(color=LEAF_COLOURS[k], label=names.get(k, k)) for k in order if k in names]
    band_names = {b["region_id"]: b["name"] for b in bands}
    handles += [plt.Line2D([], [], color=c, linestyle="--", label=f"{band_names.get(k, k)} (secondary band)")
                for k, c in BAND_COLOURS.items()]
    handles.append(plt.Line2D([], [], color="black", linewidth=0.8, label="Dog outline (polygon_wkt_mm)"))
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, frameon=False)
    ax.set_xlabel("x in NW-CRS-v1 (mm)")
    ax.set_ylabel("y in NW-CRS-v1 (mm, grows downward)")
    ax.set_title(f"Dog_ROI: {frame['nx']} x {frame['ny']} cells of 2 x 2 mm, coloured by the leaf region that COVERS each cell",
                 fontsize=10)
    out = OUT_DIR / "dog_regions_grid.png"
    fig.savefig(out, dpi=DPI, bbox_inches="tight", metadata=PNG_META)
    plt.close(fig)
    return out


def fig_measurement(session, frame: dict, polys) -> Path:
    cells = run(session, f"""
        MATCH (m:Measurement {{technique_code: 'MAXRF'}})-[:MEASURES]->(g:Grid)
        RETURN g.gx AS gx, g.gy AS gy, m.{MAP_KEY} AS v""")
    blocks = run(session, f"""
        MATCH (m:Measurement {{technique_code: 'MAXRF'}})-[:MEASURES]->(g:Grid)
        WITH g.gx / {MACRO_BLOCK_CELLS} AS bx, g.gy / {MACRO_BLOCK_CELLS} AS by, m.{MAP_KEY} AS v
        RETURN bx, by, avg(v) AS v, count(v) AS n""")
    a = np.full((frame["ny"], frame["nx"]), np.nan)
    for c in cells:
        if c["v"] is not None:
            a[c["gy"] - frame["gy0"], c["gx"] - frame["gx0"]] = c["v"]
    bx0, by0 = frame["gx0"] // MACRO_BLOCK_CELLS, frame["gy0"] // MACRO_BLOCK_CELLS
    bx1, by1 = frame["gx1"] // MACRO_BLOCK_CELLS, frame["gy1"] // MACRO_BLOCK_CELLS
    b = np.full((by1 - by0 + 1, bx1 - bx0 + 1), np.nan)
    for r in blocks:
        if r["v"] is not None:
            b[r["by"] - by0, r["bx"] - bx0] = r["v"]
    bsize = CELL_SIZE_MM * MACRO_BLOCK_CELLS
    bext = [bx0 * bsize, (bx1 + 1) * bsize, (by1 + 1) * bsize, by0 * bsize]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True)
    for ax, data, ext, title in ((axes[0], a, frame["extent"], f"{MAP_KEY} per 2 x 2 mm cell (stored)"),
                                 (axes[1], b, bext, f"mean of {MAP_KEY} per 10 x 10 mm block (computed in Cypher)")):
        im = ax.imshow(data, cmap="magma", vmin=0, vmax=255, extent=ext, interpolation="nearest")
        draw_outline(ax, polys, color="cyan", linewidth=0.6)
        ax.set_xlim(frame["extent"][0], frame["extent"][1])
        ax.set_ylim(frame["extent"][2], frame["extent"][3])
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("x (mm)")
        ax.set_ylabel("y (mm)")
    fig.colorbar(im, ax=axes, shrink=0.85, label="MA-XRF Pb-L map, relative 8-bit display grey level 0-255")
    out = OUT_DIR / "measurement_map_pb_l.png"
    fig.savefig(out, dpi=DPI, metadata=PNG_META)
    plt.close(fig)
    return out


def _box(ax, x, y, text, fc, ec="#333333", ls="-", w=1.9, h=0.62, fs=8):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.04",
                                fc=fc, ec=ec, lw=1.0, ls=ls))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs)


def _arrow(ax, x0, y0, x1, y1, label="", ls="-", colour="#555555"):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>", color=colour, lw=0.9, linestyle=ls, shrinkA=0, shrinkB=0))
    if label:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 0.08, label, fontsize=6.5, color=colour, ha="center", va="bottom")


def fig_hierarchy(session) -> Path:
    painting = run(session, "MATCH (p:Painting) RETURN p.painting_id AS id, p.title AS title")[0]
    regions = {r["id"]: r for r in run(session, """
        MATCH (r:Region) RETURN r.region_id AS id, r.name AS name, r.cell_count AS cells,
               coalesce(r.region_group, '') AS grp""")}
    edges = run(session, """
        MATCH (a)-[:CONTAINS]->(b:Region)
        RETURN coalesce(a.region_id, a.painting_id) AS parent, b.region_id AS child ORDER BY child""")
    leaves = {r["id"] for r in run(session, "MATCH (r:Region)-[:COVERS]->() RETURN DISTINCT r.region_id AS id")}
    children: dict[str, list[str]] = {}
    for e in edges:
        children.setdefault(e["parent"], []).append(e["child"])
    pos: dict[str, tuple[float, float]] = {}
    counter = [0]

    def place(node: str, depth: int) -> float:
        kids = sorted(children.get(node, []), key=lambda k: (regions[k]["grp"] == "band_secondary", k))
        if not kids:
            y = -counter[0]
            counter[0] += 1
        else:
            y = float(np.mean([place(k, depth + 1) for k in kids]))
        pos[node] = (depth * 3.2, y * 0.82)
        return y

    place(painting["id"], 0)
    fig, ax = plt.subplots(figsize=(12, 7.2))
    for e in edges:
        (x0, y0), (x1, y1) = pos[e["parent"]], pos[e["child"]]
        band = regions[e["child"]]["grp"] == "band_secondary"
        _arrow(ax, x0 + 1.35, y0, x1 - 1.35, y1, ls="--" if band else "-")
    _box(ax, *pos[painting["id"]], f"Painting\n{painting['id']}", "#fff2cc", w=2.7)
    for rid, r in regions.items():
        band = r["grp"] == "band_secondary"
        leaf = rid in leaves and not band
        fc = "#dbe9f6" if not leaf else "#d9ead3"
        if band:
            fc = "#ffffff"
        tag = ", leaf" if leaf else (", secondary band" if band else "")
        _box(ax, *pos[rid], f"{r['name']}\n{r['cells']:,} cells{tag}", fc, ls="--" if band else "-", w=2.7)
    ax.legend(handles=[Patch(fc="#dbe9f6", ec="#333333", label="inner region (cells reached through its children)"),
                       Patch(fc="#d9ead3", ec="#333333", label="leaf: COVERS its cells directly (one leaf per cell)"),
                       Patch(fc="#ffffff", ec="#333333", ls="--", label="secondary band: own COVERS, overlaps halves")],
              loc="lower left", fontsize=8, frameon=False)
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    ax.set_xlim(min(xs) - 1.5, max(xs) + 1.5)
    ax.set_ylim(min(ys) - 1.6, max(ys) + 0.6)
    ax.axis("off")
    ax.set_title("Region hierarchy: every arrow is a CONTAINS relationship; cell_count includes all descendants",
                 fontsize=10)
    out = OUT_DIR / "region_hierarchy.png"
    fig.savefig(out, dpi=DPI, bbox_inches="tight", metadata=PNG_META)
    plt.close(fig)
    return out


def fig_neighbourhood(session, grid_id: str = EXAMPLE_CELL) -> Path:
    cell = run(session, """
        MATCH (g:Grid {grid_id: $gid})
        OPTIONAL MATCH (leaf:Region)-[:COVERS]->(g)
        WHERE coalesce(leaf.region_group, '') <> 'band_secondary'
        OPTIONAL MATCH path = (:Region {region_id: 'region_dog_roi'})-[:CONTAINS*0..]->(leaf)
        RETURN g.grid_id AS id, g.gx AS gx, g.gy AS gy, g.x_min_mm AS x, g.y_min_mm AS y,
               round(g.distance_to_dog_border_mm, 2) AS d, leaf.name AS leaf,
               [n IN nodes(path) | n.name] AS chain""", gid=grid_id)[0]
    nbs = run(session, """
        MATCH (g:Grid {grid_id: $gid})-[r:NEIGHBOUR_OF]-(n:Grid)
        RETURN n.grid_id AS id, n.gx AS gx, n.gy AS gy, n.gx - g.gx AS dx, n.gy - g.gy AS dy,
               r.axis AS axis, r.crosses_seam AS seam ORDER BY id""", gid=grid_id)
    meas = run(session, """
        MATCH (e:Event)-[:PRODUCES]->(m:Measurement)-[:MEASURES]->(:Grid {grid_id: $gid})
        RETURN e.event_id AS event, e.name AS name, m.measurement_id AS mid, size(keys(m)) AS nkeys
        ORDER BY e.technique_code""", gid=grid_id)
    fig, (axg, axn) = plt.subplots(1, 2, figsize=(13, 5.6), gridspec_kw={"width_ratios": [1, 1.55]})
    # Left: the cell and its 4-connected neighbours drawn as squares on the grid (y grows downward).
    step = 2.0
    squares = [(0, 0, cell["gx"], cell["gy"], True)] + [(n["dx"], n["dy"], n["gx"], n["gy"], False) for n in nbs]
    for dx, dy, gx, gy, centre in squares:
        x, y = dx * step, -dy * step
        axg.add_patch(Rectangle((x - 0.5, y - 0.5), 1.0, 1.0, fc="#f6b26b" if centre else "#fdf3e7", ec="#333333"))
        axg.text(x, y, f"gx {gx}\ngy {gy}", ha="center", va="center", fontsize=7.5)
    for n in nbs:
        x, y = n["dx"] * step, -n["dy"] * step
        axg.plot([x * 0.30, x * 0.70], [y * 0.30, y * 0.70], color="#b45f06", lw=1.4)
        axg.text(x / 2 + (0.08 if n["axis"] == "y" else 0), y / 2 + (0.08 if n["axis"] == "x" else 0),
                 f"axis={n['axis']}", fontsize=7, color="#b45f06",
                 ha="left" if n["axis"] == "y" else "center", va="bottom" if n["axis"] == "x" else "center")
    axg.set_xlim(-3.0, 3.0)
    axg.set_ylim(-3.0, 3.0)
    axg.set_aspect("equal")
    axg.axis("off")
    axg.set_title("4-connected neighbours: each square is a 2 x 2 mm cell,\neach line a NEIGHBOUR_OF relationship", fontsize=9)
    # Right: the same cell as a node with its region and measurements.
    _box(axn, 0, 0, f"Grid\n{cell['id']}\nx_min_mm={cell['x']:.1f}, y_min_mm={cell['y']:.1f}\n"
                    f"distance_to_dog_border_mm={cell['d']}", "#f6b26b", w=6.0, h=1.15, fs=7.5)
    _box(axn, 0, 2.0, f"Region (leaf)\n{cell['leaf']}", "#d9ead3", w=4.2, h=0.7)
    _arrow(axn, 0, 1.65, 0, 0.58, "COVERS")
    axn.text(0, 2.45, "CONTAINS path: " + " > ".join(cell["chain"] or ["-"]), ha="center", va="bottom", fontsize=7)
    for i, m in enumerate(meas):
        mx = (i - 1) * 4.7
        _box(axn, mx, -2.0, "Measurement\n" + m["mid"].replace("__", "\n__", 1) + f"\n{m['nkeys']} properties", "#dbe9f6", w=4.5, h=1.0, fs=6.4)
        _arrow(axn, mx, -1.5, (i - 1) * 1.6, -0.58, "MEASURES")
        _box(axn, mx, -3.7, f"Event\n{m['event']}\n({m['name']})", "#ead1dc", w=3.6, h=0.8, fs=6.4)
        _arrow(axn, mx, -3.35, mx, -2.5, "PRODUCES")
    axn.set_xlim(-7.3, 7.3)
    axn.set_ylim(-4.4, 3.0)
    axn.axis("off")
    axn.set_title("The same cell one hop away in the graph", fontsize=9)
    fig.suptitle(f"Neighbourhood of {grid_id}", fontsize=10)
    out = OUT_DIR / "cell_neighbourhood.png"
    fig.savefig(out, dpi=DPI, bbox_inches="tight", metadata=PNG_META)
    plt.close(fig)
    return out


def example_table(session) -> Path:
    stmt = parse_statements(EXAMPLE_04.read_text(encoding="utf-8"))[0]
    rows = run(session, stmt)
    cols = list(rows[0])
    lines = ["| " + " | ".join(f"`{c}`" for c in cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join("" if r[c] is None else str(r[c]) for c in cols) + " |")
    out = OUT_DIR / "example_query_04.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    settings = load_neo4j_settings()
    with GraphDatabase.driver(settings.uri, auth=(settings.user, settings.password),
                              notifications_min_severity="OFF") as driver:
        driver.verify_connectivity()
        with driver.session(default_access_mode="READ") as session:
            frame = roi_frame(session)
            polys = dog_outline(session)
            outputs = [fig_regions(session, frame, polys), fig_measurement(session, frame, polys),
                       fig_hierarchy(session), fig_neighbourhood(session), example_table(session)]
    for p in outputs:
        print(f"wrote {p.relative_to(REPO_ROOT).as_posix()} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
