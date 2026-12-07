// Starter query 4: summary of the dog sub-regions (dog_subregions_v1).
//
// For every sub-region (partition part, half or secondary band) count the distinct cells it COVERS
// itself or through its CONTAINS descendants, and compare with the cell_count stored on the node.
// Also reports the mean Visible Colour brightness (VISCOL r/g/b means) over those cells.
// No parameters.
MATCH (r:Region)
WHERE r.region_group IN ['partition', 'half', 'band_secondary']
CALL {
  WITH r
  MATCH (r)-[:CONTAINS*0..]->(:Region)-[:COVERS]->(g:Grid)
  WITH DISTINCT g
  OPTIONAL MATCH (m:Measurement {technique_code: 'VISCOL'})-[:MEASURES]->(g)
  RETURN count(DISTINCT g) AS graph_cells,
         avg(m.r_mean)     AS mean_r,
         avg(m.g_mean)     AS mean_g,
         avg(m.b_mean)     AS mean_b
}
RETURN r.region_id        AS region_id,
       r.name             AS name,
       r.region_group     AS region_group,
       r.parent_region_id AS parent_region_id,
       r.cell_count       AS catalog_cells,
       graph_cells,
       round(mean_r, 2)   AS mean_r,
       round(mean_g, 2)   AS mean_g,
       round(mean_b, 2)   AS mean_b
ORDER BY region_group, region_id;
