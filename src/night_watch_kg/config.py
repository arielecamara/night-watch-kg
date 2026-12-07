"""Project paths, NW-CRS-v1 constants, and Neo4j connection settings.

Secrets come from the git-ignored .env file. Paths are resolved from the
repository root; machine-absolute locations are never stored here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[2]
CYPHER_DIR = REPO_ROOT / "cypher"
CONSTRAINTS_FILE = CYPHER_DIR / "constraints.cypher"
DOCS_DIR = REPO_ROOT / "docs"
DATA_RAW_DIR = REPO_ROOT / "data" / "raw"
DATA_PROCESSED_DIR = REPO_ROOT / "data" / "processed"
GRID_PARQUET = DATA_PROCESSED_DIR / "grids" / "grid_cells_2mm.parquet"
PLACEHOLDER_PASSWORD = "change-me-local-only"

# ---------------------------------------------------------------------------
# NW-CRS-v1 (docs/GRAPH_SCHEMA.md)
# Origin is the top-left of the MA-XRF mosaic; +x right, +y down.
# ---------------------------------------------------------------------------
CRS_NAME = "NW-CRS-v1"
CRS_WIDTH_PX = 9126
CRS_HEIGHT_PX = 7643
MM_PER_PX = 0.50
CRS_WIDTH_MM = 4563.0  # 9126 * 0.50
CRS_HEIGHT_MM = 3821.5  # 7643 * 0.50
CELL_SIZE_MM = 2.0
MACRO_BLOCK_CELLS = 5  # 10 mm parent block = 5 x 5 cells of 2 mm

# Whole-painting padded grid (Decision 3): right remainder 1.0 mm, bottom 1.5 mm.
# gx range 0-2281, gy range 0-1910 (docs/GRAPH_SCHEMA.md).
N_GX_CANVAS = 2282
N_GY_CANVAS = 1911

GRID_ID_TEMPLATE = "cell_2mm_x{gx:04d}_y{gy:04d}"
GRID_COLUMNS = (
    "grid_id",
    "gx",
    "gy",
    "x_min_mm",
    "y_min_mm",
    "x_max_mm",
    "y_max_mm",
    "size_mm",
    "is_edge_padded",
)

# ---------------------------------------------------------------------------
# Dog_ROI in NW-CRS-v1.
# IIIF dog-crop placement (docs/GRAPH_SCHEMA.md):
#   provisional crop box x in [3330.0, 4160.0) mm, y in [2820.0, 3600.0) mm.
# Decision 1 rectangle (docs/figures/dog_regions_draft.json): 65 x 45 cm
# at crop-relative x in [5, 70] cm, y in [25, 70] cm.
# M2a used the provisional crop origin plus those crop-relative centimetres.
# M2b locked the rectangle after the approved viscol TPS (see dog_roi_bounds_mm).
# ---------------------------------------------------------------------------
DOG_CROP_PROVISIONAL_X_MIN_MM = 3330.0
DOG_CROP_PROVISIONAL_Y_MIN_MM = 2820.0
DOG_ROI_CROP_X_MIN_CM = 5.0
DOG_ROI_CROP_X_MAX_CM = 70.0
DOG_ROI_CROP_Y_MIN_CM = 25.0
DOG_ROI_CROP_Y_MAX_CM = 70.0
DOG_ROI_WIDTH_MM = 650.0
DOG_ROI_HEIGHT_MM = 450.0
DOG_ROI_N_GX = 325
DOG_ROI_N_GY = 225
DOG_ROI_N_CELLS = 73125
COVERS_N_ROWS = 146250  # Dog_ROI + Dog + Dog_Background memberships

# IIIF dog crop (level-0 PJEZO pixels) and the published IIIF scale used by
# the draft centimetre ruler.
DOG_CROP_ORIGIN_PX = (10690, 8997)
DOG_CROP_SIZE_PX = (2636, 2431)
IIIF_DRAFT_MM_PER_PX = 0.30

DRAFT_REGIONS_FILE = DOCS_DIR / "figures" / "dog_regions_draft.json"  # archived draft (kept unchanged)
# Approved Dog outline v3 (2026-12-04): visible colour only, crop pixels, geometry_status = final.
DOG_POLYGON_FILE = DOCS_DIR / "figures" / "dog_regions_v3.json"
# Frozen Dog sub-regions v1 (2026-12-04): visible colour only.
SUBREGION_SOURCE_FILE = DOCS_DIR / "figures" / "dog_subregions_v1.json"
SUBREGIONS_JSON = DATA_PROCESSED_DIR / "regions" / "subregions_v1.json"
SUBREGION_COVERS_PARQUET = DATA_PROCESSED_DIR / "regions" / "subregion_covers_v1.parquet"
SUBREGION_N_REGIONS = 13
# Frozen 2026-12-04 (visible colour geometry only).
SUBREGION_EXPECTED_COUNTS = {
    "region_dog_head": 5897,
    "region_dog_collar": 1445,
    "region_dog_front_right_leg": 1660,
    "region_dog_front_left_leg": 1974,
    "region_dog_hind_right_leg": 1110,
    "region_dog_hind_left_leg": 1325,
    "region_dog_body": 18164,
    "region_dog_head_upper": 3173,
    "region_dog_head_lower": 2724,
    "region_dog_body_upper": 9442,
    "region_dog_body_lower": 8722,
    "region_dog_top_of_skull": 1195,
    "region_dog_top_of_back": 2424,
}
SUBREGION_COVERS_N_ROWS = 59255  # sum of SUBREGION_EXPECTED_COUNTS
# Graph totals after the 13 sub-region nodes are loaded (base 3 regions unchanged).
N_REGION_NODES = 3 + SUBREGION_N_REGIONS  # 16
# Hierarchy (Option A, 2026-12-06): CONTAINS is a tree of 16 edges (Painting -> Dog_ROI plus 15 Region -> Region);
# COVERS goes only from main-hierarchy leaves (73,125 cells, one each) and from the 2 secondary bands.
N_CONTAINS = N_REGION_NODES  # 16
COVERS_N_ROWS_TOTAL = COVERS_N_ROWS + SUBREGION_COVERS_N_ROWS  # 205,505 rows in the membership tables (not graph edges)
SUBREGION_BAND_COVERS_N_ROWS = (SUBREGION_EXPECTED_COUNTS["region_dog_top_of_skull"]
                                + SUBREGION_EXPECTED_COUNTS["region_dog_top_of_back"])  # 3,619
N_COVERS_RELS = 73_125 + SUBREGION_BAND_COVERS_N_ROWS  # 76,744 COVERS edges in the graph
N_NODES_TOTAL = 292_507 + SUBREGION_N_REGIONS  # 292,520
N_NEIGHBOUR_RELS = 145_700  # 4-connected NEIGHBOUR_OF: 324*225 + 325*224 (tag graph-neighbours-v1)
N_RELS_TOTAL = N_CONTAINS + N_COVERS_RELS + 3 + 2 * 219_375 + N_NEIGHBOUR_RELS  # 661,213
DOG_POLYGON_DENSIFY_PX = 20.0  # densify straight crop-px edges before the non-linear TPS
DOG_GEOMETRY_STATUS = "final"
DOG_N_CELLS = 31575
DOG_BACKGROUND_N_CELLS = 41550
REGIONS_JSON = DATA_PROCESSED_DIR / "regions" / "regions.json"
REGION_CELLS_PARQUET = DATA_PROCESSED_DIR / "regions" / "region_cells.parquet"
QC_DOG_REGIONS_PNG = DATA_PROCESSED_DIR / "qc" / "qc_dog_regions_nwcrsv1.png"

REGION_COLUMNS = (
    "region_id",
    "name",
    "description",
    "cell_count",
    "geometry_status",
    "x_min_mm",
    "y_min_mm",
    "x_max_mm",
    "y_max_mm",
    "polygon_wkt_mm",
)
REGION_CELL_COLUMNS = ("region_id", "grid_id")

# Locked in M2b (2026-12-03) after the approved global viscol TPS.
# The Decision 1 origin (5 cm, 25 cm) on the crop projects to
# ~(3382.13, 3064.35) mm and snaps down onto the 2 mm grid.
# Provisional M2a bounds were (3380.0, 3070.0, 4030.0, 3520.0):
# a shift of +2.0 mm in x and -6.0 mm in y (more than one 2 mm cell).
DOG_ROI_X_MIN_MM = 3382.0
DOG_ROI_Y_MIN_MM = 3064.0
DOG_ROI_X_MAX_MM = 4032.0
DOG_ROI_Y_MAX_MM = 3514.0


def dog_roi_bounds_mm_provisional() -> tuple[float, float, float, float]:
    """Return (x_min_mm, y_min_mm, x_max_mm, y_max_mm) for the M2a Dog ROI.

    Crop-relative centimetres are applied as millimetre offsets from the
    provisional section 1.3 crop origin. M2b will replace these bounds after
    the verified M3 IIIF transform is fitted.
    """
    x_min = DOG_CROP_PROVISIONAL_X_MIN_MM + DOG_ROI_CROP_X_MIN_CM * 10.0
    y_min = DOG_CROP_PROVISIONAL_Y_MIN_MM + DOG_ROI_CROP_Y_MIN_CM * 10.0
    x_max = DOG_CROP_PROVISIONAL_X_MIN_MM + DOG_ROI_CROP_X_MAX_CM * 10.0
    y_max = DOG_CROP_PROVISIONAL_Y_MIN_MM + DOG_ROI_CROP_Y_MAX_CM * 10.0
    return (x_min, y_min, x_max, y_max)


def dog_roi_bounds_mm() -> tuple[float, float, float, float]:
    """Locked (x_min_mm, y_min_mm, x_max_mm, y_max_mm) after the M3 viscol TPS."""
    return (DOG_ROI_X_MIN_MM, DOG_ROI_Y_MIN_MM, DOG_ROI_X_MAX_MM, DOG_ROI_Y_MAX_MM)


@dataclass(frozen=True)
class Neo4jSettings:
    uri: str
    user: str
    password: str = field(repr=False)  # never shown in repr/logs


def load_neo4j_settings(env_file: Path | None = None) -> Neo4jSettings:
    """Read settings from .env (or env_file); real environment variables win."""
    path = env_file if env_file is not None else REPO_ROOT / ".env"
    values = dotenv_values(path) if path.exists() else {}

    def get(key: str, default: str | None = None) -> str | None:
        return os.environ.get(key) or values.get(key) or default

    password = get("NEO4J_PASSWORD")
    if not password or password == PLACEHOLDER_PASSWORD:
        raise RuntimeError("NEO4J_PASSWORD is not set. Copy .env.example to .env and set a local password.")
    return Neo4jSettings(
        uri=get("NEO4J_URI", "bolt://127.0.0.1:7687"),
        user=get("NEO4J_USER", "neo4j"),
        password=password,
    )
