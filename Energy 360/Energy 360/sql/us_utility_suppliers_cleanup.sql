-- Energy 360: real US utility suppliers for the original five properties, and removal of Example / Test wording.
-- 1. Adds real supplier names (Reliant, CenterPoint, TXU, Oncor, Atmos, APS, Southwest Gas, ComEd, Peoples Gas, Con Edison, National Grid, city water utilities).
-- 2. Moves Houston, Dallas, Phoenix, Chicago and New York to their own supplier contracts (accounts, usage, bills, meters and purchase orders follow).
-- 3. Adds Texas delivery contracts: CenterPoint (Houston) and Oncor (Dallas).
-- 4. Removes "Example" and "- Test" from supplier and contract names.
-- Safe to run more than once. Run AFTER the earlier sample data scripts. Run in the Databricks SQL editor.
-- Phoenix, Chicago gas and Dallas gas suppliers (APS, Southwest Gas, Peoples Gas, Atmos) were not on your list: they are the real local utilities.

USE CATALOG energy;
USE SCHEMA energy;

CREATE OR REPLACE TEMP VIEW sup_vendors AS SELECT * FROM VALUES
('VEND-RELIANT','RELIANT','Reliant Energy','Retail Energy Provider','1000 Main Street','Houston','TX','77002'),
('VEND-CENTERPOINT','CENTERPOINT','CenterPoint Energy','Utility','1111 Louisiana Street','Houston','TX','77002'),
('VEND-TXU','TXU','TXU Energy','Retail Energy Provider','6555 Sierra Drive','Dallas','TX','75201'),
('VEND-ONCOR','ONCOR','Oncor Electric Delivery','Utility','1616 Woodall Rodgers Freeway','Dallas','TX','75202'),
('VEND-ATMOS','ATMOS','Atmos Energy','Utility','5430 LBJ Freeway','Dallas','TX','75240'),
('VEND-APS','APS','Arizona Public Service (APS)','Utility','400 North 5th Street','Phoenix','AZ','85004'),
('VEND-SWGAS','SWGAS','Southwest Gas','Utility','8360 South Durango Drive','Las Vegas','NV','89193'),
('VEND-COMED','COMED','ComEd','Utility','10 South Dearborn Street','Chicago','IL','60603'),
('VEND-PGCHI','PGCHI','Peoples Gas (Chicago)','Utility','200 East Randolph Street','Chicago','IL','60601'),
('VEND-CONED','CONED','Con Edison','Utility','4 Irving Place','New York','NY','10003'),
('VEND-NATGRID','NATGRID','National Grid','Utility','1 MetroTech Center','Brooklyn','NY','11201'),
('VEND-HOU-WATER','HOU-WATER','City of Houston Public Works','Utility','611 Walker Street','Houston','TX','77002'),
('VEND-DAL-WATER','DAL-WATER','Dallas Water Utilities','Utility','1500 Marilla Street','Dallas','TX','75201'),
('VEND-PHX-WATER','PHX-WATER','City of Phoenix Water Services','Utility','200 West Washington Street','Phoenix','AZ','85003'),
('VEND-CHI-WATER','CHI-WATER','Chicago Department of Water Management','Utility','1000 East Ohio Street','Chicago','IL','60602'),
('VEND-NYC-WATER','NYC-WATER','NYC Department of Environmental Protection','Utility','59-17 Junction Boulevard','New York','NY','10007')
 AS s(vendor_id,vendor_code,vendor_name,vendor_type,remit_address,remit_city,remit_state,remit_postal_code);

CREATE OR REPLACE TEMP VIEW sup_remap AS SELECT * FROM VALUES
('PROP-HOU-001','COM-ELEC','VEND-RELIANT','RC-RELIANT-ELEC','RS-RELIANT-ELEC-2026','CON-RELIANT-ELEC-2026','RELIANT'),
('PROP-HOU-001','COM-GAS','VEND-CENTERPOINT','RC-CENTERPOINT-GAS','RS-CENTERPOINT-GAS-2026','CON-CENTERPOINT-GAS-2026','CENTERPOINT'),
('PROP-HOU-001','COM-WATER','VEND-HOU-WATER','RC-HOU-WATER-WATER','RS-HOU-WATER-WATER-2026','CON-HOU-WATER-WATER-2026','HOU-WATER'),
('PROP-DAL-001','COM-ELEC','VEND-TXU','RC-TXU-ELEC','RS-TXU-ELEC-2026','CON-TXU-ELEC-2026','TXU'),
('PROP-DAL-001','COM-GAS','VEND-ATMOS','RC-ATMOS-GAS','RS-ATMOS-GAS-2026','CON-ATMOS-GAS-2026','ATMOS'),
('PROP-DAL-001','COM-WATER','VEND-DAL-WATER','RC-DAL-WATER-WATER','RS-DAL-WATER-WATER-2026','CON-DAL-WATER-WATER-2026','DAL-WATER'),
('PROP-PHX-001','COM-ELEC','VEND-APS','RC-APS-ELEC','RS-APS-ELEC-2026','CON-APS-ELEC-2026','APS'),
('PROP-PHX-001','COM-GAS','VEND-SWGAS','RC-SWGAS-GAS','RS-SWGAS-GAS-2026','CON-SWGAS-GAS-2026','SWGAS'),
('PROP-PHX-001','COM-WATER','VEND-PHX-WATER','RC-PHX-WATER-WATER','RS-PHX-WATER-WATER-2026','CON-PHX-WATER-WATER-2026','PHX-WATER'),
('PROP-CHI-001','COM-ELEC','VEND-COMED','RC-COMED-ELEC','RS-COMED-ELEC-2026','CON-COMED-ELEC-2026','COMED'),
('PROP-CHI-001','COM-GAS','VEND-PGCHI','RC-PGCHI-GAS','RS-PGCHI-GAS-2026','CON-PGCHI-GAS-2026','PGCHI'),
('PROP-CHI-001','COM-WATER','VEND-CHI-WATER','RC-CHI-WATER-WATER','RS-CHI-WATER-WATER-2026','CON-CHI-WATER-WATER-2026','CHI-WATER'),
('PROP-NYC-001','COM-ELEC','VEND-CONED','RC-CONED-ELEC','RS-CONED-ELEC-2026','CON-CONED-ELEC-2026','CONED'),
('PROP-NYC-001','COM-GAS','VEND-NATGRID','RC-NATGRID-GAS','RS-NATGRID-GAS-2026','CON-NATGRID-GAS-2026','NATGRID'),
('PROP-NYC-001','COM-WATER','VEND-NYC-WATER','RC-NYC-WATER-WATER','RS-NYC-WATER-WATER-2026','CON-NYC-WATER-WATER-2026','NYC-WATER')
 AS s(property_id,commodity_id,vendor_id,rate_class_id,rate_schedule_id,contract_id,vshort);

MERGE INTO dim_vendor t USING sup_vendors s ON t.vendor_id=s.vendor_id
WHEN NOT MATCHED THEN INSERT (vendor_id,vendor_code,vendor_name,vendor_type,payment_terms,vendor_status,remit_to_name,remit_address,
 remit_city,remit_state,remit_postal_code,remit_country_code,created_at,updated_at)
VALUES (s.vendor_id,s.vendor_code,s.vendor_name,s.vendor_type,'Net 30','Active',s.vendor_name,s.remit_address,
 s.remit_city,s.remit_state,s.remit_postal_code,'US',current_timestamp(),current_timestamp());

-- Rate class, rate schedule and contract for each supplier and commodity
MERGE INTO dim_rate_class t
USING (SELECT r.rate_class_id,r.vendor_id,r.commodity_id,concat(v.vendor_name,' Commercial ',CASE r.commodity_id WHEN 'COM-ELEC' THEN 'Electric' WHEN 'COM-GAS' THEN 'Gas' ELSE 'Water' END) rate_class_name,
              concat(r.vshort,'-COMM') rate_class_code
       FROM sup_remap r JOIN sup_vendors v ON v.vendor_id=r.vendor_id) s ON t.rate_class_id=s.rate_class_id
WHEN NOT MATCHED THEN INSERT (rate_class_id,rate_class_code,rate_class_name,utility_vendor_id,commodity_id,customer_segment,
 voltage_level,demand_threshold_kw,description,effective_start_date,effective_end_date,is_active,created_at)
VALUES (s.rate_class_id,s.rate_class_code,s.rate_class_name,s.vendor_id,s.commodity_id,'Commercial','N/A',NULL,
 'US commercial tariff class',DATE'2025-01-01',DATE'2027-12-31',TRUE,current_timestamp());

MERGE INTO dim_rate_schedule t
USING (SELECT r.*,v.vendor_name FROM sup_remap r JOIN sup_vendors v ON v.vendor_id=r.vendor_id) s ON t.rate_schedule_id=s.rate_schedule_id
WHEN NOT MATCHED THEN INSERT (rate_schedule_id,rate_code,rate_name,rate_class_id,utility_vendor_id,commodity_id,
 rate_basis,currency_code,effective_start_date,effective_end_date,billing_cycle,demand_charge_applicable,tax_applicable,rate_status,created_at)
VALUES (s.rate_schedule_id,concat(s.vshort,'-2026'),concat(s.vendor_name,' ',CASE s.commodity_id WHEN 'COM-ELEC' THEN 'Electric' WHEN 'COM-GAS' THEN 'Gas' ELSE 'Water' END,' 2026'),
 s.rate_class_id,s.vendor_id,s.commodity_id,'Fixed','USD',DATE'2025-01-01',DATE'2027-12-31','Monthly',FALSE,TRUE,'Active',current_timestamp());

MERGE INTO dim_contract t
USING (SELECT r.*,v.vendor_name,v.vendor_type FROM sup_remap r JOIN sup_vendors v ON v.vendor_id=r.vendor_id) s ON t.contract_id=s.contract_id
WHEN NOT MATCHED THEN INSERT (contract_id,contract_number,contract_name,supplier_vendor_id,broker_vendor_id,contract_type,
 commodity_id,rate_class_id,rate_schedule_id,contract_start_date,contract_end_date,auto_renewal_flag,renewal_notice_days,
 termination_notice_days,pricing_type,currency_code,estimated_annual_value,payment_terms,contract_status,signed_date,notes,created_at,updated_at)
VALUES (s.contract_id,replace(s.contract_id,'CON-','CTR-'),
 concat(s.vendor_name,' ',CASE s.commodity_id WHEN 'COM-ELEC' THEN 'Electricity' WHEN 'COM-GAS' THEN 'Natural Gas' ELSE 'Water' END,' ',
        CASE WHEN s.vendor_type='Retail Energy Provider' THEN 'Supply Agreement' ELSE 'Service Agreement' END),
 s.vendor_id,NULL,CASE WHEN s.vendor_type='Retail Energy Provider' THEN 'Retail Supply' ELSE 'Utility Service' END,
 s.commodity_id,s.rate_class_id,s.rate_schedule_id,DATE'2025-01-01',DATE'2027-12-31',TRUE,90,30,'Fixed','USD',
 CASE s.commodity_id WHEN 'COM-ELEC' THEN 900000.00 WHEN 'COM-GAS' THEN 220000.00 ELSE 60000.00 END,
 'Net 30','Active',DATE'2024-12-10',NULL,current_timestamp(),current_timestamp());

UPDATE dim_rate_schedule SET contract_id=replace(rate_schedule_id,'RS-','CON-')
WHERE contract_id IS NULL AND rate_schedule_id IN (SELECT rate_schedule_id FROM sup_remap);

-- Texas delivery contracts (the retail provider sells the power, the delivery utility carries it)
MERGE INTO dim_rate_class t USING (SELECT * FROM VALUES ('RC-CENTERPOINT-DELIVERY','VEND-CENTERPOINT'),('RC-ONCOR-DELIVERY','VEND-ONCOR') AS s(rate_class_id,vendor_id)) s
ON t.rate_class_id=s.rate_class_id
WHEN NOT MATCHED THEN INSERT (rate_class_id,rate_class_code,rate_class_name,utility_vendor_id,commodity_id,customer_segment,voltage_level,demand_threshold_kw,description,effective_start_date,effective_end_date,is_active,created_at)
VALUES (s.rate_class_id,replace(s.rate_class_id,'RC-',''),CASE s.vendor_id WHEN 'VEND-ONCOR' THEN 'Oncor Commercial Delivery' ELSE 'CenterPoint Commercial Delivery' END,s.vendor_id,'COM-ELEC','Commercial','N/A',NULL,'Electric delivery tariff class',DATE'2025-01-01',DATE'2027-12-31',TRUE,current_timestamp());

MERGE INTO dim_rate_schedule t USING (SELECT * FROM VALUES ('RS-CENTERPOINT-DELIVERY-2026','RC-CENTERPOINT-DELIVERY','VEND-CENTERPOINT','CenterPoint Electric Delivery 2026'),('RS-ONCOR-DELIVERY-2026','RC-ONCOR-DELIVERY','VEND-ONCOR','Oncor Electric Delivery 2026') AS s(rate_schedule_id,rate_class_id,vendor_id,rate_name)) s
ON t.rate_schedule_id=s.rate_schedule_id
WHEN NOT MATCHED THEN INSERT (rate_schedule_id,rate_code,rate_name,rate_class_id,utility_vendor_id,commodity_id,rate_basis,currency_code,effective_start_date,effective_end_date,billing_cycle,demand_charge_applicable,tax_applicable,rate_status,created_at)
VALUES (s.rate_schedule_id,replace(s.rate_schedule_id,'RS-',''),s.rate_name,s.rate_class_id,s.vendor_id,'COM-ELEC','Fixed','USD',DATE'2025-01-01',DATE'2027-12-31','Monthly',FALSE,TRUE,'Active',current_timestamp());

MERGE INTO dim_contract t USING (SELECT * FROM VALUES
 ('CON-CENTERPOINT-DELIVERY-2026','CenterPoint Energy Electric Delivery Agreement','VEND-CENTERPOINT','RC-CENTERPOINT-DELIVERY','RS-CENTERPOINT-DELIVERY-2026',260000.00),
 ('CON-ONCOR-DELIVERY-2026','Oncor Electric Delivery Service Agreement','VEND-ONCOR','RC-ONCOR-DELIVERY','RS-ONCOR-DELIVERY-2026',310000.00)
 AS s(contract_id,contract_name,vendor_id,rate_class_id,rate_schedule_id,estimated_annual_value)) s
ON t.contract_id=s.contract_id
WHEN NOT MATCHED THEN INSERT (contract_id,contract_number,contract_name,supplier_vendor_id,broker_vendor_id,contract_type,commodity_id,rate_class_id,rate_schedule_id,contract_start_date,contract_end_date,auto_renewal_flag,renewal_notice_days,termination_notice_days,pricing_type,currency_code,estimated_annual_value,payment_terms,contract_status,signed_date,notes,created_at,updated_at)
VALUES (s.contract_id,replace(s.contract_id,'CON-','CTR-'),s.contract_name,s.vendor_id,NULL,'Utility Delivery','COM-ELEC',s.rate_class_id,s.rate_schedule_id,DATE'2025-01-01',DATE'2027-12-31',TRUE,90,30,'Regulated','USD',s.estimated_annual_value,'Net 30','Active',DATE'2024-12-10',NULL,current_timestamp(),current_timestamp());

MERGE INTO bridge_property_contract t USING (SELECT * FROM VALUES ('PROP-HOU-001','CON-CENTERPOINT-DELIVERY-2026'),('PROP-DAL-001','CON-ONCOR-DELIVERY-2026') AS s(property_id,contract_id)) s
ON t.property_id=s.property_id AND t.contract_id=s.contract_id
WHEN NOT MATCHED THEN INSERT (property_contract_id,property_id,contract_id,allocation_pct,effective_start_date,effective_end_date,created_at)
VALUES (concat('PC-',s.property_id,'-',s.contract_id),s.property_id,s.contract_id,100.0000,DATE'2025-01-01',DATE'2027-12-31',current_timestamp());

-- ===== Move the five original properties onto their own suppliers =====
MERGE INTO dim_utility_account t USING sup_remap s ON t.property_id=s.property_id AND t.commodity_id=s.commodity_id
WHEN MATCHED THEN UPDATE SET t.utility_vendor_id=s.vendor_id,t.rate_class_id=s.rate_class_id,t.updated_at=current_timestamp();

MERGE INTO bridge_property_commodity_service t USING sup_remap s ON t.property_id=s.property_id AND t.commodity_id=s.commodity_id
WHEN MATCHED THEN UPDATE SET t.utility_vendor_id=s.vendor_id;

MERGE INTO fact_property_energy_usage t USING sup_remap s ON t.property_id=s.property_id AND t.commodity_id=s.commodity_id
WHEN MATCHED THEN UPDATE SET t.vendor_id=s.vendor_id,t.contract_id=s.contract_id,t.rate_schedule_id=s.rate_schedule_id;

MERGE INTO fact_energy_bill t
USING (SELECT a.utility_account_id,r.vendor_id,r.contract_id FROM dim_utility_account a JOIN sup_remap r ON a.property_id=r.property_id AND a.commodity_id=r.commodity_id) s
ON t.utility_account_id=s.utility_account_id
WHEN MATCHED THEN UPDATE SET t.vendor_id=s.vendor_id,t.contract_id=s.contract_id;

MERGE INTO fact_energy_bill_line t USING sup_remap s ON t.property_id=s.property_id AND t.commodity_id=s.commodity_id
WHEN MATCHED THEN UPDATE SET t.rate_schedule_id=s.rate_schedule_id;

MERGE INTO bridge_meter_contract t
USING (SELECT m.meter_id,r.contract_id FROM dim_meter m JOIN sup_remap r ON m.property_id=r.property_id AND m.commodity_id=r.commodity_id) s
ON t.meter_id=s.meter_id AND t.contract_id IN ('CON-ELEC-2026','CON-GAS-2026','CON-WATER-2026')
WHEN MATCHED THEN UPDATE SET t.contract_id=s.contract_id;

-- Property links: add each property's own contracts, then drop the old shared ones
MERGE INTO bridge_property_contract t USING (SELECT property_id,contract_id,concat('PC-',property_id,'-',contract_id) property_contract_id FROM sup_remap) s
ON t.property_id=s.property_id AND t.contract_id=s.contract_id
WHEN NOT MATCHED THEN INSERT (property_contract_id,property_id,contract_id,allocation_pct,effective_start_date,effective_end_date,created_at)
VALUES (s.property_contract_id,s.property_id,s.contract_id,100.0000,DATE'2025-01-01',DATE'2027-12-31',current_timestamp());

-- Purchase orders and vendor invoices that pointed at the old shared contracts
MERGE INTO fact_purchase_order t
USING (SELECT * FROM sup_remap) s
ON t.property_id=s.property_id AND s.commodity_id=CASE t.contract_id WHEN 'CON-ELEC-2026' THEN 'COM-ELEC' WHEN 'CON-GAS-2026' THEN 'COM-GAS' WHEN 'CON-WATER-2026' THEN 'COM-WATER' END
WHEN MATCHED THEN UPDATE SET t.contract_id=s.contract_id;

MERGE INTO fact_vendor_invoice t
USING (SELECT * FROM sup_remap) s
ON t.property_id=s.property_id AND s.commodity_id=CASE t.contract_id WHEN 'CON-ELEC-2026' THEN 'COM-ELEC' WHEN 'CON-GAS-2026' THEN 'COM-GAS' WHEN 'CON-WATER-2026' THEN 'COM-WATER' END
WHEN MATCHED THEN UPDATE SET t.contract_id=s.contract_id;

MERGE INTO fact_contract_approval t
USING (SELECT * FROM sup_remap) s
ON t.property_id=s.property_id AND s.commodity_id=t.commodity_id AND t.contract_id IN ('CON-ELEC-2026','CON-GAS-2026','CON-WATER-2026')
WHEN MATCHED THEN UPDATE SET t.contract_id=s.contract_id,t.supplier_vendor_id=s.vendor_id;

DELETE FROM bridge_property_contract
WHERE contract_id IN ('CON-ELEC-2026','CON-GAS-2026','CON-WATER-2026')
  AND property_id IN (SELECT property_id FROM sup_remap);

-- Remove the old shared contracts once nothing points at them any more
DELETE FROM dim_contract
WHERE contract_id IN ('CON-ELEC-2026','CON-GAS-2026','CON-WATER-2026')
  AND NOT EXISTS (SELECT 1 FROM bridge_property_contract x WHERE x.contract_id=dim_contract.contract_id)
  AND NOT EXISTS (SELECT 1 FROM bridge_meter_contract x WHERE x.contract_id=dim_contract.contract_id)
  AND NOT EXISTS (SELECT 1 FROM fact_property_energy_usage x WHERE x.contract_id=dim_contract.contract_id)
  AND NOT EXISTS (SELECT 1 FROM fact_energy_bill x WHERE x.contract_id=dim_contract.contract_id)
  AND NOT EXISTS (SELECT 1 FROM fact_purchase_order x WHERE x.contract_id=dim_contract.contract_id)
  AND NOT EXISTS (SELECT 1 FROM fact_vendor_invoice x WHERE x.contract_id=dim_contract.contract_id)
  AND NOT EXISTS (SELECT 1 FROM fact_contract_approval x WHERE x.contract_id=dim_contract.contract_id);

-- ===== Names without Example / Test =====
UPDATE dim_vendor SET vendor_name=CASE vendor_id
  WHEN 'VEND-ESCO' THEN 'Meridian Energy Services'
  WHEN 'VEND-BROKER' THEN 'Harbor Energy Advisors'
  WHEN 'VEND-METER' THEN 'Beacon Metering Services'
  WHEN 'VEND-CONTRACTOR' THEN 'Ironclad Energy Controls'
  ELSE vendor_name END,
  remit_to_name=CASE vendor_id WHEN 'VEND-ESCO' THEN 'Meridian Energy Services' WHEN 'VEND-BROKER' THEN 'Harbor Energy Advisors'
  WHEN 'VEND-METER' THEN 'Beacon Metering Services' WHEN 'VEND-CONTRACTOR' THEN 'Ironclad Energy Controls' ELSE remit_to_name END
WHERE vendor_id IN ('VEND-ESCO','VEND-BROKER','VEND-METER','VEND-CONTRACTOR');

UPDATE dim_vendor SET vendor_name=regexp_replace(vendor_name,'^Example ','') WHERE vendor_name LIKE 'Example %';
UPDATE dim_vendor SET remit_to_name=regexp_replace(remit_to_name,'^Example ','') WHERE remit_to_name LIKE 'Example %';
UPDATE dim_contract SET contract_name=regexp_replace(contract_name,' - Test$','') WHERE contract_name LIKE '% - Test';
UPDATE fact_contract_approval SET contract_name=regexp_replace(contract_name,' - Test$','') WHERE contract_name LIKE '% - Test';
UPDATE dim_contract SET notes=NULL WHERE notes IN ('Fictional test contract only.','Fictional test contract only');
UPDATE dim_rate_class SET description=replace(description,'Synthetic ','') WHERE description LIKE 'Synthetic %';

-- VALIDATION: contracts and suppliers by property
SELECT p.property_name,c.contract_number,c.contract_name,v.vendor_name AS supplier,c.commodity_id
FROM bridge_property_contract b JOIN dim_property p ON p.property_id=b.property_id
JOIN dim_contract c ON c.contract_id=b.contract_id JOIN dim_vendor v ON v.vendor_id=c.supplier_vendor_id
WHERE p.property_id IN ('PROP-HOU-001','PROP-DAL-001','PROP-PHX-001','PROP-CHI-001','PROP-NYC-001')
ORDER BY p.property_name,c.commodity_id;
SELECT vendor_id,vendor_name FROM dim_vendor WHERE vendor_name LIKE '%Example%' OR vendor_name LIKE '%Test%';
