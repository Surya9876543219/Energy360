-- Energy 360: move all data from suppliers without a logo to suppliers with a logo.
-- This changes data. Run in the Databricks SQL editor, preview first (step 1).
-- To undo, find the version before the run with DESCRIBE HISTORY <table>, then RESTORE TABLE <table> TO VERSION AS OF <n>.

USE CATALOG energy;
USE SCHEMA energy;

CREATE OR REPLACE TEMP VIEW logo_map AS SELECT * FROM VALUES
  ('AEP Ohio', 'Duke Energy'),
  ('Dominion Energy', 'Duke Energy'),
  ('Georgia Power Company', 'Duke Energy'),
  ('Nashville Electric Service', 'Duke Energy'),
  ('Atlanta Gas Light Company', 'Piedmont Natural Gas'),
  ('Arizona Public Service (APS)', 'Xcel Energy'),
  ('DTE Energy', 'Xcel Energy'),
  ('NV Energy', 'Xcel Energy'),
  ('PG&E (Pacific Gas and Electric)', 'Xcel Energy'),
  ('Portland General Electric', 'Xcel Energy'),
  ('Puget Sound Energy', 'Xcel Energy'),
  ('Southern California Edison', 'Xcel Energy'),
  ('San Diego Gas and Electric', 'Xcel Energy'),
  ('Seattle City Light', 'Xcel Energy'),
  ('Columbia Gas of Ohio', 'Peoples Gas (Chicago)'),
  ('Eversource Energy', 'National Grid'),
  ('JCP&L', 'Public Service Electric and Gas Company (PSE&G)'),
  ('Southern California Gas Company', 'Atmos Energy'),
  ('Southwest Gas', 'Atmos Energy'),
  ('TXU Energy', 'Oncor Electric Delivery'),
  ('Washington Gas Light Company', 'BGE (Baltimore Gas and Electric)'),
  ('Atlanta Department of Watershed Management', 'Charlotte Water'),
  ('Miami-Dade Water and Sewer Department', 'Charlotte Water'),
  ('Metro Water Services Nashville', 'Charlotte Water'),
  ('Buffalo Water Board', 'Boston Water and Sewer Commission'),
  ('Columbus Department of Public Utilities Water', 'Chicago Department of Water Management'),
  ('Detroit Water and Sewerage Department', 'Chicago Department of Water Management'),
  ('Minneapolis Public Works Water', 'Chicago Department of Water Management'),
  ('DC Water', 'Baltimore City Department of Public Works Water'),
  ('City of Houston Public Works', 'Dallas Water Utilities'),
  ('Morristown Municipal Utilities Authority', 'Jersey City Municipal Utilities Authority'),
  ('Newark Water and Sewer Utility', 'Jersey City Municipal Utilities Authority'),
  ('NYC Department of Environmental Protection', 'Jersey City Municipal Utilities Authority')
AS m(old_name, new_name);

CREATE OR REPLACE TABLE logo_ids AS
SELECT o.vendor_id AS old_id, m.old_name, m.new_name, MIN(n.vendor_id) AS new_id
FROM logo_map m
JOIN dim_vendor o ON o.vendor_name = m.old_name
JOIN dim_vendor n ON n.vendor_name = m.new_name
GROUP BY o.vendor_id, m.old_name, m.new_name;

-- 1. Preview: what will move
SELECT i.old_name, i.new_name, COUNT(b.energy_bill_id) AS bills
FROM logo_ids i LEFT JOIN fact_energy_bill b ON b.vendor_id = i.old_id
GROUP BY i.old_name, i.new_name ORDER BY bills DESC;

-- 2. Move every record, and supplier names inside descriptions
MERGE INTO fact_energy_bill t USING logo_ids s ON t.vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.vendor_id = s.new_id;

MERGE INTO fact_property_energy_usage t USING logo_ids s ON t.vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.vendor_id = s.new_id;

MERGE INTO fact_purchase_order t USING logo_ids s ON t.vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.vendor_id = s.new_id;

MERGE INTO fact_vendor_invoice t USING logo_ids s ON t.vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.vendor_id = s.new_id;

MERGE INTO fact_vendor_payment t USING logo_ids s ON t.vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.vendor_id = s.new_id;

MERGE INTO dim_utility_account t USING logo_ids s ON t.utility_vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.utility_vendor_id = s.new_id, t.account_name = replace(t.account_name, s.old_name, s.new_name);

MERGE INTO dim_rate_schedule t USING logo_ids s ON t.utility_vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.utility_vendor_id = s.new_id, t.rate_name = replace(t.rate_name, s.old_name, s.new_name);

MERGE INTO bridge_property_commodity_service t USING logo_ids s ON t.utility_vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.utility_vendor_id = s.new_id;

MERGE INTO dim_rate_class t USING logo_ids s ON t.utility_vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.utility_vendor_id = s.new_id, t.rate_class_name = replace(t.rate_class_name, s.old_name, s.new_name), t.description = replace(t.description, s.old_name, s.new_name);

MERGE INTO dim_contract t USING logo_ids s ON t.supplier_vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.supplier_vendor_id = s.new_id, t.contract_name = replace(t.contract_name, s.old_name, s.new_name);

MERGE INTO fact_contract_approval t USING logo_ids s ON t.supplier_vendor_id = s.old_id
WHEN MATCHED THEN UPDATE SET t.supplier_vendor_id = s.new_id;

-- 3. Check: this should return no rows
SELECT i.old_name, COUNT(*) AS bills_left
FROM fact_energy_bill b JOIN logo_ids i ON b.vendor_id = i.old_id
GROUP BY i.old_name;

-- 4. Remove the old suppliers so they no longer appear in lists
UPDATE dim_vendor SET parent_vendor_id = NULL WHERE parent_vendor_id IN (SELECT old_id FROM logo_ids);
DELETE FROM dim_vendor WHERE vendor_id IN (SELECT old_id FROM logo_ids);
DROP TABLE logo_ids;
