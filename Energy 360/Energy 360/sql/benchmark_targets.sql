-- ENERGY 360 | BENCHMARK TARGETS
-- Target: energy.energy. Safe to re-run.
-- One row per property and metric. The Benchmarking page compares each target with the actual
-- annualised figure. Use one of these words in the metric name so the page can match it:
--   "Cost per sq ft"   "Usage per sq ft"   "Emissions per sq ft"

USE CATALOG energy;
USE SCHEMA energy;

CREATE TABLE IF NOT EXISTS fact_property_benchmark_target (
    target_id    STRING NOT NULL,
    property_id  STRING NOT NULL,
    metric       STRING NOT NULL,
    target_value DOUBLE,
    unit         STRING,
    target_year  INT,
    notes        STRING,
    created_at   TIMESTAMP,
    updated_at   TIMESTAMP
) USING DELTA;

DELETE FROM fact_property_benchmark_target WHERE notes = 'Sample data';

INSERT INTO fact_property_benchmark_target VALUES
('BMT-HOU-COST','PROP-HOU-001','Cost per sq ft',2.20,'USD per sq ft',2027,'Sample data',current_timestamp(),current_timestamp()),
('BMT-DAL-COST','PROP-DAL-001','Cost per sq ft',1.90,'USD per sq ft',2027,'Sample data',current_timestamp(),current_timestamp()),
('BMT-PHX-COST','PROP-PHX-001','Cost per sq ft',2.40,'USD per sq ft',2027,'Sample data',current_timestamp(),current_timestamp()),
('BMT-CHI-COST','PROP-CHI-001','Cost per sq ft',2.60,'USD per sq ft',2027,'Sample data',current_timestamp(),current_timestamp()),
('BMT-NYC-COST','PROP-NYC-001','Cost per sq ft',3.10,'USD per sq ft',2027,'Sample data',current_timestamp(),current_timestamp()),
('BMT-HOU-EMIS','PROP-HOU-001','Emissions per sq ft',9.0,'kg CO2e per sq ft',2027,'Sample data',current_timestamp(),current_timestamp()),
('BMT-NYC-EMIS','PROP-NYC-001','Emissions per sq ft',8.5,'kg CO2e per sq ft',2027,'Sample data',current_timestamp(),current_timestamp());
