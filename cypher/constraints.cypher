// Night Watch KG - M1 schema (docs/GRAPH_SCHEMA.md section 4). Idempotent: safe to re-run.

// Uniqueness constraints (each also creates a backing range index)
CREATE CONSTRAINT painting_id_unique IF NOT EXISTS FOR (n:Painting)    REQUIRE n.painting_id    IS UNIQUE;
CREATE CONSTRAINT region_id_unique   IF NOT EXISTS FOR (n:Region)      REQUIRE n.region_id      IS UNIQUE;
CREATE CONSTRAINT grid_id_unique     IF NOT EXISTS FOR (n:Grid)        REQUIRE n.grid_id        IS UNIQUE;
CREATE CONSTRAINT event_id_unique    IF NOT EXISTS FOR (n:Event)       REQUIRE n.event_id       IS UNIQUE;
CREATE CONSTRAINT meas_id_unique     IF NOT EXISTS FOR (n:Measurement) REQUIRE n.measurement_id IS UNIQUE;

// Range indexes for the benchmark queries
CREATE INDEX region_name     IF NOT EXISTS FOR (n:Region)      ON (n.name);
CREATE INDEX event_technique IF NOT EXISTS FOR (n:Event)       ON (n.technique_code);
CREATE INDEX grid_position   IF NOT EXISTS FOR (n:Grid)        ON (n.gx, n.gy);
CREATE INDEX meas_technique  IF NOT EXISTS FOR (n:Measurement) ON (n.technique_code);
CREATE INDEX meas_grid       IF NOT EXISTS FOR (n:Measurement) ON (n.grid_id);