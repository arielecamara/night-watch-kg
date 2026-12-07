// Starter query 2: walk the region hierarchy.
//
// CONTAINS is a tree: Painting -> Dog_ROI -> {Dog, Dog_Background}; Dog -> the 7 partition parts
// (head, collar, body, 4 legs); head and body -> upper/lower halves; the two secondary top-edge
// bands (region_group = 'band_secondary') also hang under their parent part.
// No parameters. One row per region, ordered by its path from the Painting.
MATCH path = (p:Painting)-[:CONTAINS]->(:Region)-[:CONTAINS*0..]->(r:Region)
RETURN [n IN nodes(path) | coalesce(n.region_id, n.painting_id)] AS path_ids,
       length(path)   AS depth,
       r.region_id    AS region_id,
       r.name         AS name,
       r.region_group AS region_group,
       r.cell_count   AS cell_count
ORDER BY path_ids;

// Variant: all ancestors of one cell (the leaf that COVERS it, up to Dog_ROI).
//   :param grid_id => 'cell_2mm_x1850_y1650'
// MATCH (top:Region)-[:CONTAINS*0..]->(leaf:Region)-[:COVERS]->(g:Grid {grid_id: $grid_id})
// RETURN g.grid_id AS grid_id, leaf.name AS leaf, collect(DISTINCT top.name) AS ancestors_and_self;
