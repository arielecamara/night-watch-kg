// M5 post-load validation queries (docs/GRAPH_SCHEMA.md).
// Each block is "// check: <name> | expect: <JSON>" followed by one query returning a single column `v`.
// Run all of them with: python -m night_watch_kg.validate

// check: nodes_painting | expect: 1
MATCH (n:Painting) RETURN count(n) AS v;
// check: nodes_region | expect: 16
MATCH (n:Region) RETURN count(n) AS v;
// check: nodes_grid | expect: 73125
MATCH (n:Grid) RETURN count(n) AS v;
// check: nodes_event | expect: 3
MATCH (n:Event) RETURN count(n) AS v;
// check: nodes_measurement | expect: 219375
MATCH (n:Measurement) RETURN count(n) AS v;
// check: nodes_total | expect: 292520
MATCH (n) RETURN count(n) AS v;
// check: nodes_with_unexpected_label | expect: 0
MATCH (n) WHERE size(labels(n)) <> 1 OR NOT labels(n)[0] IN ['Painting','Region','Grid','Event','Measurement'] RETURN count(n) AS v;
// check: rels_contains | expect: 16
MATCH ()-[r:CONTAINS]->(:Region) RETURN count(r) AS v;
// check: rels_covers | expect: 76744
MATCH (:Region)-[r:COVERS]->(:Grid) RETURN count(r) AS v;
// check: rels_analyzes | expect: 3
MATCH (:Event)-[r:ANALYZES]->(:Painting) RETURN count(r) AS v;
// check: rels_produces | expect: 219375
MATCH (:Event)-[r:PRODUCES]->(:Measurement) RETURN count(r) AS v;
// check: rels_measures | expect: 219375
MATCH (:Measurement)-[r:MEASURES]->(:Grid) RETURN count(r) AS v;
// check: rels_neighbour_of | expect: 145700
MATCH ()-[r:NEIGHBOUR_OF]->() RETURN count(r) AS v;
// check: rels_total | expect: 661213
MATCH ()-[r]->() RETURN count(r) AS v;
// check: painting_contains_only_dog_roi | expect: ["region_dog_roi"]
MATCH (:Painting)-[:CONTAINS]->(r:Region) WITH r.region_id AS id ORDER BY id RETURN collect(id) AS v;
// check: region_hierarchy_cycles | expect: 0
MATCH (r:Region)-[:CONTAINS*1..]->(r) RETURN count(r) AS v;
// check: region_parents | expect: [["region_dog","region_dog_roi"],["region_dog_background","region_dog_roi"],["region_dog_body","region_dog"],["region_dog_body_lower","region_dog_body"],["region_dog_body_upper","region_dog_body"],["region_dog_collar","region_dog"],["region_dog_front_left_leg","region_dog"],["region_dog_front_right_leg","region_dog"],["region_dog_head","region_dog"],["region_dog_head_lower","region_dog_head"],["region_dog_head_upper","region_dog_head"],["region_dog_hind_left_leg","region_dog"],["region_dog_hind_right_leg","region_dog"],["region_dog_top_of_back","region_dog_body"],["region_dog_top_of_skull","region_dog_head"]]
MATCH (p:Region)-[:CONTAINS]->(c:Region) WITH c.region_id AS child, p.region_id AS parent ORDER BY child RETURN collect([child, parent]) AS v;
// check: cells_without_exactly_one_main_leaf | expect: 0
MATCH (g:Grid) OPTIONAL MATCH (l:Region)-[:COVERS]->(g) WHERE coalesce(l.region_group, '') <> 'band_secondary' WITH g, count(l) AS n WHERE n <> 1 RETURN count(g) AS v;
// check: covers_from_non_leaf_main_regions | expect: 0
MATCH (r:Region)-[:COVERS]->(:Grid) WHERE coalesce(r.region_group, '') <> 'band_secondary' AND EXISTS { (r)-[:CONTAINS]->(c:Region) WHERE coalesce(c.region_group, '') <> 'band_secondary' } RETURN count(DISTINCT r) AS v;
// check: secondary_band_covers | expect: [["region_dog_top_of_back",2424],["region_dog_top_of_skull",1195]]
MATCH (r:Region {region_group: 'band_secondary'})-[c:COVERS]->(:Grid) WITH r.region_id AS id, count(c) AS n ORDER BY id RETURN collect([id, n]) AS v;
// check: rels_with_unexpected_type | expect: 0
MATCH ()-[r]->() WHERE NOT type(r) IN ['CONTAINS','COVERS','ANALYZES','PRODUCES','MEASURES','NEIGHBOUR_OF'] RETURN count(r) AS v;
// check: rels_other_than_neighbour_carrying_properties | expect: 0
MATCH ()-[r]->() WHERE type(r) <> 'NEIGHBOUR_OF' AND size(keys(r)) > 0 RETURN count(r) AS v;
// check: neighbour_missing_properties | expect: 0
MATCH ()-[r:NEIGHBOUR_OF]->() WHERE r.axis IS NULL OR r.crosses_seam IS NULL OR r.in_corridor_any IS NULL OR NOT r.axis IN ['x', 'y'] RETURN count(r) AS v;
// check: grids_without_exactly_3_measurements | expect: 0
MATCH (g:Grid) OPTIONAL MATCH (m:Measurement)-[:MEASURES]->(g) WITH g, count(m) AS c WHERE c <> 3 RETURN count(g) AS v;
// check: grids_without_one_measurement_per_event | expect: 0
MATCH (g:Grid) OPTIONAL MATCH (e:Event)-[:PRODUCES]->(m:Measurement)-[:MEASURES]->(g) WITH g, count(m) AS c, count(DISTINCT e) AS ne WHERE c <> 3 OR ne <> 3 RETURN count(g) AS v;
// check: grids_without_roi_plus_one_subregion_cover | expect: 0
MATCH (g:Grid) OPTIONAL MATCH (:Region {region_id: 'region_dog_roi'})-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g) WHERE coalesce(l.region_group, '') <> 'band_secondary' WITH g, count(l) AS n_roi WHERE n_roi <> 1 RETURN count(g) AS v;
// check: dog_cells_without_exactly_one_partition | expect: 0
MATCH (:Region {region_id: 'region_dog'})-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) WHERE coalesce(l.region_group, '') <> 'band_secondary' OPTIONAL MATCH (p:Region {region_group: 'partition'})-[:CONTAINS*0..]->(l) WITH g, count(p) AS n WHERE n <> 1 RETURN count(g) AS v;
// check: background_cells_with_a_partition | expect: 0
MATCH (:Region {region_id: 'region_dog_background'})-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) WHERE coalesce(l.region_group, '') <> 'band_secondary' OPTIONAL MATCH (p:Region {region_group: 'partition'})-[:CONTAINS*0..]->(l) WITH g, count(p) AS n WHERE n <> 0 RETURN count(g) AS v;
// check: head_cells_without_exactly_one_half | expect: 0
MATCH (:Region {region_id: 'region_dog_head'})-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) WHERE coalesce(l.region_group, '') <> 'band_secondary' OPTIONAL MATCH (h:Region)-[:CONTAINS*0..]->(l) WHERE h.region_id IN ['region_dog_head_upper','region_dog_head_lower'] WITH g, count(h) AS n WHERE n <> 1 RETURN count(g) AS v;
// check: body_cells_without_exactly_one_half | expect: 0
MATCH (:Region {region_id: 'region_dog_body'})-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) WHERE coalesce(l.region_group, '') <> 'band_secondary' OPTIONAL MATCH (h:Region)-[:CONTAINS*0..]->(l) WHERE h.region_id IN ['region_dog_body_upper','region_dog_body_lower'] WITH g, count(h) AS n WHERE n <> 1 RETURN count(g) AS v;
// check: search_area_regions | expect: 0
MATCH (r:Region) WHERE r.region_id CONTAINS 'busca' OR r.region_id CONTAINS 'search' OR r.region_group = 'search' RETURN count(r) AS v;
// check: measurements_not_exactly_one_event_and_one_grid | expect: 0
MATCH (m:Measurement) WHERE COUNT { (m)<-[:PRODUCES]-() } <> 1 OR COUNT { (m)-[:MEASURES]->() } <> 1 RETURN count(m) AS v;
// check: regions_without_painting_or_cells | expect: 0
MATCH (r:Region) WHERE COUNT { (r)<-[:CONTAINS]-() } <> 1 OR (COUNT { (r)-[:COVERS]->() } = 0 AND NOT EXISTS { (r)-[:CONTAINS]->(:Region) }) RETURN count(r) AS v;
// check: events_without_painting_or_measurements | expect: 0
MATCH (e:Event) WHERE COUNT { (e)-[:ANALYZES]->() } <> 1 OR COUNT { (e)-[:PRODUCES]->() } <> 73125 RETURN count(e) AS v;
// check: region_cell_count_mismatch | expect: 0
MATCH (r:Region) OPTIONAL MATCH (r)-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) WHERE coalesce(l.region_group, '') <> 'band_secondary' OR l = r WITH r, count(g) AS n WHERE r.cell_count <> n RETURN count(r) AS v;
// check: measurement_technique_or_grid_mismatch | expect: 0
MATCH (e:Event)-[:PRODUCES]->(m:Measurement)-[:MEASURES]->(g:Grid) WHERE m.technique_code <> e.technique_code OR m.grid_id <> g.grid_id OR m.measurement_id <> g.grid_id + '__' + e.technique_code + '__' + e.dataset_id RETURN count(m) AS v;
// check: measurements_with_staging_dataset_id | expect: 0
MATCH (m:Measurement) WHERE m.dataset_id IS NOT NULL RETURN count(m) AS v;
// check: property_keys_with_uppercase | expect: 0
CALL db.propertyKeys() YIELD propertyKey WHERE propertyKey =~ '.*[A-Z].*' RETURN count(propertyKey) AS v;
// check: getty_aat_uris | expect: ["http://vocab.getty.edu/aat/300033618","http://vocab.getty.edu/aat/300134530","http://vocab.getty.edu/aat/300438508","http://vocab.getty.edu/aat/300438632"]
MATCH (n) WHERE n.aat_uri IS NOT NULL WITH n.aat_uri AS u ORDER BY u RETURN collect(u) AS v;
// check: event_registration_fields | expect: [["MAXRF",["reference","reference",null,null,0]],["RISSWIR",["provisional","tps",1.015,733,9]],["VISCOL",["pass","tps",1.301,271,9]]]
MATCH (e:Event) WITH e ORDER BY e.technique_code WITH collect([e.technique_code, [e.registration_qc_status, e.registration_transform_type, CASE WHEN e.registration_rmse_mm IS NULL THEN null ELSE round(e.registration_rmse_mm * 1000) / 1000.0 END, e.registration_tie_point_count, coalesce(size(e.registration_matrix), 0)]]) AS pairs RETURN pairs AS v;
// Border distance (docs/GRAPH_SCHEMA.md, tag graph-border-distance-v1): Grid.distance_to_dog_border_mm,
// signed distance (mm) from the cell centre to the region_dog outline, positive inside, negative outside.
// check: grids_without_border_distance | expect: 0
MATCH (g:Grid) WHERE g.distance_to_dog_border_mm IS NULL RETURN count(g) AS v;
// Dog membership = cell box intersects the polygon, so a Dog cell centre may lie just outside (d < 0), at most half a
// cell diagonal (sqrt(2) = 1.41421356 mm) away; a Dog_Background cell can never have d > 0. Beyond that: no mismatch.
// check: border_distance_sign_mismatch_beyond_half_diagonal | expect: 0
MATCH (top:Region)-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) WHERE top.region_id IN ['region_dog', 'region_dog_background'] AND coalesce(l.region_group, '') <> 'band_secondary' AND ((top.region_id = 'region_dog' AND g.distance_to_dog_border_mm < -1.41421356) OR (top.region_id = 'region_dog_background' AND g.distance_to_dog_border_mm > 0)) RETURN count(g) AS v;
// Reported count (outline dog_regions_v3): Dog cells whose box touches the outline but whose centre is just outside.
// check: border_distance_sign_mismatch_near_outline | expect: 870
MATCH (:Region {region_id: 'region_dog'})-[:CONTAINS*0..]->(l:Region)-[:COVERS]->(g:Grid) WHERE coalesce(l.region_group, '') <> 'band_secondary' AND g.distance_to_dog_border_mm < 0 RETURN count(g) AS v;
// check: border_distance_outline_version | expect: ["dog_regions_v3"]
MATCH (r:Region) WHERE r.distance_outline_version IS NOT NULL OR r.distance_outline_wkt_sha256 IS NOT NULL RETURN collect(r.distance_outline_version) AS v;

// 4-connected neighbours (tag graph-neighbours-v1): one undirected pair per adjacent Grid, stored
// from the lower gx (axis x) or lower gy (axis y) to the higher. Queries use -[:NEIGHBOUR_OF]-.
// check: neighbour_self_loops | expect: 0
MATCH (a)-[:NEIGHBOUR_OF]->(a) RETURN count(a) AS v;
// check: neighbour_reverse_duplicates | expect: 0
MATCH (a)-[:NEIGHBOUR_OF]->(b)-[:NEIGHBOUR_OF]->(a) RETURN count(a) AS v;
// check: neighbour_duplicate_pairs | expect: 0
MATCH (a)-[r:NEIGHBOUR_OF]->(b) WITH a, b, count(r) AS n WHERE n > 1 RETURN count(*) AS v;
// check: neighbour_not_4_adjacent | expect: 0
MATCH (a)-[r:NEIGHBOUR_OF]->(b) WHERE NOT ((r.axis = 'x' AND b.gx = a.gx + 1 AND b.gy = a.gy) OR (r.axis = 'y' AND b.gy = a.gy + 1 AND b.gx = a.gx)) RETURN count(r) AS v;
// check: neighbour_wrong_direction | expect: 0
MATCH (a)-[r:NEIGHBOUR_OF]->(b) WHERE (r.axis = 'x' AND a.gx >= b.gx) OR (r.axis = 'y' AND a.gy >= b.gy) RETURN count(r) AS v;
// check: neighbour_crosses_seam | expect: 550
MATCH ()-[r:NEIGHBOUR_OF {crosses_seam: true}]->() RETURN count(r) AS v;
// check: neighbour_degree_counts | expect: [[2, 4], [3, 1092], [4, 72029]]
MATCH (g:Grid) OPTIONAL MATCH (g)-[:NEIGHBOUR_OF]-(n) WITH g, count(n) AS d WITH d, count(g) AS n ORDER BY d RETURN collect([d, n]) AS v;
// check: neighbour_version | expect: ["grid-neighbours-v1"]
MATCH (p:Painting) WHERE p.neighbour_version IS NOT NULL RETURN collect(p.neighbour_version) AS v;
