# Graph schema

This file describes every node label, relationship type and property of the released graph. Example
values come from the released graph. Where a single example is shown it is the cell
`cell_2mm_x1850_y1650` used in `cypher/examples/`.

Conventions:

- Labels are `PascalCase`, relationship types are `SCREAMING_SNAKE_CASE`, and property keys are
  `snake_case`. Units are part of the key where relevant (`_mm`, `_nm`, `_pct`).
- All coordinates are millimetres in the shared frame `NW-CRS-v1`. The origin is the top-left corner of
  the MA-XRF mosaic, `+x` points right and `+y` points **down**. See [GRID.md](GRID.md).
- A missing value is **omitted**. It is never stored as `null` or `0`, so a missing statistic never
  means zero.
- Pixel statistics are on the **0–255 display scale** of the source images. They are relative grey
  levels, not physical concentrations or reflectances.
- The graph contains no raw pixels, no per-cell image links and no interpretation of materials.

## 1. Overview

```mermaid
graph LR
    P["Painting<br/>(1)"]
    R["Region<br/>(16)"]
    G["Grid<br/>2 x 2 mm cell<br/>(73,125)"]
    E["Event<br/>one dataset<br/>(3)"]
    M["Measurement<br/>cell x technique<br/>(219,375)"]

    P -->|CONTAINS| R
    R -->|CONTAINS| R
    R -->|COVERS| G
    G ---|NEIGHBOUR_OF| G
    E -->|ANALYZES| P
    E -->|PRODUCES| M
    M -->|MEASURES| G
```

| Label | Count | Meaning |
|---|---:|---|
| `Painting` | 1 | The painting (inventory number `SK-C-5`) and the coordinate frame |
| `Region` | 16 | A named area: the dog area, the dog, its background, and sub-regions of the dog |
| `Grid` | 73,125 | One 2 × 2 mm cell of the whole-painting grid (only the dog area is loaded) |
| `Event` | 3 | One source dataset / imaging campaign: MA-XRF, RIS-SWIR, Visible Colour |
| `Measurement` | 219,375 | Statistics of one technique inside one cell (3 per cell) |
| **Total** | **292,520** | |

| Relationship | Pattern | Count | Properties |
|---|---|---:|---|
| `CONTAINS` | `(Painting)-[:CONTAINS]->(Region)`, `(Region)-[:CONTAINS]->(Region)` | 16 | none |
| `COVERS` | `(Region)-[:COVERS]->(Grid)` | 76,744 | none |
| `NEIGHBOUR_OF` | `(Grid)-[:NEIGHBOUR_OF]->(Grid)` | 145,700 | `axis`, `crosses_seam`, `in_corridor_any` |
| `ANALYZES` | `(Event)-[:ANALYZES]->(Painting)` | 3 | none |
| `PRODUCES` | `(Event)-[:PRODUCES]->(Measurement)` | 219,375 | none |
| `MEASURES` | `(Measurement)-[:MEASURES]->(Grid)` | 219,375 | none |
| **Total** | | **661,213** | |

![One cell and its neighbourhood](img/cell_neighbourhood.png)

## 2. Nodes

### 2.1 `Painting` (1 node)

| Key | Type | Example | Meaning |
|---|---|---|---|
| `painting_id` | String | `SK-C-5` | Unique ID: the Rijksmuseum inventory number |
| `title` | String | `The Night Watch` | Short display title |
| `crs_name` | String | `NW-CRS-v1` | Name of the coordinate frame used by every `_mm` value |
| `crs_width_mm` | Float | `4563.0` | Frame width in mm (9,126 MA-XRF pixels × 0.50 mm) |
| `crs_height_mm` | Float | `3821.5` | Frame height in mm (7,643 pixels × 0.50 mm) |
| `aat_uri` | String | `http://vocab.getty.edu/aat/300033618` | Getty AAT concept for the object type |
| `aat_label` | String | `paintings (visual works)` | Getty AAT preferred label |
| `museum_uri` | String | `https://id.rijksmuseum.nl/200107928` | The museum's Linked Art record for the painting |
| `museum_record_format` | String | `Linked Art JSON-LD (CIDOC-CRM)` | Format of the record at `museum_uri` |
| `museum_record_licence` | String | `CC0 1.0` | Licence of that metadata record (not of the images) |
| `museum_record_retrieved` | String | `2026-12-07` | ISO date on which the record was read |
| `neighbour_version` | String | `grid-neighbours-v1` | Version of the `NEIGHBOUR_OF` rule (section 3.3) |

The node points to the museum record instead of copying it, so catalogue facts such as maker,
materials, official titles and physical dimensions stay at `museum_uri`. `crs_width_mm` and
`crs_height_mm` describe the project frame (the MA-XRF mosaic). They are slightly larger than the
painted surface given in the museum record.

### 2.2 `Region` (16 nodes)

Common properties (all regions):

| Key | Type | Example | Meaning |
|---|---|---|---|
| `region_id` | String | `region_dog_head` | Unique ID, `region_<slug>` |
| `name` | String | `Head` | Display name |
| `description` | String | `65 x 45 cm test rectangle on the dog area` | Free-text definition |
| `cell_count` | Integer | `5897` | Number of cells in the region, **including all descendant regions** |
| `geometry_status` | String | `final` | `final` for every region in this release |
| `x_min_mm`, `y_min_mm` | Float | `3807.50`, `3103.20` | Top-left of the region's bounding box (mm) |
| `x_max_mm`, `y_max_mm` | Float | `3978.42`, `3292.74` | Bottom-right of the bounding box (mm) |
| `polygon_wkt_mm` | String | `POLYGON ((3382.000 3064.000, 4032.000 3064.000, ...))` | Outline as WKT in `NW-CRS-v1` mm |

Extra properties, only where they apply:

| Key | Type | On | Example | Meaning |
|---|---|---|---|---|
| `region_group` | String | the 13 sub-regions | `partition` | `partition` (the 7 parts of the dog), `half` (upper / lower half of head and body) or `band_secondary` (top-edge bands) |
| `parent_region_id` | String | halves and bands | `region_dog_head` | ID of the parent region (also expressed by `CONTAINS`) |
| `y_split_mm` | Float | head, body and their halves | `3197.97` | y of the split between upper and lower half. A cell is *upper* when its centre y < `y_split_mm` |
| `leg_side_convention` | String | the 4 legs | `viewer` | Left / right in the leg names follow the viewer's side, not the dog's own |
| `convention_note` | String | the 4 legs | `Left/right in the part names ...` | The same convention as a sentence |
| `distance_outline_version` | String | `region_dog` | `dog_regions_v3` | Outline version used for `Grid.distance_to_dog_border_mm` |
| `distance_outline_wkt_sha256` | String | `region_dog` | `e72ea052...c177` | SHA-256 of the stored `polygon_wkt_mm`, so a changed outline is detected |

The 16 regions and their place in the hierarchy:

| `region_id` | `name` (English) | Group | Parent | Cells | Leaf |
|---|---|---|---|---:|---|
| `region_dog_roi` | Dog_ROI (65 × 45 cm dog area) | | Painting | 73,125 | |
| `region_dog` | Dog | | Dog_ROI | 31,575 | |
| `region_dog_background` | Dog_Background | | Dog_ROI | 41,550 | yes |
| `region_dog_head` | Head | partition | Dog | 5,897 | |
| `region_dog_collar` | Collar | partition | Dog | 1,445 | yes |
| `region_dog_body` | Body | partition | Dog | 18,164 | |
| `region_dog_front_right_leg` | Front leg right (viewer's right) | partition | Dog | 1,660 | yes |
| `region_dog_front_left_leg` | Front leg left (viewer's left) | partition | Dog | 1,974 | yes |
| `region_dog_hind_right_leg` | Hind leg right (viewer's right) | partition | Dog | 1,110 | yes |
| `region_dog_hind_left_leg` | Hind leg left (viewer's left) | partition | Dog | 1,325 | yes |
| `region_dog_head_upper` | Head (upper half) | half | Head | 3,173 | yes |
| `region_dog_head_lower` | Head (lower half) | half | Head | 2,724 | yes |
| `region_dog_body_upper` | Body (upper half) | half | Body | 9,442 | yes |
| `region_dog_body_lower` | Body (lower half) | half | Body | 8,722 | yes |
| `region_dog_top_of_skull` | Top of skull (2.5 cm band) | band_secondary | Head | 1,195 | band |
| `region_dog_top_of_back` | Top of back (2.5 cm band) | band_secondary | Body | 2,424 | band |

The Dog outline and the division into parts, halves and bands were drawn for this project on the
visible-colour image only. Their source geometry is in `docs/figures/`.

![Region hierarchy](img/region_hierarchy.png)

### 2.3 `Grid` (73,125 nodes)

A `Grid` node only stores *where* a 2 × 2 mm cell is. The measured values are on `Measurement`.

| Key | Type | Example | Meaning |
|---|---|---|---|
| `grid_id` | String | `cell_2mm_x1850_y1650` | Permanent unique ID, `cell_2mm_x{gx:04d}_y{gy:04d}` |
| `gx` | Integer | `1850` | Column index, `x_min_mm / 2`. Range 0–2281 over the whole painting, 1691–2015 in this release |
| `gy` | Integer | `1650` | Row index, `y_min_mm / 2`. Range 0–1910 over the whole painting, 1532–1756 in this release |
| `x_min_mm` | Float | `3700.0` | Left edge (mm, inclusive) |
| `y_min_mm` | Float | `3300.0` | Top edge (mm, inclusive) |
| `x_max_mm` | Float | `3702.0` | Right edge (mm, exclusive) |
| `y_max_mm` | Float | `3302.0` | Bottom edge (mm, exclusive) |
| `size_mm` | Float | `2.0` | Edge length (mm) |
| `is_edge_padded` | Boolean | `false` | `true` only for the padded last column / row of the whole-painting grid. All cells in this release are `false` |
| `distance_to_dog_border_mm` | Float | `44.40` | Signed distance (mm) from the cell centre `(x_min_mm + 1, y_min_mm + 1)` to the Dog outline: **positive inside**, negative outside. Range in this release: −148.70 to 108.38 |

The 10 × 10 mm block of a cell is not stored. Compute it as `gx / 5`, `gy / 5` (integer division).

Dog membership counts every cell whose 2 × 2 mm square touches the Dog polygon, so a Dog cell can have
a slightly negative `distance_to_dog_border_mm`. In this release 870 Dog cells do, all between −1.40 mm
and 0 (less than half a cell diagonal, 1.41 mm). No Dog_Background cell has a positive distance. Use the
distance as a filter for border bands, for example
`MATCH (g:Grid) WHERE 2.0 <= g.distance_to_dog_border_mm <= 10.0`.

### 2.4 `Event` (3 nodes)

One node per source dataset. Each event lists the provenance of its measurements and how its images
were aligned onto `NW-CRS-v1`.

| `event_id` | `name` | `technique_code` | `dataset_id` | Source |
|---|---|---|---|---|
| `event_maxrf_MAB9PV` | MA-XRF | `MAXRF` | `MAB9PV` | `https://doi.org/10.82382/RIJKS_RD/MAB9PV` |
| `event_risswir_Y0FDLX` | RIS-SWIR | `RISSWIR` | `Y0FDLX` | `https://doi.org/10.82382/RIJKS_RD/Y0FDLX` |
| `event_viscol_PJEZO` | Visible Colour | `VISCOL` | `PJEZO` | `https://iiif.micr.io/PJEZO` |

Identity and provenance:

| Key | Type | Example | Meaning |
|---|---|---|---|
| `event_id` | String | `event_maxrf_MAB9PV` | Unique ID, `event_<technique>_<dataset_id>` |
| `name` | String | `MA-XRF` | Short technique name |
| `technique` | String | `Macro X-ray Fluorescence` | Full technique name (`Reflectance Imaging Spectroscopy (SWIR)`, `Visible Colour Photography`) |
| `technique_code` | String | `MAXRF` | Short code, also stored on every `Measurement` |
| `aat_uri` | String | `http://vocab.getty.edu/aat/300438508` | Getty AAT concept for the technique |
| `aat_label` | String | `macro x-ray fluorescence` | Getty AAT preferred label (`short-wave infrared spectroscopy`, `color photography`) |
| `dataset_id` | String | `MAB9PV` | Source dataset identifier |
| `dataset_url` | String | `https://doi.org/10.82382/RIJKS_RD/MAB9PV` | Dataset DOI, or the IIIF image service for `PJEZO` |
| `license` | String | `CC BY 4.0` | Dataset licence, only where the source states one (MA-XRF, RIS-SWIR) |
| `authors` | List<String> | | Dataset creators as listed in the dataset README (MA-XRF, RIS-SWIR). The official citations are in [NOTICE.md](../NOTICE.md) |
| `instrument` | String | `Bruker M6 Jetstream` | Instrument, where the README states it (MA-XRF) |
| `date_start`, `date_end` | Date | `2019-07-08`, `2019-10-31` | Acquisition period from the README (MA-XRF, RIS-SWIR) |
| `source_pixel_size_mm` | Float | `0.5` | Native pixel size: `0.5` (MA-XRF), `0.158` (RIS-SWIR), `0.3` (Visible Colour) |
| `source_files` | List<String> | `["data/raw/maxrf/SK-C-5_MAXRF_GLUED_500um_35ms_ArK_20250818.png", ...]` | Source file names (repository-relative), or the IIIF service URL |
| `source_file_count` | Integer | `31` | Number of source files: 31, 2 and 1 |
| `value_scale` | String | `relative 8-bit display grey level 0-255` | What the 0–255 values are |

Technique-specific lists:

| Key | Type | On | Value |
|---|---|---|---|
| `stretched_maps` | List<String> | MA-XRF | 16 maps distributed with a levels stretch: `as_k`, `ba_l`, `ca_k`, `cd_l`, `cl_k`, `co_k`, `cr_k`, `cu_k`, `fe_k`, `hg_l`, `hg_m`, `k_k`, `mn_k`, `ni_k`, `ti_k`, `zn_k` |
| `unstretched_maps` | List<String> | MA-XRF | 12 maps without a stretch: `ar_k`, `bi_l`, `pb_l`, `pb_m`, `p_k`, `rh_k`, `rh_l`, `se_k`, `s_k`, `sn_k`, `sn_l`, `sr_k` |
| `quality_maps` | List<String> | MA-XRF | 3 fit-quality maps: `chisq`, `continuum`, `y_si_k` |
| `levels_ranges` | List<String> | MA-XRF | Levels range per stretched map as given in the file name, e.g. `ca_k:0-100`, `cu_k:0-230` |
| `channel_wavelengths_nm` | List<Integer> | RIS-SWIR | `[1603, 1201, 1040, 2100, 1501, 1099]`: wavelength (nm) of each loaded channel |

Alignment (co-registration) onto `NW-CRS-v1`:

| Key | Type | Example | Meaning |
|---|---|---|---|
| `registration_qc_status` | String | `pass` | `reference` (MA-XRF defines the frame), `pass` or `provisional` |
| `registration_transform_type` | String | `tps` | `reference`, or `tps` (one global thin-plate spline) |
| `registration_rmse_mm` | Float | `1.30` | Root-mean-square error (mm) on held-out tie points. Omitted for MA-XRF |
| `registration_tie_point_count` | Integer | `271` | Tie points used. Omitted for MA-XRF |
| `registration_matrix` | List<Float> | `[0.3019, 0.0019, 86.42, ...]` | 3 × 3 row-major matrix, source pixel → mm. For `tps` this is the affine baseline. Omitted for MA-XRF |

Values in this release:

| Event | `registration_qc_status` | `registration_rmse_mm` | `registration_tie_point_count` |
|---|---|---:|---:|
| MA-XRF | `reference` | | |
| RIS-SWIR | `provisional` (limit for `pass`: ≤ 1.0 mm) | 1.015 | 733 |
| Visible Colour | `pass` (limit: ≤ 1.5 mm) | 1.301 | 271 |

### 2.5 `Measurement` (219,375 nodes)

One node per cell and technique. All statistics describe the source pixels that fall inside the
2 × 2 mm cell after alignment.

Common keys:

| Key | Type | Example | Meaning |
|---|---|---|---|
| `measurement_id` | String | `cell_2mm_x1850_y1650__VISCOL__PJEZO` | Unique ID, `<grid_id>__<technique_code>__<dataset_id>` |
| `technique_code` | String | `VISCOL` | Same code as the producing `Event` |
| `grid_id` | String | `cell_2mm_x1850_y1650` | Copy of the measured cell's ID, for fast lookups |

Statistic keys are `<prefix>_<statistic>`:

| Technique | Prefixes | Statistics | Keys | Properties per node |
|---|---|---|---:|---:|
| `MAXRF` | the 31 maps above (`ar_k` … `zn_k`, `chisq`, `continuum`, `y_si_k`) | `mean`, `median`, `min`, `max`, `std`, `nonzero_pct` | 186 | 189 |
| `RISSWIR` | `w1603`, `w1201`, `w1040`, `w2100`, `w1501`, `w1099` (wavelength in nm) | `mean`, `median`, `min`, `max`, `std` | 30 | 33 |
| `VISCOL` | `r`, `g`, `b` | `mean`, `median`, `min`, `max`, `std` | 15 | 18 |

| Statistic | Type | Meaning |
|---|---|---|
| `_mean` | Float | Mean pixel value in the cell (0–255) |
| `_median` | Float | Median pixel value |
| `_min`, `_max` | Integer | Lowest and highest pixel value |
| `_std` | Float | Population standard deviation (ddof = 0) |
| `_nonzero_pct` | Float | Percentage (0–100) of pixels with a value above 0. MA-XRF only |

Example values for `cell_2mm_x1850_y1650`:

| Key | Value |
|---|---|
| `r_mean`, `g_mean`, `b_mean` (VISCOL) | 55.90, 39.90, 26.90 |
| `r_min`, `r_max` (VISCOL) | 48, 64 |
| `w1603_mean`, `w1603_max` (RISSWIR) | 99.36, 117 |
| `pb_l_mean`, `ca_k_mean` (MAXRF) | 76.06, 77.06 |
| `fe_k_nonzero_pct` (MAXRF) | 100.0 |

The complete list of the 231 statistic keys is in
[`src/night_watch_kg/stat_keys_appendix_a.md`](../src/night_watch_kg/stat_keys_appendix_a.md).

## 3. Relationships

### 3.1 `CONTAINS`: the region tree

`(Painting)-[:CONTAINS]->(Dog_ROI)` is the only edge from the painting to a region. The other 15
`(Region)-[:CONTAINS]->(Region)` edges form a tree (one parent per region, no cycles):
Dog_ROI → Dog and Dog_Background; Dog → the 7 parts; head and body → their upper and lower halves and
their secondary band.

### 3.2 `COVERS`: which cells a region holds

`(Region)-[:COVERS]->(Grid)` starts only at **leaf** regions of the main hierarchy: the 4 halves, the
collar, the 4 legs and Dog_Background. Each of the 73,125 cells has exactly one such edge (73,125 edges).
To find all cells of a larger region, walk down the tree:

```cypher
MATCH (:Region {name: 'Dog'})-[:CONTAINS*0..]->(leaf:Region)-[:COVERS]->(g:Grid)
WHERE coalesce(leaf.region_group, '') <> 'band_secondary'
RETURN count(DISTINCT g);   // 31575
```

The two secondary bands (`region_group = 'band_secondary'`) overlap the halves of their parent. They
have their own `COVERS` edges (1,195 + 2,424 = 3,619) and are excluded when counting cells of a larger
region, so that no cell is counted twice.

### 3.3 `NEIGHBOUR_OF`: 4-connected cells

One relationship per pair of cells that share an edge (left/right or up/down, no diagonals). It is
stored from the lower index to the higher index, so **always query it undirected**:
`(g:Grid)-[:NEIGHBOUR_OF]-(n:Grid)`. Every adjacent pair in the 325 × 225 dog area is stored:
324 × 225 + 325 × 224 = 145,700. Corner cells have 2 neighbours, edge cells 3 and interior cells 4.

| Key | Type | Example | Meaning |
|---|---|---|---|
| `axis` | String | `x` | `x` for a left/right pair, `y` for an up/down pair |
| `crosses_seam` | Boolean | `false` | `true` when the two cell centres lie on opposite sides of the vertical line `x = 3785.0` mm or the horizontal line `y = 3241.5` mm (mosaic seams in the dog area). 550 pairs |
| `in_corridor_any` | Boolean | `false` | `true` when either cell centre is within 10 mm of one of those lines. 11,738 pairs |

### 3.4 `ANALYZES`, `PRODUCES`, `MEASURES`: provenance

`(Event)-[:ANALYZES]->(Painting)` links each dataset to the painting. `(Event)-[:PRODUCES]->(Measurement)`
and `(Measurement)-[:MEASURES]->(Grid)` connect each statistic to its source dataset and its cell. Each
cell has exactly three measurements, one per event.

## 4. Constraints and indexes

Created by [`cypher/constraints.cypher`](../cypher/constraints.cypher) and included in the dump
(Neo4j 5 Community Edition):

| Name | Type | On |
|---|---|---|
| `painting_id_unique` | uniqueness | `Painting.painting_id` |
| `region_id_unique` | uniqueness | `Region.region_id` |
| `grid_id_unique` | uniqueness | `Grid.grid_id` |
| `event_id_unique` | uniqueness | `Event.event_id` |
| `meas_id_unique` | uniqueness | `Measurement.measurement_id` |
| `region_name` | range index | `Region.name` |
| `event_technique` | range index | `Event.technique_code` |
| `grid_position` | range index | `Grid.gx`, `Grid.gy` |
| `meas_technique` | range index | `Measurement.technique_code` |
| `meas_grid` | range index | `Measurement.grid_id` |

Community Edition has no property-existence constraints. Required properties are checked by the loader
and by [`cypher/validate.cypher`](../cypher/validate.cypher).
