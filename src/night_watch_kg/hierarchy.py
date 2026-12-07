"""Region hierarchy (Option A): a tree of CONTAINS edges and leaf-only COVERS membership.

Main hierarchy (CONTAINS): Painting -> Dog_ROI -> {Dog, Dog_Background};
Dog -> the 7 partition regions (head, collar, body, 4 legs); head -> 2 halves; body -> 2 halves.
A cell is COVERed only by the most specific region of the main hierarchy (a leaf):
half of head / half of body, collar, a leg, or Dog_Background.
The two 2.5 cm top bands (region_group = band_secondary) overlap the halves; they are
secondary, outside the main hierarchy, keep their own COVERS and sit under their parent via
CONTAINS. How to treat them is still undecided.

parent_region_id exists in the sub-region catalog only for halves and bands. The base regions
and the partition regions carry none, so their parents are fixed here (and verified against the
cell tables by check_cell_hierarchy), not read from the catalog.
"""
from __future__ import annotations

import pandas as pd

BAND_GROUP = "band_secondary"
ROOT_REGION_ID = "region_dog_roi"        # the only region the Painting contains
DOG_ID = "region_dog"
BACKGROUND_ID = "region_dog_background"
PARTITION_GROUP = "partition"


def is_band(region: dict) -> bool:
    return region.get("region_group") == BAND_GROUP


def build_parents(regions: list[dict]) -> dict[str, str | None]:
    """region_id -> parent region_id (None for Dog_ROI, whose parent is the Painting).

    Raises ValueError for a missing, unknown or cyclic parent instead of guessing.
    """
    ids = [r["region_id"] for r in regions]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate region_id in the region catalog")
    parents: dict[str, str | None] = {}
    for r in regions:
        rid, group, declared = r["region_id"], r.get("region_group"), r.get("parent_region_id")
        if rid == ROOT_REGION_ID:
            parents[rid] = None
        elif rid in (DOG_ID, BACKGROUND_ID):
            if declared not in (None, ROOT_REGION_ID):
                raise ValueError(f"{rid}: unexpected parent_region_id {declared!r}")
            parents[rid] = ROOT_REGION_ID
        elif group == PARTITION_GROUP:
            if declared not in (None, DOG_ID):
                raise ValueError(f"{rid}: unexpected parent_region_id {declared!r}")
            parents[rid] = DOG_ID
        else:
            if declared is None:
                raise ValueError(f"{rid}: no parent_region_id and not a base or partition region")
            parents[rid] = declared
    for rid, parent in parents.items():
        if parent is not None and parent not in parents:
            raise ValueError(f"{rid}: parent {parent!r} is not in the region catalog")
        seen, cur = set(), rid
        while cur is not None:
            if cur in seen:
                raise ValueError(f"cycle in the region hierarchy at {cur}")
            seen.add(cur)
            cur = parents[cur]
    roots = [rid for rid, p in parents.items() if p is None]
    if roots != [ROOT_REGION_ID]:
        raise ValueError(f"expected exactly one root region, found {roots}")
    return parents


def contains_edges(parents: dict[str, str | None]) -> list[dict]:
    """Region -> Region CONTAINS edges (the Painting -> Dog_ROI edge is added separately)."""
    return [{"parent": p, "child": c} for c, p in parents.items() if p is not None]


def main_ids(regions: list[dict]) -> set[str]:
    return {r["region_id"] for r in regions if not is_band(r)}


def band_ids(regions: list[dict]) -> set[str]:
    return {r["region_id"] for r in regions if is_band(r)}


def leaf_ids(regions: list[dict], parents: dict[str, str | None]) -> set[str]:
    """Main-hierarchy regions with no main-hierarchy child (bands never count as children)."""
    main = main_ids(regions)
    with_children = {parents[c] for c in main if parents[c] is not None}
    return main - with_children


def descendant_leaves(rid: str, parents: dict[str, str | None], leaves: set[str]) -> set[str]:
    out = set()
    for leaf in leaves:
        cur = leaf
        while cur is not None:
            if cur == rid:
                out.add(leaf)
                break
            cur = parents[cur]
    return out


def covers_rows(cells: pd.DataFrame, regions: list[dict], parents: dict[str, str | None]) -> pd.DataFrame:
    """Membership rows that become COVERS edges: main-hierarchy leaves plus the secondary bands."""
    keep = leaf_ids(regions, parents) | band_ids(regions)
    return cells[cells["region_id"].isin(keep)].reset_index(drop=True)


def check_cell_hierarchy(cells: pd.DataFrame, regions: list[dict], parents: dict[str, str | None],
                         n_cells: int) -> dict:
    """Stop-and-report checks on the full membership table. Raises RuntimeError on any failure.

    1. Each of the n_cells cells is in exactly one main-hierarchy leaf (bands excluded).
    2. Every non-leaf main region's stored cells equal the union of its leaves' cells,
       so the hierarchy agrees with the stored membership.
    """
    leaves = leaf_ids(regions, parents)
    leaf_rows = cells[cells["region_id"].isin(leaves)]
    per_cell = leaf_rows.groupby("grid_id").size()
    if len(per_cell) != n_cells or (per_cell != 1).any():
        raise RuntimeError(f"leaves do not partition the cells: {len(per_cell)} cells covered, "
                           f"{int((per_cell > 1).sum())} in 2+ leaves, expected {n_cells} cells in exactly 1")
    by_region = {rid: set(g["grid_id"]) for rid, g in cells.groupby("region_id")}
    for rid in main_ids(regions) - leaves:
        union = set()
        for leaf in descendant_leaves(rid, parents, leaves):
            union |= by_region.get(leaf, set())
        if by_region.get(rid, set()) != union:
            raise RuntimeError(f"{rid}: stored cells differ from the union of its leaves")
    return {"n_cells": int(len(per_cell)), "n_leaves": len(leaves), "leaves": sorted(leaves)}
