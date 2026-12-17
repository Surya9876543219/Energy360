-- Energy 360: eight MORE US properties with full sample data (second batch). All fictional test records.
-- Properties: Washington DC (Pepco), Minneapolis MN, Portland OR, San Diego CA, Nashville TN, Charlotte NC, Las Vegas NV, Columbus OH.
-- Same coverage as more_us_properties_sample_data.sql: vendors, accounts, meters, rate schedules, contracts, 24 months of usage (Jan 2025 - Dec 2026),
-- readings, bills and lines, purchase orders, vendor invoices and payments, weather, generation, grid, sustainability, certifications,
-- equipment and maintenance, benchmark targets, budgets, savings projects, service confirmations and compliance.
-- Additive and repeatable. Run AFTER us_extended_history_sample_data.sql and more_us_properties_sample_data.sql. Run in the Databricks SQL editor.

USE CATALOG energy;
USE SCHEMA energy;

-- ===== Lookup lists used by the statements below =====
CREATE OR REPLACE TEMP VIEW more_props AS SELECT * FROM VALUES
('DCA','PROP-DCA-001','DCA-001','Washington DC Federal Triangle Offices','Office','Leased','1300 Pennsylvania Avenue NW','Washington','District of Columbia','DC','District of Columbia','20004','America/New_York',38.8951,-77.031,198000,'VEND-PEPCO','VEND-WASHGAS','VEND-DC-WATER',1.7,1.3,57.0,21.0,1.0),
('MSP','PROP-MSP-001','MSP-001','Minneapolis North Loop Offices','Office','Owned','400 Washington Avenue North','Minneapolis','Hennepin','MN','Minnesota','55401','America/Chicago',44.9855,-93.275,112000,'VEND-XCEL','VEND-XCEL','VEND-MSP-WATER',2.4,1.15,45.0,28.0,0.95),
('PDX','PROP-PDX-001','PDX-001','Portland Pearl District Lofts','Multifamily','Owned','1200 NW Marshall Street','Portland','Multnomah','OR','Oregon','97209','America/Los_Angeles',45.53,-122.686,96000,'VEND-PGE','VEND-NWNATURAL','VEND-PDX-WATER',1.6,1.05,54.0,14.0,0.85),
('SAN','PROP-SAN-001','SAN-001','San Diego Gaslamp Plaza','Retail','Managed','600 Fifth Avenue','San Diego','San Diego','CA','California','92101','America/Los_Angeles',32.7115,-117.16,102000,'VEND-SDGE','VEND-SDGE','VEND-SAN-WATER',0.9,1.15,64.0,8.0,1.18),
('BNA','PROP-BNA-001','BNA-001','Nashville Music Row Offices','Office','Leased','1000 18th Avenue South','Nashville','Davidson','TN','Tennessee','37212','America/Chicago',36.152,-86.795,128000,'VEND-NES','VEND-PIEDMONT','VEND-BNA-WATER',1.4,1.3,60.0,18.0,1.02),
('CLT','PROP-CLT-001','CLT-001','Charlotte Uptown Tower','Office','Owned','300 South Tryon Street','Charlotte','Mecklenburg','NC','North Carolina','28202','America/New_York',35.2249,-80.8431,236000,'VEND-DUKE','VEND-DUKE','VEND-CLT-WATER',1.3,1.3,60.0,17.0,1.05),
('LAS','PROP-LAS-001','LAS-001','Las Vegas Fremont Retail Center','Retail','Managed','500 Fremont Street','Las Vegas','Clark','NV','Nevada','89101','America/Los_Angeles',36.1699,-115.1398,140000,'VEND-NVENERGY','VEND-NVENERGY','VEND-LAS-WATER',0.9,1.5,69.0,20.0,1.25),
('CMH','PROP-CMH-001','CMH-001','Columbus Arena District Offices','Office','Owned','250 West Nationwide Boulevard','Columbus','Franklin','OH','Ohio','43215','America/New_York',39.969,-83.01,158000,'VEND-AEPOHIO','VEND-COLUMBIAGAS','VEND-CMH-WATER',1.8,1.2,53.0,22.0,0.93)
 AS s(code,property_id,property_code,property_name,property_type,ownership_type,address_line_1,city,county,state_code,state_name,postal_code,timezone,latitude,longitude,gross_area_sqft,elec_vendor,gas_vendor,water_vendor,heat_factor,cool_factor,mean_temp_f,temp_amp_f,solar_factor);

CREATE OR REPLACE TEMP VIEW more_utils AS SELECT * FROM VALUES
('VEND-PEPCO','COM-ELEC','ELEC','RC-PEPCO-ELEC','RS-PEPCO-ELEC-2026','CON-PEPCO-ELEC-2026',0.155,0.648),
('VEND-WASHGAS','COM-GAS','GAS','RC-WASHGAS-GAS','RS-WASHGAS-GAS-2026','CON-WASHGAS-GAS-2026',1.15,0.667),
('VEND-DC-WATER','COM-WATER','WATER','RC-DC-WATER-WATER','RS-DC-WATER-WATER-2026','CON-DC-WATER-WATER-2026',9.0,0.578),
('VEND-XCEL','COM-ELEC','ELEC','RC-XCEL-ELEC','RS-XCEL-ELEC-2026','CON-XCEL-ELEC-2026',0.115,0.648),
('VEND-XCEL','COM-GAS','GAS','RC-XCEL-GAS','RS-XCEL-GAS-2026','CON-XCEL-GAS-2026',0.8,0.667),
('VEND-MSP-WATER','COM-WATER','WATER','RC-MSP-WATER-WATER','RS-MSP-WATER-WATER-2026','CON-MSP-WATER-WATER-2026',6.9,0.578),
('VEND-PGE','COM-ELEC','ELEC','RC-PGE-ELEC','RS-PGE-ELEC-2026','CON-PGE-ELEC-2026',0.105,0.648),
('VEND-NWNATURAL','COM-GAS','GAS','RC-NWNATURAL-GAS','RS-NWNATURAL-GAS-2026','CON-NWNATURAL-GAS-2026',1.05,0.667),
('VEND-PDX-WATER','COM-WATER','WATER','RC-PDX-WATER-WATER','RS-PDX-WATER-WATER-2026','CON-PDX-WATER-WATER-2026',8.2,0.578),
('VEND-SDGE','COM-ELEC','ELEC','RC-SDGE-ELEC','RS-SDGE-ELEC-2026','CON-SDGE-ELEC-2026',0.28,0.648),
('VEND-SDGE','COM-GAS','GAS','RC-SDGE-GAS','RS-SDGE-GAS-2026','CON-SDGE-GAS-2026',1.45,0.667),
('VEND-SAN-WATER','COM-WATER','WATER','RC-SAN-WATER-WATER','RS-SAN-WATER-WATER-2026','CON-SAN-WATER-WATER-2026',9.8,0.578),
('VEND-NES','COM-ELEC','ELEC','RC-NES-ELEC','RS-NES-ELEC-2026','CON-NES-ELEC-2026',0.101,0.648),
('VEND-PIEDMONT','COM-GAS','GAS','RC-PIEDMONT-GAS','RS-PIEDMONT-GAS-2026','CON-PIEDMONT-GAS-2026',0.9,0.667),
('VEND-BNA-WATER','COM-WATER','WATER','RC-BNA-WATER-WATER','RS-BNA-WATER-WATER-2026','CON-BNA-WATER-WATER-2026',6.0,0.578),
('VEND-DUKE','COM-ELEC','ELEC','RC-DUKE-ELEC','RS-DUKE-ELEC-2026','CON-DUKE-ELEC-2026',0.108,0.648),
('VEND-DUKE','COM-GAS','GAS','RC-DUKE-GAS','RS-DUKE-GAS-2026','CON-DUKE-GAS-2026',0.95,0.667),
('VEND-CLT-WATER','COM-WATER','WATER','RC-CLT-WATER-WATER','RS-CLT-WATER-WATER-2026','CON-CLT-WATER-WATER-2026',6.2,0.578),
('VEND-NVENERGY','COM-ELEC','ELEC','RC-NVENERGY-ELEC','RS-NVENERGY-ELEC-2026','CON-NVENERGY-ELEC-2026',0.113,0.648),
('VEND-NVENERGY','COM-GAS','GAS','RC-NVENERGY-GAS','RS-NVENERGY-GAS-2026','CON-NVENERGY-GAS-2026',0.85,0.667),
('VEND-LAS-WATER','COM-WATER','WATER','RC-LAS-WATER-WATER','RS-LAS-WATER-WATER-2026','CON-LAS-WATER-WATER-2026',7.6,0.578),
('VEND-AEPOHIO','COM-ELEC','ELEC','RC-AEPOHIO-ELEC','RS-AEPOHIO-ELEC-2026','CON-AEPOHIO-ELEC-2026',0.122,0.648),
('VEND-COLUMBIAGAS','COM-GAS','GAS','RC-COLUMBIAGAS-GAS','RS-COLUMBIAGAS-GAS-2026','CON-COLUMBIAGAS-GAS-2026',0.85,0.667),
('VEND-CMH-WATER','COM-WATER','WATER','RC-CMH-WATER-WATER','RS-CMH-WATER-WATER-2026','CON-CMH-WATER-WATER-2026',6.5,0.578)
 AS s(vendor_id,commodity_id,comm_short,rate_class_id,rate_schedule_id,contract_id,rate_total,supply_share);

CREATE OR REPLACE TEMP VIEW more_vendors AS SELECT * FROM VALUES
('VEND-PEPCO','PEPCO','Pepco (Potomac Electric Power Company)','701 Ninth Street NW','Washington','DC','20068'),
('VEND-WASHGAS','WASHGAS','Washington Gas Light Company','1000 Maine Avenue SW','Washington','DC','20080'),
('VEND-DC-WATER','DC-WATER','DC Water','1385 Canal Street SE','Washington','DC','20032'),
('VEND-XCEL','XCEL','Xcel Energy','1800 Larimer Street','Denver','CO','80202'),
('VEND-MSP-WATER','MSP-WATER','Minneapolis Public Works Water','350 South 5th Street','Minneapolis','MN','55415'),
('VEND-PGE','PGE','Portland General Electric','121 SW Salmon Street','Portland','OR','97204'),
('VEND-NWNATURAL','NWNATURAL','NW Natural','250 SW Taylor Street','Portland','OR','97209'),
('VEND-PDX-WATER','PDX-WATER','Portland Water Bureau','1120 SW 5th Avenue','Portland','OR','97204'),
('VEND-SDGE','SDGE','San Diego Gas and Electric','8326 Century Park Court','San Diego','CA','92123'),
('VEND-SAN-WATER','SAN-WATER','San Diego Public Utilities Water','9192 Topaz Way','San Diego','CA','92101'),
('VEND-NES','NES','Nashville Electric Service','1214 Church Street','Nashville','TN','37210'),
('VEND-PIEDMONT','PIEDMONT','Piedmont Natural Gas','4720 Piedmont Row Drive','Charlotte','NC','28202'),
('VEND-BNA-WATER','BNA-WATER','Metro Water Services Nashville','1600 Second Avenue North','Nashville','TN','37210'),
('VEND-DUKE','DUKE','Duke Energy','526 South Church Street','Charlotte','NC','28202'),
('VEND-CLT-WATER','CLT-WATER','Charlotte Water','4222 Westmont Drive','Charlotte','NC','28208'),
('VEND-NVENERGY','NVENERGY','NV Energy','6226 West Sahara Avenue','Las Vegas','NV','89151'),
('VEND-LAS-WATER','LAS-WATER','Las Vegas Valley Water District','1001 South Valley View Boulevard','Las Vegas','NV','89153'),
('VEND-AEPOHIO','AEPOHIO','AEP Ohio','850 Tech Center Drive','Columbus','OH','43215'),
('VEND-COLUMBIAGAS','COLUMBIAGAS','Columbia Gas of Ohio','290 West Nationwide Boulevard','Columbus','OH','43215'),
('VEND-CMH-WATER','CMH-WATER','Columbus Department of Public Utilities Water','910 Dublin Road','Columbus','OH','43215')
 AS s(vendor_id,vendor_code,vendor_name,remit_address,remit_city,remit_state,remit_postal_code);

-- ===== 1. Vendors =====
MERGE INTO dim_vendor t USING more_vendors s ON t.vendor_id=s.vendor_id
WHEN NOT MATCHED THEN INSERT (vendor_id,vendor_code,vendor_name,vendor_type,payment_terms,vendor_status,remit_to_name,remit_address,
 remit_city,remit_state,remit_postal_code,remit_country_code,created_at,updated_at)
VALUES (s.vendor_id,s.vendor_code,s.vendor_name,'Utility','Net 30','Active',s.vendor_name,s.remit_address,
 s.remit_city,s.remit_state,s.remit_postal_code,'US',current_timestamp(),current_timestamp());

-- ===== 2. Properties =====
MERGE INTO dim_property t USING more_props s ON t.property_id=s.property_id
WHEN NOT MATCHED THEN INSERT (property_id,property_code,property_name,property_type,ownership_type,address_line_1,city,county,
 state_code,state_name,postal_code,country_code,country_name,timezone,latitude,longitude,gross_area_sqft,
 rentable_area_sqft,operating_status,created_at,updated_at)
VALUES (s.property_id,s.property_code,s.property_name,s.property_type,s.ownership_type,s.address_line_1,s.city,s.county,
 s.state_code,s.state_name,s.postal_code,'US','United States',s.timezone,s.latitude,s.longitude,s.gross_area_sqft,
 s.gross_area_sqft*0.90,'Active',current_timestamp(),current_timestamp());

-- ===== 3. Rate classes, schedules, components, contracts (one set per utility and commodity) =====
MERGE INTO dim_rate_class t
USING (SELECT u.rate_class_id,concat(u.comm_short,'-COMM') rate_class_code,concat(v.vendor_name,' Commercial ',initcap(u.comm_short)) rate_class_name,
              u.vendor_id,u.commodity_id FROM more_utils u JOIN more_vendors v ON v.vendor_id=u.vendor_id) s
ON t.rate_class_id=s.rate_class_id
WHEN NOT MATCHED THEN INSERT (rate_class_id,rate_class_code,rate_class_name,utility_vendor_id,commodity_id,customer_segment,
 voltage_level,demand_threshold_kw,description,effective_start_date,effective_end_date,is_active,created_at)
VALUES (s.rate_class_id,s.rate_class_code,s.rate_class_name,s.vendor_id,s.commodity_id,'Commercial','N/A',NULL,
 'Synthetic US commercial tariff class',DATE'2025-01-01',DATE'2027-12-31',TRUE,current_timestamp());

MERGE INTO dim_rate_schedule t
USING (SELECT u.*,v.vendor_name FROM more_utils u JOIN more_vendors v ON v.vendor_id=u.vendor_id) s ON t.rate_schedule_id=s.rate_schedule_id
WHEN NOT MATCHED THEN INSERT (rate_schedule_id,rate_code,rate_name,rate_class_id,utility_vendor_id,commodity_id,
 rate_basis,currency_code,effective_start_date,effective_end_date,billing_cycle,demand_charge_applicable,tax_applicable,rate_status,created_at)
VALUES (s.rate_schedule_id,concat(s.comm_short,'-2026'),concat(s.vendor_name,' ',initcap(s.comm_short),' 2026'),s.rate_class_id,s.vendor_id,s.commodity_id,
 'Fixed','USD',DATE'2025-01-01',DATE'2027-12-31','Monthly',FALSE,TRUE,'Active',current_timestamp());

MERGE INTO fact_rate_component t
USING (SELECT concat(u.rate_class_id,'-',k.code) rate_component_id,u.rate_schedule_id,k.code component_code,
              CASE k.code WHEN 'SUPPLY' THEN 'Supply' ELSE 'Delivery' END component_name,
              CASE k.code WHEN 'SUPPLY' THEN 'Supply' ELSE 'Delivery' END charge_type,
              CASE u.commodity_id WHEN 'COM-ELEC' THEN 'Per kWh' WHEN 'COM-GAS' THEN 'Per therm' ELSE 'Per CCF' END calculation_basis,
              round(u.rate_total*CASE k.code WHEN 'SUPPLY' THEN u.supply_share ELSE 1-u.supply_share END,4) unit_rate,
              CASE u.commodity_id WHEN 'COM-ELEC' THEN 'kWh' WHEN 'COM-GAS' THEN 'therm' ELSE 'CCF' END unit_of_measure
       FROM more_utils u CROSS JOIN (SELECT 'SUPPLY' code UNION ALL SELECT 'DELIVERY') k) s
ON t.rate_component_id=s.rate_component_id
WHEN NOT MATCHED THEN INSERT (rate_component_id,rate_schedule_id,component_code,component_name,charge_type,
 calculation_basis,unit_rate,unit_of_measure,currency_code,effective_start_date,effective_end_date,created_at)
VALUES (s.rate_component_id,s.rate_schedule_id,s.component_code,s.component_name,s.charge_type,s.calculation_basis,
 s.unit_rate,s.unit_of_measure,'USD',DATE'2025-01-01',DATE'2027-12-31',current_timestamp());

MERGE INTO dim_contract t
USING (SELECT u.*,v.vendor_name FROM more_utils u JOIN more_vendors v ON v.vendor_id=u.vendor_id) s ON t.contract_id=s.contract_id
WHEN NOT MATCHED THEN INSERT (contract_id,contract_number,contract_name,supplier_vendor_id,broker_vendor_id,contract_type,
 commodity_id,rate_class_id,rate_schedule_id,contract_start_date,contract_end_date,auto_renewal_flag,renewal_notice_days,
 termination_notice_days,pricing_type,currency_code,estimated_annual_value,payment_terms,contract_status,signed_date,notes,created_at,updated_at)
VALUES (s.contract_id,replace(s.contract_id,'CON-','CTR-'),concat(s.vendor_name,' ',initcap(s.comm_short),' Service Agreement - Test'),s.vendor_id,NULL,'Utility Service',
 s.commodity_id,s.rate_class_id,s.rate_schedule_id,DATE'2025-01-01',DATE'2027-12-31',TRUE,90,30,'Fixed','USD',
 CASE s.commodity_id WHEN 'COM-ELEC' THEN 900000.00 WHEN 'COM-GAS' THEN 220000.00 ELSE 60000.00 END,
 'Net 30','Active',DATE'2024-12-10','Fictional test contract only.',current_timestamp(),current_timestamp());

UPDATE dim_rate_schedule SET contract_id=replace(rate_schedule_id,'RS-','CON-')
WHERE contract_id IS NULL AND rate_schedule_id IN (SELECT rate_schedule_id FROM more_utils);

-- ===== 4. Per-property services, accounts, meters, contract links =====
CREATE OR REPLACE TEMP VIEW more_accounts AS
SELECT p.property_id,p.property_code,p.property_name,p.address_line_1,p.city,p.state_code,p.postal_code,c.commodity_id,c.short,
       CASE c.commodity_id WHEN 'COM-ELEC' THEN p.elec_vendor WHEN 'COM-GAS' THEN p.gas_vendor ELSE p.water_vendor END vendor_id,
       concat('UA-',p.property_id,'-',c.short) utility_account_id,
       concat('PS-',p.property_id,'-',c.commodity_id) property_service_id
FROM more_props p CROSS JOIN (SELECT 'COM-ELEC' commodity_id,'ELEC' short UNION ALL SELECT 'COM-GAS','GAS' UNION ALL SELECT 'COM-WATER','WATER') c;

MERGE INTO bridge_property_commodity_service t USING more_accounts s ON t.property_service_id=s.property_service_id
WHEN NOT MATCHED THEN INSERT (property_service_id,property_id,commodity_id,service_location_code,service_address,
 utility_vendor_id,service_start_date,service_status,is_common_area,created_at)
VALUES (s.property_service_id,s.property_id,s.commodity_id,'MAIN',s.address_line_1,s.vendor_id,DATE'2025-01-01','Active',TRUE,current_timestamp());

MERGE INTO dim_utility_account t
USING (SELECT a.*,u.rate_class_id FROM more_accounts a JOIN more_utils u ON u.vendor_id=a.vendor_id AND u.commodity_id=a.commodity_id) s
ON t.utility_account_id=s.utility_account_id
WHEN NOT MATCHED THEN INSERT (utility_account_id,account_number,account_name,property_id,property_service_id,commodity_id,
 utility_vendor_id,billing_address,billing_city,billing_state,billing_postal_code,billing_country_code,rate_class_id,
 payment_method,payment_terms,account_open_date,account_status,cost_center,general_ledger_account,currency_code,created_at,updated_at)
VALUES (s.utility_account_id,concat('ACCT-',s.property_code,'-',s.short),concat(s.property_name,' ',initcap(s.short),' account'),s.property_id,s.property_service_id,s.commodity_id,
 s.vendor_id,s.address_line_1,s.city,s.state_code,s.postal_code,'US',s.rate_class_id,'ACH','Net 30',
 DATE'2025-01-01','Active',concat('CC-',s.property_code),
 CASE s.commodity_id WHEN 'COM-ELEC' THEN '610100' WHEN 'COM-GAS' THEN '610200' ELSE '610300' END,'USD',current_timestamp(),current_timestamp());

MERGE INTO dim_meter t
USING (SELECT a.property_id,a.property_code,a.property_name,a.commodity_id,a.utility_account_id,a.property_service_id,
              concat('MTR-',a.property_code,'-',m.suffix) meter_id,concat('US-',a.property_code,'-',m.suffix) meter_number,
              concat(a.property_name,' ',m.label) meter_name,m.meter_type,m.meter_role,m.uom,m.interval_minutes,m.tenant_space
       FROM more_accounts a JOIN (SELECT * FROM VALUES
         ('COM-ELEC','ELEC-MAIN','Electric Main Meter','Interval','Revenue','kWh',60,'House'),
         ('COM-ELEC','ELEC-HVAC','HVAC Electricity Meter','Submeter','Tenant Allocation','kWh',60,'HVAC'),
         ('COM-GAS','GAS-MAIN','Gas Main Meter','Interval','Revenue','therm',1440,'House'),
         ('COM-WATER','WATER-MAIN','Water Main Meter','Interval','Revenue','CCF',1440,'House')
         AS m(commodity_id,suffix,label,meter_type,meter_role,uom,interval_minutes,tenant_space)) m ON m.commodity_id=a.commodity_id) s
ON t.meter_id=s.meter_id
WHEN NOT MATCHED THEN INSERT (meter_id,meter_number,meter_name,property_id,property_service_id,utility_account_id,
 commodity_id,meter_type,meter_role,unit_of_measure,multiplier,meter_manufacturer,meter_model,meter_serial_number,
 installation_date,interval_minutes,is_smart_meter,meter_status,tenant_space,created_at,updated_at)
VALUES (s.meter_id,s.meter_number,s.meter_name,s.property_id,s.property_service_id,s.utility_account_id,
 s.commodity_id,s.meter_type,s.meter_role,s.uom,1.0,'Synthetic Meter Co.','SM-100',concat('SN-',s.meter_id),DATE'2025-01-01',
 s.interval_minutes,TRUE,'Active',s.tenant_space,current_timestamp(),current_timestamp());

MERGE INTO bridge_property_contract t
USING (SELECT DISTINCT concat('PC-',a.property_id,'-',u.contract_id) property_contract_id,a.property_id,u.contract_id
       FROM more_accounts a JOIN more_utils u ON u.vendor_id=a.vendor_id AND u.commodity_id=a.commodity_id) s
ON t.property_contract_id=s.property_contract_id
WHEN NOT MATCHED THEN INSERT (property_contract_id,property_id,contract_id,allocation_pct,effective_start_date,effective_end_date,created_at)
VALUES (s.property_contract_id,s.property_id,s.contract_id,100.0000,DATE'2025-01-01',DATE'2027-12-31',current_timestamp());

MERGE INTO bridge_meter_contract t
USING (SELECT concat('MC-',m.meter_id) meter_contract_id,m.property_id,m.meter_id,u.contract_id
       FROM dim_meter m JOIN more_accounts a ON a.utility_account_id=m.utility_account_id
       JOIN more_utils u ON u.vendor_id=a.vendor_id AND u.commodity_id=a.commodity_id) s
ON t.meter_contract_id=s.meter_contract_id
WHEN NOT MATCHED THEN INSERT (meter_contract_id,property_id,meter_id,contract_id,effective_start_date,effective_end_date,allocation_pct,created_at)
VALUES (s.meter_contract_id,s.property_id,s.meter_id,s.contract_id,DATE'2025-01-01',DATE'2027-12-31',100.0000,current_timestamp());

-- ===== 5. Usage: Jan 2025 - Dec 2026, sized by building area and climate =====
MERGE INTO fact_property_energy_usage t
USING (
 WITH months AS (SELECT explode(sequence(DATE'2025-01-01',DATE'2026-12-01',INTERVAL 1 MONTH)) month_start),
 meter_base AS (
   SELECT m.meter_id,m.property_id,m.utility_account_id,m.commodity_id,a.vendor_id,u.contract_id,u.rate_schedule_id,u.rate_total,
          m.unit_of_measure,p.gross_area_sqft/168000.0 scale,p.heat_factor,p.cool_factor
   FROM dim_meter m JOIN more_accounts a ON a.utility_account_id=m.utility_account_id
   JOIN more_utils u ON u.vendor_id=a.vendor_id AND u.commodity_id=a.commodity_id
   JOIN more_props p ON p.property_id=m.property_id
   WHERE m.meter_status='Active'
 ),
 generated AS (
   SELECT b.*,mo.month_start,
     CASE
       WHEN b.commodity_id='COM-ELEC' THEN
         (CASE WHEN b.meter_id LIKE '%HVAC' THEN 17000 ELSE 48000 END + pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),12000))*b.scale
         * CASE WHEN month(mo.month_start) IN (6,7,8) THEN b.cool_factor WHEN month(mo.month_start) IN (5,9) THEN 1+(b.cool_factor-1)*0.4
                WHEN month(mo.month_start) IN (12,1,2) THEN 1.05 ELSE 0.95 END
       WHEN b.commodity_id='COM-GAS' THEN
         (1000 + pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),800))*b.scale
         * CASE WHEN month(mo.month_start) IN (12,1,2) THEN b.heat_factor WHEN month(mo.month_start) IN (3,11) THEN 1+(b.heat_factor-1)*0.4
                WHEN month(mo.month_start) IN (4,10) THEN 0.9 ELSE 0.45 END
       ELSE (150 + pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),120))*b.scale
     END usage_raw
   FROM meter_base b CROSS JOIN months mo
 ),
 sized AS (SELECT *,CAST(greatest(round(usage_raw,0),1) AS DECIMAL(20,6)) usage_quantity FROM generated)
 SELECT concat('USAGE-',meter_id,'-',date_format(month_start,'yyyyMM')) property_energy_usage_id,
        property_id,meter_id,utility_account_id,commodity_id,vendor_id,contract_id,rate_schedule_id,
        month_start period_start_date,last_day(month_start) period_end_date,usage_quantity,unit_of_measure usage_unit,
        CASE WHEN commodity_id='COM-ELEC' THEN usage_quantity/720.0 WHEN commodity_id='COM-GAS' THEN usage_quantity/30.0 END peak_demand_quantity,
        CASE WHEN commodity_id='COM-ELEC' THEN 'kW' WHEN commodity_id='COM-GAS' THEN 'therm/day' END peak_demand_unit,
        CAST(NULL AS DECIMAL(9,6)) power_factor,
        CAST(CASE WHEN commodity_id='COM-ELEC' THEN 68.0 END AS DECIMAL(9,4)) load_factor_pct,
        CAST(usage_quantity*rate_total AS DECIMAL(20,2)) cost_amount,'USD' currency_code,
        CAST(CASE commodity_id WHEN 'COM-ELEC' THEN usage_quantity*0.386 WHEN 'COM-GAS' THEN usage_quantity*5.30 ELSE 0 END AS DECIMAL(20,6)) emissions_kg_co2e,
        FALSE is_estimated,'SYNTHETIC_MORE_US' source_system,
        concat('MOREUS-',meter_id,'-',date_format(month_start,'yyyyMM')) source_record_id,current_timestamp() created_at
 FROM sized
) s ON t.property_energy_usage_id=s.property_energy_usage_id
WHEN NOT MATCHED THEN INSERT (property_energy_usage_id,property_id,meter_id,utility_account_id,commodity_id,vendor_id,
 contract_id,rate_schedule_id,period_start_date,period_end_date,usage_quantity,usage_unit,peak_demand_quantity,
 peak_demand_unit,power_factor,load_factor_pct,cost_amount,currency_code,emissions_kg_co2e,is_estimated,
 source_system,source_record_id,created_at)
VALUES (s.property_energy_usage_id,s.property_id,s.meter_id,s.utility_account_id,s.commodity_id,s.vendor_id,
 s.contract_id,s.rate_schedule_id,s.period_start_date,s.period_end_date,s.usage_quantity,s.usage_unit,
 s.peak_demand_quantity,s.peak_demand_unit,s.power_factor,s.load_factor_pct,s.cost_amount,s.currency_code,
 s.emissions_kg_co2e,s.is_estimated,s.source_system,s.source_record_id,s.created_at);

-- ===== 6. Meter readings =====
MERGE INTO fact_meter_reading t
USING (
 WITH cumulative AS (
   SELECT u.*,SUM(u.usage_quantity) OVER (PARTITION BY u.meter_id ORDER BY u.period_start_date
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) cumulative_reading
   FROM fact_property_energy_usage u WHERE u.source_system='SYNTHETIC_MORE_US'
 )
 SELECT concat('READ-',meter_id,'-',date_format(period_start_date,'yyyyMM')) meter_reading_id,
        property_id,meter_id,utility_account_id,commodity_id,CAST(period_start_date AS TIMESTAMP) reading_start_ts,
        CAST(date_add(period_end_date,1) AS TIMESTAMP) reading_end_ts,period_end_date reading_date,
        'Actual' reading_type,'Synthetic AMI' reading_source,
        CAST(cumulative_reading-usage_quantity AS DECIMAL(20,6)) previous_reading,
        CAST(cumulative_reading AS DECIMAL(20,6)) current_reading,usage_quantity consumption_quantity,
        usage_unit unit_of_measure,1.0 multiplier,peak_demand_quantity demand_quantity,peak_demand_unit demand_unit,
        'Validated' data_quality_status,current_timestamp() ingestion_timestamp,source_record_id
 FROM cumulative
) s ON t.meter_reading_id=s.meter_reading_id
WHEN NOT MATCHED THEN INSERT (meter_reading_id,property_id,meter_id,utility_account_id,commodity_id,reading_start_ts,
 reading_end_ts,reading_date,reading_type,reading_source,previous_reading,current_reading,consumption_quantity,
 unit_of_measure,multiplier,demand_quantity,demand_unit,data_quality_status,ingestion_timestamp,source_record_id)
VALUES (s.meter_reading_id,s.property_id,s.meter_id,s.utility_account_id,s.commodity_id,s.reading_start_ts,
 s.reading_end_ts,s.reading_date,s.reading_type,s.reading_source,s.previous_reading,s.current_reading,
 s.consumption_quantity,s.unit_of_measure,s.multiplier,s.demand_quantity,s.demand_unit,s.data_quality_status,
 s.ingestion_timestamp,s.source_record_id);

-- ===== 7. Bills and bill lines =====
MERGE INTO fact_energy_bill t
USING (
 SELECT concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')) energy_bill_id,
        concat(upper(substr(vendor_id,6,4)),'-',date_format(period_start_date,'yyyyMM'),'-',substr(commodity_id,5)) bill_number,
        property_id,utility_account_id,vendor_id,contract_id,period_start_date bill_period_start,
        period_end_date bill_period_end,date_add(period_end_date,5) invoice_date,date_add(period_end_date,35) due_date,
        SUM(usage_quantity) total_usage_quantity,usage_unit,
        CAST(SUM(cost_amount)*0.94 AS DECIMAL(20,2)) subtotal_amount,
        CAST(SUM(cost_amount)*0.06 AS DECIMAL(20,2)) tax_amount,
        CAST(SUM(cost_amount) AS DECIMAL(20,2)) total_amount,'USD' currency_code,
        CASE WHEN period_start_date<=DATE'2026-10-01' THEN CAST(SUM(cost_amount) AS DECIMAL(20,2)) ELSE 0 END amount_paid,
        CASE WHEN period_start_date<=DATE'2026-10-01' THEN 0 ELSE CAST(SUM(cost_amount) AS DECIMAL(20,2)) END balance_amount,
        CASE WHEN period_start_date<=DATE'2026-10-01' THEN 'Paid' ELSE 'Open' END payment_status,
        'Posted' bill_status,current_timestamp() created_at
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_MORE_US'
 GROUP BY utility_account_id,commodity_id,property_id,vendor_id,contract_id,period_start_date,period_end_date,usage_unit
) s ON t.energy_bill_id=s.energy_bill_id
WHEN NOT MATCHED THEN INSERT (energy_bill_id,bill_number,property_id,utility_account_id,vendor_id,contract_id,
 bill_period_start,bill_period_end,invoice_date,due_date,total_usage_quantity,usage_unit,subtotal_amount,tax_amount,
 total_amount,currency_code,amount_paid,balance_amount,payment_status,bill_status,created_at)
VALUES (s.energy_bill_id,s.bill_number,s.property_id,s.utility_account_id,s.vendor_id,s.contract_id,
 s.bill_period_start,s.bill_period_end,s.invoice_date,s.due_date,s.total_usage_quantity,s.usage_unit,s.subtotal_amount,
 s.tax_amount,s.total_amount,s.currency_code,s.amount_paid,s.balance_amount,s.payment_status,s.bill_status,s.created_at);

MERGE INTO fact_energy_bill_line t
USING (
 SELECT concat('BL-MU-',c.rate_component_id,'-',u.meter_id,'-',date_format(u.period_start_date,'yyyyMM')) energy_bill_line_id,
        concat('BILL-',u.utility_account_id,'-',date_format(u.period_start_date,'yyyyMM')) energy_bill_id,
        u.property_id,u.meter_id,u.commodity_id,u.rate_schedule_id,c.rate_component_id,
        concat(mu.comm_short,'-',c.component_code) charge_code,
        concat(CASE u.commodity_id WHEN 'COM-ELEC' THEN 'Electricity ' WHEN 'COM-GAS' THEN 'Natural gas ' ELSE 'Water ' END,lower(c.component_name)) charge_description,
        c.charge_type,u.usage_quantity quantity,u.usage_unit unit_of_measure,c.unit_rate,
        CAST(u.usage_quantity*c.unit_rate AS DECIMAL(20,2)) line_amount,'USD' currency_code,current_timestamp() created_at
 FROM fact_property_energy_usage u
 JOIN more_utils mu ON mu.vendor_id=u.vendor_id AND mu.commodity_id=u.commodity_id
 JOIN fact_rate_component c ON c.rate_schedule_id=mu.rate_schedule_id AND c.charge_type IN ('Supply','Delivery')
 WHERE u.source_system='SYNTHETIC_MORE_US'
) s ON t.energy_bill_line_id=s.energy_bill_line_id
WHEN NOT MATCHED THEN INSERT (energy_bill_line_id,energy_bill_id,property_id,meter_id,commodity_id,rate_schedule_id,
 rate_component_id,charge_code,charge_description,charge_type,quantity,unit_of_measure,unit_rate,line_amount,currency_code,created_at)
VALUES (s.energy_bill_line_id,s.energy_bill_id,s.property_id,s.meter_id,s.commodity_id,s.rate_schedule_id,
 s.rate_component_id,s.charge_code,s.charge_description,s.charge_type,s.quantity,s.unit_of_measure,s.unit_rate,
 s.line_amount,s.currency_code,s.created_at);

-- ===== 8. Purchase orders, vendor invoices, invoice lines and payments (one per bill) =====
CREATE OR REPLACE TEMP VIEW more_bills AS
SELECT b.*,replace(b.energy_bill_id,'BILL-','') AS key_id,
       (SELECT min(meter_id) FROM dim_meter m WHERE m.utility_account_id=b.utility_account_id) AS meter_id,
       CASE WHEN b.utility_account_id LIKE '%-ELEC' THEN 'COM-ELEC' WHEN b.utility_account_id LIKE '%-GAS' THEN 'COM-GAS' ELSE 'COM-WATER' END AS commodity_id
FROM fact_energy_bill b WHERE b.property_id IN (SELECT property_id FROM more_props);

MERGE INTO fact_purchase_order t USING more_bills s ON t.purchase_order_id=concat('PO-',s.key_id)
WHEN NOT MATCHED THEN INSERT (purchase_order_id,purchase_order_number,property_id,vendor_id,contract_id,order_date,
 requested_delivery_date,approved_date,currency_code,subtotal_amount,tax_amount,total_amount,buyer_name,department,
 cost_center,approval_status,purchase_order_status,description,created_at)
VALUES (concat('PO-',s.key_id),concat('PO-',s.bill_number),s.property_id,s.vendor_id,s.contract_id,s.bill_period_start,
 s.bill_period_end,s.bill_period_start,'USD',s.subtotal_amount,s.tax_amount,s.total_amount,
 'Energy Procurement Team','Facilities',concat('CC-',substr(s.property_id,6,7)),'Approved',
 CASE WHEN s.payment_status='Paid' THEN 'Closed' ELSE 'Open' END,
 concat('Utility service for ',date_format(s.bill_period_start,'MMM yyyy')),current_timestamp());

MERGE INTO fact_purchase_order_line t USING more_bills s ON t.purchase_order_line_id=concat('POL-',s.key_id)
WHEN NOT MATCHED THEN INSERT (purchase_order_line_id,purchase_order_id,property_id,commodity_id,meter_id,item_description,
 procurement_category,quantity,unit_of_measure,unit_price,line_amount,currency_code,requested_start_date,requested_end_date,created_at)
VALUES (concat('POL-',s.key_id),concat('PO-',s.key_id),s.property_id,s.commodity_id,s.meter_id,
 CASE s.commodity_id WHEN 'COM-ELEC' THEN 'Electric service' WHEN 'COM-GAS' THEN 'Natural gas service' ELSE 'Water and sewer service' END,
 CASE s.commodity_id WHEN 'COM-ELEC' THEN 'Electricity Supply' WHEN 'COM-GAS' THEN 'Gas Supply' ELSE 'Water Service' END,
 1,'Each',s.total_amount,s.total_amount,'USD',s.bill_period_start,s.bill_period_end,current_timestamp());

MERGE INTO fact_vendor_invoice t USING more_bills s ON t.vendor_invoice_id=concat('VINV-',s.key_id)
WHEN NOT MATCHED THEN INSERT (vendor_invoice_id,vendor_invoice_number,vendor_id,property_id,contract_id,purchase_order_id,
 invoice_date,due_date,subtotal_amount,tax_amount,total_amount,currency_code,invoice_status,approval_status,created_at)
VALUES (concat('VINV-',s.key_id),s.bill_number,s.vendor_id,s.property_id,s.contract_id,concat('PO-',s.key_id),
 s.invoice_date,s.due_date,s.subtotal_amount,s.tax_amount,s.total_amount,'USD',
 CASE WHEN s.payment_status='Paid' THEN 'Paid' ELSE 'Approved' END,'Approved',current_timestamp());

MERGE INTO fact_vendor_invoice_line t USING more_bills s ON t.vendor_invoice_line_id=concat('VIL-',s.key_id)
WHEN NOT MATCHED THEN INSERT (vendor_invoice_line_id,vendor_invoice_id,purchase_order_line_id,property_id,commodity_id,description,
 quantity,unit_of_measure,unit_price,line_amount,currency_code,created_at)
VALUES (concat('VIL-',s.key_id),concat('VINV-',s.key_id),concat('POL-',s.key_id),s.property_id,s.commodity_id,
 CASE s.commodity_id WHEN 'COM-ELEC' THEN 'Electric charges' WHEN 'COM-GAS' THEN 'Gas charges' ELSE 'Water and sewer charges' END,
 1,'Each',s.total_amount,s.total_amount,'USD',current_timestamp());

MERGE INTO fact_vendor_payment t USING (SELECT * FROM more_bills WHERE payment_status='Paid') s ON t.vendor_payment_id=concat('PAY-VINV-',s.key_id)
WHEN NOT MATCHED THEN INSERT (vendor_payment_id,vendor_invoice_id,vendor_id,property_id,payment_date,payment_reference,
 payment_method,payment_amount,currency_code,payment_status,created_at)
VALUES (concat('PAY-VINV-',s.key_id),concat('VINV-',s.key_id),s.vendor_id,s.property_id,date_add(s.invoice_date,25),
 concat('ACH-',s.bill_number),'ACH',s.total_amount,'USD','Paid',current_timestamp());

-- ===== 9. Weather (from each city's typical temperatures), solar generation, grid reliability, sustainability =====
INSERT INTO fact_property_weather_monthly
SELECT concat('WX-',p.property_id,'-',date_format(m.month_start,'yyyyMM')),p.property_id,m.month_start,
       round(p.mean_temp_f+p.temp_amp_f*cos(2*pi()*(month(m.month_start)-7)/12.0)+(pmod(hash(p.code,m.month_start),50)-25)/10.0,1),
       round(greatest(0,65-(p.mean_temp_f+p.temp_amp_f*cos(2*pi()*(month(m.month_start)-7)/12.0)))*day(last_day(m.month_start))),
       round(greatest(0,(p.mean_temp_f+p.temp_amp_f*cos(2*pi()*(month(m.month_start)-7)/12.0))-65)*day(last_day(m.month_start))),
       65,'Sample data extended'
FROM more_props p CROSS JOIN (SELECT explode(sequence(DATE'2025-01-01',DATE'2026-12-01',INTERVAL 1 MONTH)) month_start) m
WHERE NOT EXISTS (SELECT 1 FROM fact_property_weather_monthly x WHERE x.weather_id=concat('WX-',p.property_id,'-',date_format(m.month_start,'yyyyMM')));

INSERT INTO fact_property_generation
SELECT replace(s.generation_id,'NYC',p.code),p.property_id,s.month_start_date,s.energy_source,s.installed_capacity_kw,
       round(s.generation_kwh*p.solar_factor),s.capacity_factor_pct,round(s.self_consumed_kwh*p.solar_factor),round(s.exported_kwh*p.solar_factor),
       s.emissions_avoided_tco2e,s.availability_pct,'Sample data extended'
FROM fact_property_generation s CROSS JOIN more_props p WHERE s.property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_generation x WHERE x.generation_id=replace(s.generation_id,'NYC',p.code));

INSERT INTO fact_property_grid_reliability
SELECT replace(s.grid_record_id,'NYC',p.code),p.property_id,s.month_start_date,s.grid_availability_pct,s.outage_count,s.outage_duration_minutes,
       s.voltage_sag_events,s.power_factor,s.distribution_loss_pct,round(s.peak_demand_kw*p.gross_area_sqft/142000.0,1),round(s.avg_demand_kw*p.gross_area_sqft/142000.0,1),
       s.load_factor_pct,'Sample data extended'
FROM fact_property_grid_reliability s CROSS JOIN more_props p WHERE s.property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_grid_reliability x WHERE x.grid_record_id=replace(s.grid_record_id,'NYC',p.code));

INSERT INTO fact_property_sustainability_monthly
SELECT replace(s.record_id,'NYC',p.code),p.property_id,s.month_start_date,s.renewable_electricity_pct,
       round(s.waste_generated_kg*p.gross_area_sqft/142000.0),round(s.waste_diverted_kg*p.gross_area_sqft/142000.0),'Sample data extended'
FROM fact_property_sustainability_monthly s CROSS JOIN more_props p WHERE s.property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_sustainability_monthly x WHERE x.record_id=replace(s.record_id,'NYC',p.code));

INSERT INTO fact_property_sustainability_goal
SELECT replace(s.goal_id,'NYC',p.code),p.property_id,s.goal_name,s.metric,s.baseline_year,s.target_year,s.target_value,s.unit,'Sample data extended'
FROM fact_property_sustainability_goal s CROSS JOIN more_props p WHERE s.property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_sustainability_goal x WHERE x.goal_id=replace(s.goal_id,'NYC',p.code));

MERGE INTO fact_property_certification t
USING (SELECT concat('CERT-',p.code,'-',k.n) certification_id,p.property_id,k.certification,
              CASE WHEN k.n='01' THEN element_at(array('Silver','Gold','Gold','Platinum'),1+pmod(hash(p.code),4)) ELSE concat('Score ',75+pmod(hash(p.code,'es'),18)) END level_or_score,
              CASE WHEN k.n='01' THEN CAST(NULL AS DOUBLE) ELSE CAST(75+pmod(hash(p.code,'es'),18) AS DOUBLE) END score_value,
              CASE WHEN k.n='01' THEN add_months(DATE'2023-03-01',pmod(hash(p.code),18)) ELSE add_months(DATE'2026-01-15',-pmod(hash(p.code),10)) END awarded_date,
              CASE WHEN k.n='01' THEN add_months(DATE'2023-03-01',pmod(hash(p.code),18)+60) ELSE add_months(DATE'2026-01-15',-pmod(hash(p.code),10)+12) END expiry_date
       FROM more_props p CROSS JOIN (SELECT '01' n,'LEED' certification UNION ALL SELECT '02','ENERGY STAR') k) s
ON t.certification_id=s.certification_id
WHEN NOT MATCHED THEN INSERT (certification_id,property_id,certification,level_or_score,score_value,awarded_date,expiry_date,cert_status,data_source)
VALUES (s.certification_id,s.property_id,s.certification,s.level_or_score,s.score_value,s.awarded_date,s.expiry_date,
 CASE WHEN s.expiry_date<current_date() THEN 'Expired' WHEN s.expiry_date<=date_add(current_date(),30) THEN 'Expiring Soon' ELSE 'Active' END,'Sample data extended');

-- ===== 10. Equipment and maintenance =====
INSERT INTO dim_property_asset
SELECT replace(s.asset_id,'NYC',p.code),p.property_id,replace(s.asset_name,'NYC',p.city),s.asset_type,s.asset_category,s.manufacturer,
       add_months(s.install_date,-pmod(hash(p.code,s.asset_id),18)),s.expected_life_years,
       greatest(15,least(95,s.condition_score+pmod(hash(p.code,s.asset_id,'c'),31)-15)),s.asset_status,s.criticality,s.location_in_building,
       round(s.replacement_cost*p.gross_area_sqft/142000.0),'Sample data extended'
FROM dim_property_asset s CROSS JOIN more_props p WHERE s.property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM dim_property_asset x WHERE x.asset_id=replace(s.asset_id,'NYC',p.code));

INSERT INTO fact_asset_maintenance
SELECT concat('WO-',p.code,'-',substr(s.work_order_id,4)),replace(s.asset_id,'NYC',p.code),p.property_id,s.work_type,s.scheduled_date,s.completed_date,
       s.work_status,round(s.cost_amount*(0.8+pmod(hash(p.code,s.work_order_id),50)/100.0),2),s.downtime_hours,
       concat(p.city,' Mechanical Services'),s.notes,'Sample data extended'
FROM fact_asset_maintenance s CROSS JOIN more_props p WHERE s.property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_asset_maintenance x WHERE x.work_order_id=concat('WO-',p.code,'-',substr(s.work_order_id,4)));

-- ===== 11. Benchmark targets, budgets, savings projects, service confirmations =====
MERGE INTO fact_property_benchmark_target t
USING (SELECT concat('BMT-',p.code,'-',m.code) target_id,p.property_id,m.metric,m.unit,
              CAST(round(m.base*(0.9+pmod(hash(p.code,m.code),30)/100.0),2) AS DOUBLE) target_value
       FROM more_props p CROSS JOIN (SELECT * FROM VALUES
         ('COST','Cost per sq ft','USD per sq ft',2.50),('USAGE','Usage per sq ft','kBtu per sq ft',55.0),('EMIS','Emissions per sq ft','kg CO2e per sq ft',9.0)
         AS m(code,metric,unit,base)) m) s
ON t.target_id=s.target_id
WHEN NOT MATCHED THEN INSERT (target_id,property_id,metric,target_value,unit,target_year,notes,created_at,updated_at)
VALUES (s.target_id,s.property_id,s.metric,s.target_value,s.unit,2027,'Sample data extended',current_timestamp(),current_timestamp());

MERGE INTO fact_property_energy_budget t
USING (SELECT concat('BUD-',p.code,'-',y.fy) budget_id,p.property_id,concat(y.fy,' Energy Budget - ',p.property_name) budget_name,y.fy fiscal_year,
              make_date(y.fy,1,1) period_start_date,make_date(y.fy,12,31) period_end_date,
              round(p.gross_area_sqft*(2.55+(y.fy-2026)*0.15+pmod(hash(p.code),30)/100.0),2) budget_amount
       FROM more_props p CROSS JOIN (SELECT 2026 fy UNION ALL SELECT 2027) y) s
ON t.budget_id=s.budget_id
WHEN NOT MATCHED THEN INSERT (budget_id,property_id,budget_name,fiscal_year,commodity_id,period_start_date,period_end_date,budget_amount,currency_code,approval_status,notes,created_at,updated_at)
VALUES (s.budget_id,s.property_id,s.budget_name,s.fiscal_year,NULL,s.period_start_date,s.period_end_date,s.budget_amount,'USD',
 CASE WHEN s.fiscal_year=2026 THEN 'Approved' ELSE 'Draft' END,'Synthetic demonstration budget; not a real finance approval.',current_timestamp(),current_timestamp());

MERGE INTO fact_property_savings_initiative t
USING (SELECT concat('SAV-',p.code,'-',k.n) initiative_id,p.property_id,k.name initiative_name,k.category initiative_category,
              round(k.target*p.gross_area_sqft/168000.0,2) target_savings_amount,round(k.realized*p.gross_area_sqft/168000.0,2) realized_savings_amount
       FROM more_props p CROSS JOIN (SELECT * FROM VALUES
         ('LIGHT','LED Lighting Upgrade','Lighting',13000.0,4100.0),('HVAC','HVAC Controls Tuning','HVAC',21000.0,6200.0) AS k(n,name,category,target,realized)) k) s
ON t.initiative_id=s.initiative_id
WHEN NOT MATCHED THEN INSERT (initiative_id,property_id,initiative_name,initiative_category,target_savings_amount,realized_savings_amount,currency_code,initiative_status,start_date,target_completion_date,notes,created_at,updated_at)
VALUES (s.initiative_id,s.property_id,s.initiative_name,s.initiative_category,s.target_savings_amount,s.realized_savings_amount,'USD','In Progress',DATE'2026-02-01',DATE'2027-02-28',
 'Synthetic demonstration initiative; replace estimates with measured and verified results.',current_timestamp(),current_timestamp());

MERGE INTO fact_property_service_confirmation t
USING (SELECT concat('SVC-SAMPLE-',p.code,'-',k.n) confirmation_id,p.property_id,k.service_name,k.status confirmation_status,k.confirmed service_confirmed,k.start_date
       FROM more_props p CROSS JOIN (SELECT * FROM VALUES
         ('01','Energy Management','Active',DATE'2025-12-05',DATE'2026-01-01'),('02','Bill Audit & Payment','Confirmed',DATE'2026-11-20',DATE'2027-01-01')
         AS k(n,service_name,status,confirmed,start_date)) k) s
ON t.confirmation_id=s.confirmation_id
WHEN NOT MATCHED THEN INSERT (confirmation_id,property_id,service_name,confirmation_status,confirmed_date,service_start_date,contact_name,contact_email,notes,created_at,updated_at)
VALUES (s.confirmation_id,s.property_id,s.service_name,s.confirmation_status,s.service_confirmed,s.start_date,'Jordan Ellis','jordan.ellis@example.com','Sample data',current_timestamp(),current_timestamp());

-- ===== 12. Compliance =====
MERGE INTO dim_compliance_standard t USING (SELECT * FROM VALUES
('STD-NJ-001','NJ-BENCH','New Jersey Commercial Building Energy Benchmarking','State','New Jersey','Benchmarking','Site EUI','kBtu/sq ft/year','DISCLOSE',CAST(NULL AS DOUBLE),DATE'2025-01-01',CAST(NULL AS DATE),'Annual','New Jersey state energy program (sample entry, confirm requirements with the authority)',CAST(NULL AS STRING),TRUE)
 AS v(standard_id,standard_code,standard_name,jurisdiction_level,jurisdiction_name,program_type,metric_name,metric_unit,threshold_operator,threshold_value,effective_start_date,effective_end_date,reporting_frequency,source_authority,source_url,is_active)
) s ON t.standard_id=s.standard_id
WHEN NOT MATCHED THEN INSERT (standard_id,standard_code,standard_name,jurisdiction_level,jurisdiction_name,program_type,metric_name,metric_unit,threshold_operator,threshold_value,effective_start_date,effective_end_date,reporting_frequency,source_authority,source_url,is_active,created_at,updated_at)
VALUES (s.standard_id,s.standard_code,s.standard_name,s.jurisdiction_level,s.jurisdiction_name,s.program_type,s.metric_name,s.metric_unit,s.threshold_operator,s.threshold_value,s.effective_start_date,s.effective_end_date,s.reporting_frequency,s.source_authority,s.source_url,s.is_active,current_timestamp(),current_timestamp());

CREATE OR REPLACE TEMP VIEW more_obligations AS
SELECT concat('OBL-S-',p.code,'-',substr(k.standard_id,7)) obligation_id,concat('RPT-S-',p.code,'-',substr(k.standard_id,7)) report_id,p.*,k.standard_id,
       CASE WHEN pmod(hash(p.code,k.standard_id),4)=0 THEN 'Non-Compliant' ELSE 'Compliant' END compliance_status
FROM more_props p JOIN (SELECT 'STD-S-004' standard_id UNION ALL SELECT 'STD-S-005' UNION ALL SELECT 'STD-S-006' UNION ALL SELECT 'STD-NJ-001') k
  ON k.standard_id<>'STD-NJ-001' OR p.state_code='NJ';

MERGE INTO bridge_property_compliance_obligation t USING more_obligations s ON t.obligation_id=s.obligation_id
WHEN NOT MATCHED THEN INSERT (obligation_id,property_id,standard_id,reporting_frequency,reporting_start_date,reporting_end_date,compliance_status,responsible_owner,next_submission_due_date,created_at,updated_at)
VALUES (s.obligation_id,s.property_id,s.standard_id,'Annual',DATE'2025-01-01',DATE'2025-12-31',s.compliance_status,'Sustainability Manager',DATE'2026-05-01',current_timestamp(),current_timestamp());

MERGE INTO fact_property_compliance_report t USING more_obligations s ON t.report_id=s.report_id
WHEN NOT MATCHED THEN INSERT (report_id,obligation_id,property_id,reporting_period_start,reporting_period_end,energy_use_value,energy_use_unit,water_use_value,water_use_unit,emissions_tco2e,energy_use_intensity,energy_intensity_unit,water_use_intensity,water_intensity_unit,report_status,submission_date,submission_reference,prepared_by,notes,created_at,updated_at)
VALUES (s.report_id,s.obligation_id,s.property_id,DATE'2025-01-01',DATE'2025-12-31',
 round(s.gross_area_sqft*(70+pmod(hash(s.code),30))/1000.0,1),'MMBtu',round(s.gross_area_sqft*(30+pmod(hash(s.code,'w'),15)),1),'gal',
 round(s.gross_area_sqft*0.0092),70+pmod(hash(s.code),30),'kBtu/sq ft/year',30+pmod(hash(s.code,'w'),15),'gal/sq ft/year',
 'Submitted',DATE'2026-04-20',concat('SUB-',s.code,'-2025'),'Sustainability Manager','Sample data',current_timestamp(),current_timestamp());

-- ===== VALIDATION: spend by vendor across all properties =====
SELECT v.vendor_name, count(DISTINCT i.property_id) AS properties, count(*) AS invoices, round(sum(i.total_amount),2) AS invoiced_usd
FROM fact_vendor_invoice i JOIN dim_vendor v ON v.vendor_id=i.vendor_id
GROUP BY v.vendor_name ORDER BY invoiced_usd DESC LIMIT 20;
