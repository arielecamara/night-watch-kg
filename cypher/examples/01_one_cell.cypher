// Starter query 1: everything attached to one 2 x 2 mm Grid cell.
//
// Grid ids follow cell_2mm_x{gx:04d}_y{gy:04d} in NW-CRS-v1 (origin top-left of the MA-XRF mosaic).
// Only the 73,125 cells of the Dog_ROI are in the graph (gx 1691-2015, gy 1532-1756).
// In Neo4j Browser, set the parameter first:
//   :param grid_id => 'cell_2mm_x1850_y1650'
//
// Returns the cell geometry, its signed distance to the Dog outline (positive inside),
// the leaf region(s) that COVER it and the techniques that measured it.
MATCH (g:Grid {grid_id: $grid_id})
OPTIONAL MATCH (leaf:Region)-[:COVERS]->(g)
OPTIONAL MATCH (m:Measurement)-[:MEASURES]->(g)
RETURN g.grid_id                   AS grid_id,
       g.gx                        AS gx,
       g.gy                        AS gy,
       g.x_min_mm                  AS x_min_mm,
       g.y_min_mm                  AS y_min_mm,
       g.size_mm                   AS size_mm,
       g.distance_to_dog_border_mm AS distance_to_dog_border_mm,
       collect(DISTINCT leaf.name)         AS covering_regions,
       collect(DISTINCT m.technique_code)  AS techniques;
