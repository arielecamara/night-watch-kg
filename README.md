# night-watch-kg

A Neo4j knowledge graph of the dog area in *The Night Watch* (Rijksmuseum, inventory number SK-C-5), built
from open Rijksmuseum research data and laid out on a permanent 2 mm grid that covers the whole painting.

Three open imaging datasets of the painting, MA-XRF element maps, RIS-SWIR false-colour images and the
public visible-colour photograph, are aligned onto one shared millimetre frame, `NW-CRS-v1`. The frame is
divided into 2 × 2 mm cells. Each cell in the 65 × 45 cm dog area (73,125 cells) is a `Grid` node with
one `Measurement` node per technique. A measurement holds summary statistics (mean, median, min, max,
standard deviation and, for MA-XRF, the share of non-zero pixels) of the pixel values inside that cell.
Regions (the dog area, the dog, its background, and a division of the dog into body parts made for this
project) form a hierarchy above the cells, and neighbouring cells are linked to each other.

This release is graph-first. The repository holds the code that built the graph, the Cypher schema,
example queries and the documentation. The finished graph comes as a Neo4j dump (`neo4j.dump`, about
107 MB) and as a ready-made Docker image (about 464 MB compressed download). The dump is attached to
the GitHub Release. The graph stores derived per-cell statistics only. It holds no raw pixels and no
interpretation of materials.

## Quick start (one command)

Requirements: Docker. The image has the finished graph inside (about 464 MB compressed download).
Choose your own password (at least 8 characters); nothing secret is stored in the image.

```bash
docker run -d --name night-watch-kg -p 127.0.0.1:7474:7474 -p 127.0.0.1:7687:7687 -e NEO4J_AUTH=neo4j/<your-password> ghcr.io/arielecamara/night-watch-kg:v1.0.0
```

Then open http://localhost:7474 and log in as `neo4j` with your password. The graph is in the default
`neo4j` database. Changes are kept inside the container: `docker rm -f night-watch-kg` removes it, and
the next `docker run` starts again from the original graph.

The second option, loading the dump (about 107 MB) with Docker Compose, is described under
[Quick start (load the dump with Docker Compose)](#quick-start-load-the-dump-with-docker-compose).

| | |
|---|---|
| ![Dog area on the 2 mm grid, coloured by leaf region](docs/img/dog_regions_grid.png) | ![Region hierarchy](docs/img/region_hierarchy.png) |
| *Dog area on the 2 mm grid. Each cell is coloured by the leaf region that covers it.* | *The region hierarchy (`CONTAINS`) with cell counts.* |
| ![One MA-XRF map per 2 mm cell and per 10 mm block](docs/img/measurement_map_pb_l.png) | ![One cell and its neighbourhood](docs/img/cell_neighbourhood.png) |
| *One MA-XRF statistic (`pb_l_mean`) per 2 mm cell, and averaged per 10 mm block in Cypher.* | *One cell: its 4 neighbours, its leaf region, its 3 measurements and their events.* |

## Graph at a glance

| Nodes | Count | Relationships | Count |
|---|---:|---|---:|
| `Painting` | 1 | `CONTAINS` (region tree) | 16 |
| `Region` | 16 | `COVERS` (region → cell) | 76,744 |
| `Grid` (2 × 2 mm cell) | 73,125 | `NEIGHBOUR_OF` (cell ↔ cell, 4-connected) | 145,700 |
| `Event` (one per dataset) | 3 | `ANALYZES` (event → painting) | 3 |
| `Measurement` (cell × technique) | 219,375 | `PRODUCES` (event → measurement) | 219,375 |
| | | `MEASURES` (measurement → cell) | 219,375 |
| **Total** | **292,520** | **Total** | **661,213** |

Full description: [docs/GRAPH_SCHEMA.md](docs/GRAPH_SCHEMA.md). Grid and coordinate frame:
[docs/GRID.md](docs/GRID.md).

## Quick start (load the dump with Docker Compose)

Requirements: Docker with Docker Compose, and about 2 GB of free disk space. Python 3.12 is only needed for
the tests and the figure script. The commands below work in bash and in PowerShell.

1. **Clone** the repository and enter it.

   ```bash
   git clone https://github.com/arielecamara/night-watch-kg.git
   cd night-watch-kg
   ```

2. **Create `.env`.** Copy `.env.example` to `.env`, then replace the placeholder `NEO4J_PASSWORD`
   with a password of your own. `.env` is git-ignored. Never commit it.

   ```bash
   cp .env.example .env
   ```

3. **Start Neo4j** (Neo4j 5.26 Community, ports bound to `127.0.0.1` only):

   ```bash
   docker compose up -d
   ```

   This creates the container `night-watch-kg-neo4j` and its data volume. The first start sets the
   password from `.env`.

4. **Load the dump.** Download `neo4j.dump` (about 107 MB) from the GitHub Release into a folder
   `release-assets/` in the repository root (git-ignored). Stop the database, load the dump, then start
   it again:

   ```bash
   docker compose stop neo4j
   docker compose run --rm -v "$PWD/release-assets:/backups" neo4j \
     neo4j-admin database load neo4j --from-path=/backups --overwrite-destination=true
   docker compose start neo4j
   ```

   In PowerShell, put the `docker compose run ...` command on one line, or end the first line with a
   backtick (`` ` ``) instead of `\`.

   > **Warning:** `--overwrite-destination=true` **replaces the database named `neo4j`** in this
   > Compose project's data volume. Anything already stored in that database is deleted and cannot be
   > recovered. Run this only on a Neo4j instance you set up for this project. The load needs the
   > database to be stopped, which is why `stop` comes first.

5. **Open Neo4j Browser** at <http://localhost:7474> and log in as `neo4j` with the password from your
   `.env`. Check the load:

   ```cypher
   MATCH (n) WITH count(n) AS nodes MATCH ()-[r]->() RETURN nodes, count(r) AS relationships;
   // expected: 292520 nodes, 661213 relationships
   ```

6. **Run the example queries** in [`cypher/examples/`](cypher/examples/). Paste a file into Neo4j Browser
   and set the parameter first where the header asks for one, for example
   `:param grid_id => 'cell_2mm_x1850_y1650'`.

   | File | What it shows |
   |---|---|
   | `01_one_cell.cypher` | Geometry, border distance, covering region and techniques of one cell |
   | `02_region_hierarchy.cypher` | The `CONTAINS` tree from the painting down to the leaf regions |
   | `03_neighbours.cypher` | The 4-connected neighbours of one cell, with seam flags |
   | `04_subregion_summary.cypher` | Cell counts and mean visible-colour values per dog sub-region |
   | `05_measurement_lookup.cypher` | The three measurements of one cell and the events that produced them |

   [`cypher/validate.cypher`](cypher/validate.cypher) contains read-only checks of the loaded graph
   (counts, hierarchy, neighbours, border distance).

### Example result

Output of `04_subregion_summary.cypher` on the released graph. `catalog_cells` is the `cell_count` stored
on the region, and `graph_cells` is the number of cells reached through the graph. `mean_r`, `mean_g` and
`mean_b` are visible-colour means on the 0–255 display scale.

| `region_id` | `name` | `region_group` | `parent_region_id` | `catalog_cells` | `graph_cells` | `mean_r` | `mean_g` | `mean_b` |
|---|---|---|---|---:|---:|---:|---:|---:|
| region_dog_top_of_back | Top of back | band_secondary | region_dog_body | 2424 | 2424 | 51.62 | 34.74 | 21.21 |
| region_dog_top_of_skull | Top of skull | band_secondary | region_dog_head | 1195 | 1195 | 56.59 | 39.72 | 23.74 |
| region_dog_body_lower | Body (lower half) | half | region_dog_body | 8722 | 8722 | 55.57 | 38.76 | 24.39 |
| region_dog_body_upper | Body (upper half) | half | region_dog_body | 9442 | 9442 | 52.17 | 34.97 | 21.55 |
| region_dog_head_lower | Head (lower half) | half | region_dog_head | 2724 | 2724 | 55.38 | 39.0 | 24.3 |
| region_dog_head_upper | Head (upper half) | half | region_dog_head | 3173 | 3173 | 58.21 | 41.02 | 24.6 |
| region_dog_body | Body | partition | | 18164 | 18164 | 53.8 | 36.79 | 22.91 |
| region_dog_collar | Collar | partition | | 1445 | 1445 | 60.7 | 42.15 | 24.9 |
| region_dog_front_left_leg | Front leg left | partition | | 1974 | 1974 | 57.92 | 41.07 | 25.88 |
| region_dog_front_right_leg | Front leg right | partition | | 1660 | 1660 | 66.83 | 48.92 | 29.55 |
| region_dog_head | Head | partition | | 5897 | 5897 | 56.9 | 40.09 | 24.46 |
| region_dog_hind_left_leg | Hind leg left | partition | | 1325 | 1325 | 56.44 | 39.53 | 24.85 |
| region_dog_hind_right_leg | Hind leg right | partition | | 1110 | 1110 | 60.97 | 44.31 | 29.02 |

Right / left in the leg names is the viewer's side, not the dog's own anatomical side. The table is
regenerated by `scripts/make_doc_images.py` into `docs/img/example_query_04.md`.

## Repository layout

```text
.
├── README.md, NOTICE.md, LICENSE   this file, data credits, EUPL-1.2 licence text
├── Dockerfile                      builds the ready-made image with the graph baked in
├── .dockerignore                   limits the Docker build context to the dump
├── docker-compose.yml              local Neo4j 5.26 Community (127.0.0.1:7474 and :7687)
├── .env.example                    template for the git-ignored .env (connection settings, password)
├── requirements.txt, pytest.ini    pinned Python dependencies, test configuration
├── cypher/
│   ├── constraints.cypher          uniqueness constraints and range indexes (idempotent)
│   ├── validate.cypher             read-only post-load checks
│   └── examples/                   five starter queries
├── docs/
│   ├── GRAPH_SCHEMA.md             labels, relationships, properties, units, examples
│   ├── GRID.md                     the NW-CRS-v1 frame and the 2 mm grid
│   ├── figures/                    region geometry sources (Dog outline, sub-region cut lines)
│   └── img/                        README figures (built by scripts/make_doc_images.py)
├── scripts/
│   └── make_doc_images.py          rebuilds docs/img/ from the live graph (read-only)
├── src/night_watch_kg/             the pipeline that built the graph (grid, registration, statistics,
│                                   regions, hierarchy, neighbours, border distance, loader, validation)
└── tests/                          pytest suite
```

The pipeline modules (`python -m night_watch_kg.<module>`) need the raw source datasets under `data/`.
That folder is git-ignored and not part of this release, so they are there to document how the graph was
built. You do not need them to use the graph: the ready-made image or the dump is enough.

## Running the tests

```bash
python -m venv .venv
# bash: source .venv/bin/activate     PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest
```

Tests marked `neo4j` connect to the database configured in `.env` and are skipped when it cannot be
reached. Some live tests also need the git-ignored `data/` tables and are skipped without them. One
test checks that no tracked file contains personal data or machine paths.

## Rebuilding the figures

With the graph loaded and `.env` in place:

```bash
python scripts/make_doc_images.py
```

The script only reads from the database (read-only sessions). It never prints the password, and it
overwrites the files in `docs/img/`.

## Licence and data credits

- **Code** (Python, Cypher, scripts and tests) is licensed under the
  [European Union Public Licence v. 1.2 (EUPL-1.2)](LICENSE).
- **Data:** the graph is derived from open Rijksmuseum datasets, the museum's IIIF image of the painting
  and its Linked Art record, plus Getty AAT concept URIs. Each source keeps its own licence. See
  [NOTICE.md](NOTICE.md) for the required citations and licences.
