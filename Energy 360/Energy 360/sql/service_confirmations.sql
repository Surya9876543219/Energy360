-- ENERGY 360 | SERVICE CONFIRMATIONS
-- Target: energy.energy
-- Tracks which properties have confirmed (signed up for) which of your services.
-- A property with no row here has not been approached yet.

CREATE SCHEMA IF NOT EXISTS energy.energy;
USE CATALOG energy;
USE SCHEMA energy;

CREATE TABLE IF NOT EXISTS fact_property_service_confirmation (
    confirmation_id      STRING NOT NULL,
    property_id          STRING NOT NULL,
    service_name         STRING NOT NULL,   -- Energy Management, Bill Audit & Payment, Compliance Reporting, Energy Procurement
    confirmation_status  STRING NOT NULL,   -- Prospect, Pending, Confirmed, Active, Declined
    confirmed_date       DATE,
    service_start_date   DATE,
    contact_name         STRING,
    contact_email        STRING,
    notes                STRING,
    created_at           TIMESTAMP,
    updated_at           TIMESTAMP
) USING DELTA;

-- Sample rows so the page has something to show. Delete them when you load real confirmations:
--   DELETE FROM fact_property_service_confirmation WHERE notes = 'Sample data';
DELETE FROM fact_property_service_confirmation WHERE notes = 'Sample data';

INSERT INTO fact_property_service_confirmation VALUES
('SVC-SAMPLE-0001','PROP-NYC-001','Energy Management','Active',DATE'2025-11-04',DATE'2026-01-01','Dana Whitfield','dana.whitfield@example.com','Sample data',current_timestamp(),current_timestamp()),
('SVC-SAMPLE-0002','PROP-NYC-001','Bill Audit & Payment','Confirmed',DATE'2026-10-15',DATE'2027-01-01','Dana Whitfield','dana.whitfield@example.com','Sample data',current_timestamp(),current_timestamp()),
('SVC-SAMPLE-0003','PROP-CHI-001','Energy Management','Active',DATE'2025-12-10',DATE'2026-02-01','Marcus Lee','marcus.lee@example.com','Sample data',current_timestamp(),current_timestamp()),
('SVC-SAMPLE-0004','PROP-CHI-001','Compliance Reporting','Pending',NULL,NULL,'Marcus Lee','marcus.lee@example.com','Sample data',current_timestamp(),current_timestamp()),
('SVC-SAMPLE-0005','PROP-DAL-001','Energy Management','Confirmed',DATE'2026-11-20',DATE'2027-01-15','Priya Raman','priya.raman@example.com','Sample data',current_timestamp(),current_timestamp()),
('SVC-SAMPLE-0006','PROP-HOU-001','Energy Procurement','Declined',NULL,NULL,'Tom Alvarez','tom.alvarez@example.com','Sample data',current_timestamp(),current_timestamp()),
('SVC-SAMPLE-0007','PROP-PHX-001','Energy Management','Prospect',NULL,NULL,'Grace Okafor','grace.okafor@example.com','Sample data',current_timestamp(),current_timestamp());
