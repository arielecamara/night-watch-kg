# The NW-CRS-v1 frame and the 2 mm grid

Every position in the graph is given in one shared millimetre frame, `NW-CRS-v1`, and every cell has a
permanent ID on a 2 mm grid that covers the whole painting. This file is the short version of the grid
specification. Node and property details are in [GRAPH_SCHEMA.md](GRAPH_SCHEMA.md).

## 1. Frame (`NW-CRS-v1`)

| Item | Value |
|---|---|
| Reference image | The stitched MA-XRF element maps of the whole painting (dataset `MAB9PV`) |
| Size in pixels | 9,126 × 7,643 (width × height) |
| Pixel size | 0.50 mm in x and y, as documented for the MA-XRF dataset |
| Size in mm | 4,563.0 × 3,821.5 mm (`Painting.crs_width_mm`, `Painting.crs_height_mm`) |
| Origin `(0, 0)` | Top-left corner of the top-left MA-XRF pixel |
| Axes | `+x` to the right, `+y` **downward** (image convention) |

A point `(x_mm, y_mm)` is the same physical spot for every technique. The MA-XRF pixel `(c, r)` covers
`x ∈ [0.5·c, 0.5·(c+1))` and `y ∈ [0.5·r, 0.5·(r+1))`. The RIS-SWIR images and the visible-colour IIIF image
were aligned onto this frame with a thin-plate spline fitted on tie points. The alignment fields and
the measured error of each technique are stored on its `Event` node.

The frame is a little larger than the painted surface given by the museum, because the MA-XRF mosaic
includes a narrow margin around the paint.

## 2. Cells and IDs

- A **cell** is a 2 × 2 mm square: 4 × 4 MA-XRF pixels, so cell edges always fall on pixel edges.
- Cell `(gx, gy)` covers `x ∈ [2·gx, 2·gx + 2)` and `y ∈ [2·gy, 2·gy + 2)` mm (lower edges included,
  upper edges excluded), so `gx = floor(x_mm / 2)` and `gy = floor(y_mm / 2)`.
- The whole painting has **2,282 × 1,911 = 4,360,902** cells: `gx` from 0 to 2281, `gy` from 0 to 1910.
- The ID is `cell_2mm_x{gx:04d}_y{gy:04d}`, for example `cell_2mm_x1850_y1650` for the cell whose
  top-left corner is at (3700.0, 3300.0) mm. The zero-padding keeps IDs sorted in numeric order.
- **Edge cells.** The frame width (4,563.0 mm) and height (3,821.5 mm) are not multiples of 2 mm. The
  last column (1.0 mm of real painting) and last row (1.5 mm) are padded to full cells and flagged
  `is_edge_padded = true`. Their statistics use only real pixels, and padding is never counted as 0.
  The dog area does not reach those edges, so every cell in this release has `is_edge_padded = false`.

The release loads only the **dog area** (`Dog_ROI`): 650 × 450 mm, from (3382.0, 3064.0) to
(4032.0, 3514.0) mm, which is 325 × 225 = **73,125** cells with `gx` 1691–2015 and `gy` 1532–1756.

## 3. 10 mm blocks

Five by five cells (25 cells, 10 × 10 mm) form a **block**. Block indices are `bx = floor(gx / 5)` and
`by = floor(gy / 5)`, so blocks are fixed to the frame: 457 × 383 = 175,031 blocks over the whole
painting. Blocks are **not stored** as nodes. Compute them in a query when you need a coarser view:

```cypher
MATCH (m:Measurement {technique_code: 'MAXRF'})-[:MEASURES]->(g:Grid)
RETURN g.gx / 5 AS bx, g.gy / 5 AS by, avg(m.pb_l_mean) AS pb_l_mean_10mm, count(*) AS cells;
```

The edges of the dog area are not on 10 mm lines, so the blocks along its border contain fewer than
25 loaded cells.

![One MA-XRF map per 2 mm cell and per 10 mm block](img/measurement_map_pb_l.png)

## 4. Full-cell rule

Cells are never split.

- **Rectangles.** If a region's boundary enters a cell without reaching the far edge of that cell, the
  whole cell is included (the region is expanded outward to whole cells). A boundary that lies exactly
  on a grid line does not pull in the next cell. The dog area's corner was snapped onto the grid in
  this way.
- **Outlines.** A cell whose 2 × 2 mm square touches the Dog outline counts as `Dog`. Every other cell
  of the dog area is `Dog_Background`, so there is no overlap and no unassigned cell.
- **Parts of the dog.** Each Dog cell belongs to exactly one of the seven parts. A cell touched by
  several parts goes to the part that overlaps it most, and a Dog cell touched by none goes to the
  nearest part. Upper and lower halves are decided by the cell
  centre, `(x_min_mm + 1, y_min_mm + 1)`.

![Dog area on the 2 mm grid, coloured by leaf region](img/dog_regions_grid.png)

## 5. Why the IDs are permanent

- The grid is defined over the **whole painting**, not over the dog area. A cell ID depends only on its
  position in `NW-CRS-v1`, not on which area was loaded or in what order.
- Loading another area later adds new `Grid` nodes with new IDs on the same grid. The existing 73,125
  IDs, and every `Measurement` ID built from them, stay the same.
- A new dataset becomes a new `Event` with new `Measurement` nodes on the **same** cells. The
  measurement ID contains the dataset ID (`<grid_id>__<technique_code>__<dataset_id>`), so a repeat scan
  with the same technique never collides with an existing one.
- New regions are new `Region` nodes with their own `COVERS` edges. Cell IDs do not change.
- The frame has a version (`NW-CRS-v1`). A different reference frame would get a new name instead of
  silently changing the meaning of existing coordinates.
