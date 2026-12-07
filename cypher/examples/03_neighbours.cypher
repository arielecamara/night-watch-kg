// Starter query 3: the 4-connected neighbours of one cell.
//
// Each neighbouring pair is stored once (from the lower gx or gy to the higher), so always use the
// undirected pattern -[:NEIGHBOUR_OF]-. Relationship properties: axis ('x' or 'y'),
// crosses_seam and in_corridor_any (mosaic seam flags).
//   :param grid_id => 'cell_2mm_x1850_y1650'
MATCH (g:Grid {grid_id: $grid_id})-[n:NEIGHBOUR_OF]-(nb:Grid)
RETURN nb.grid_id        AS neighbour_id,
       nb.gx             AS gx,
       nb.gy             AS gy,
       n.axis            AS axis,
       n.crosses_seam    AS crosses_seam,
       n.in_corridor_any AS in_corridor_any
ORDER BY gy, gx;
