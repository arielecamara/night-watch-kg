// Starter query 5: look up the measurements of one cell.
//
// Each Dog_ROI cell has three Measurement nodes, one per technique (MAXRF, RISSWIR, VISCOL),
// with id {grid_id}__{technique_code}__{dataset_id}. The Event that PRODUCES a Measurement carries
// the dataset provenance. Statistic keys are snake_case: <channel>_<mean|median|min|max|std|nonzero_pct>.
//   :param grid_id => 'cell_2mm_x1850_y1650'
MATCH (e:Event)-[:PRODUCES]->(m:Measurement)-[:MEASURES]->(g:Grid {grid_id: $grid_id})
RETURN e.technique_code AS technique_code,
       e.dataset_id     AS dataset_id,
       m.measurement_id AS measurement_id,
       size(keys(m))    AS n_properties,
       [k IN keys(m) WHERE k ENDS WITH '_mean' | [k, m[k]]] AS means
ORDER BY technique_code;

// Variant: a few MA-XRF element maps for the same cell, using the meas_grid / meas_technique indexes.
// MATCH (m:Measurement {grid_id: $grid_id, technique_code: 'MAXRF'})
// RETURN m.ca_k_mean AS ca_k_mean, m.pb_l_mean AS pb_l_mean, m.fe_k_mean AS fe_k_mean, m.hg_l_mean AS hg_l_mean;
