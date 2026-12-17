-- Energy 360: PSE&G (Public Service Electric and Gas) sample data, all fictional test records.
-- PSE&G serves New Jersey, so this adds one New Jersey property (Newark Corporate Plaza, PROP-NWK-001)
-- that PSE&G bills for electricity and natural gas, with water from a Newark utility.
-- Additive and repeatable: only rows that are not there yet get inserted. Nothing is updated or deleted.
-- Covers: dim_vendor, dim_property, dim_rate_class, bridge_property_commodity_service, dim_utility_account, dim_meter,
--   dim_rate_schedule, fact_rate_component, dim_contract, bridge_property_contract, bridge_meter_contract,
--   fact_property_energy_usage, fact_meter_reading, fact_energy_bill, fact_energy_bill_line, fact_purchase_order,
--   fact_purchase_order_line, fact_vendor_invoice, fact_vendor_invoice_line, fact_vendor_payment,
--   generation, grid reliability, weather, sustainability (monthly, goals, certifications), assets, maintenance,
--   benchmark targets, budgets, savings initiatives, service confirmations, compliance standard/obligations/reports.
-- Months: Jan 2025 to Dec 2026. Run in the Databricks SQL editor.

USE CATALOG energy;
USE SCHEMA energy;

-- ===== 1. Vendors =====
MERGE INTO dim_vendor t
USING (SELECT * FROM VALUES
 ('VEND-PSEG','PSEG','Public Service Electric and Gas Company (PSE&G)','Utility','Net 30','80 Park Plaza','Newark','NJ','07102','https://nj.pseg.com'),
 ('VEND-NWK-WATER','NWK-WATER','Newark Water and Sewer Utility','Utility','Net 30','920 Broad Street','Newark','NJ','07102',NULL)
 AS s(vendor_id,vendor_code,vendor_name,vendor_type,payment_terms,remit_address,remit_city,remit_state,remit_postal_code,website)
) s ON t.vendor_id=s.vendor_id
WHEN NOT MATCHED THEN INSERT (vendor_id,vendor_code,vendor_name,vendor_type,payment_terms,vendor_status,remit_to_name,remit_address,
 remit_city,remit_state,remit_postal_code,remit_country_code,website,created_at,updated_at)
VALUES (s.vendor_id,s.vendor_code,s.vendor_name,s.vendor_type,s.payment_terms,'Active',s.vendor_name,s.remit_address,
 s.remit_city,s.remit_state,s.remit_postal_code,'US',s.website,current_timestamp(),current_timestamp());

-- ===== 2. Property =====
MERGE INTO dim_property t
USING (SELECT * FROM VALUES
 ('PROP-NWK-001','NWK-001','Newark Corporate Plaza','Office','Owned','80 Park Place','Newark','Essex','NJ','New Jersey','07102','America/New_York',40.7357,-74.1724,168000)
 AS s(property_id,property_code,property_name,property_type,ownership_type,address_line_1,city,county,state_code,state_name,
 postal_code,timezone,latitude,longitude,gross_area_sqft)
) s ON t.property_id=s.property_id
WHEN NOT MATCHED THEN INSERT (property_id,property_code,property_name,property_type,ownership_type,address_line_1,city,county,
 state_code,state_name,postal_code,country_code,country_name,timezone,latitude,longitude,gross_area_sqft,
 rentable_area_sqft,operating_status,created_at,updated_at)
VALUES (s.property_id,s.property_code,s.property_name,s.property_type,s.ownership_type,s.address_line_1,s.city,s.county,
 s.state_code,s.state_name,s.postal_code,'US','United States',s.timezone,s.latitude,s.longitude,s.gross_area_sqft,
 s.gross_area_sqft*0.90,'Active',current_timestamp(),current_timestamp());

-- ===== 3. Rate classes, services, accounts, meters =====
MERGE INTO dim_rate_class t
USING (SELECT * FROM VALUES
 ('RC-PSEG-ELEC','LPL-S','Large Power and Light - Secondary','VEND-PSEG','COM-ELEC','Commercial','Secondary',500.0),
 ('RC-PSEG-GAS','GSG','General Service Gas','VEND-PSEG','COM-GAS','Commercial','N/A',NULL),
 ('RC-NWK-WATER','NWK-COMM-WATER','Commercial Water Service','VEND-NWK-WATER','COM-WATER','Commercial','N/A',NULL)
 AS s(rate_class_id,rate_class_code,rate_class_name,utility_vendor_id,commodity_id,customer_segment,voltage_level,demand_threshold_kw)
) s ON t.rate_class_id=s.rate_class_id
WHEN NOT MATCHED THEN INSERT (rate_class_id,rate_class_code,rate_class_name,utility_vendor_id,commodity_id,customer_segment,
 voltage_level,demand_threshold_kw,description,effective_start_date,effective_end_date,is_active,created_at)
VALUES (s.rate_class_id,s.rate_class_code,s.rate_class_name,s.utility_vendor_id,s.commodity_id,s.customer_segment,
 s.voltage_level,s.demand_threshold_kw,'Synthetic New Jersey commercial tariff class',DATE'2025-01-01',DATE'2027-12-31',TRUE,current_timestamp());

MERGE INTO bridge_property_commodity_service t
USING (SELECT * FROM VALUES
 ('PS-PROP-NWK-001-COM-ELEC','COM-ELEC','VEND-PSEG'),
 ('PS-PROP-NWK-001-COM-GAS','COM-GAS','VEND-PSEG'),
 ('PS-PROP-NWK-001-COM-WATER','COM-WATER','VEND-NWK-WATER')
 AS s(property_service_id,commodity_id,utility_vendor_id)
) s ON t.property_service_id=s.property_service_id
WHEN NOT MATCHED THEN INSERT (property_service_id,property_id,commodity_id,service_location_code,service_address,
 utility_vendor_id,service_start_date,service_status,is_common_area,created_at)
VALUES (s.property_service_id,'PROP-NWK-001',s.commodity_id,'MAIN','80 Park Place',
 s.utility_vendor_id,DATE'2025-01-01','Active',TRUE,current_timestamp());

MERGE INTO dim_utility_account t
USING (SELECT * FROM VALUES
 ('UA-PROP-NWK-001-ELEC','PSEG-NWK-001-ELEC','Newark Corporate Plaza Electricity account','COM-ELEC','VEND-PSEG','RC-PSEG-ELEC','610100'),
 ('UA-PROP-NWK-001-GAS','PSEG-NWK-001-GAS','Newark Corporate Plaza Natural Gas account','COM-GAS','VEND-PSEG','RC-PSEG-GAS','610200'),
 ('UA-PROP-NWK-001-WATER','NWK-WTR-001','Newark Corporate Plaza Water account','COM-WATER','VEND-NWK-WATER','RC-NWK-WATER','610300')
 AS s(utility_account_id,account_number,account_name,commodity_id,utility_vendor_id,rate_class_id,general_ledger_account)
) s ON t.utility_account_id=s.utility_account_id
WHEN NOT MATCHED THEN INSERT (utility_account_id,account_number,account_name,property_id,property_service_id,commodity_id,
 utility_vendor_id,billing_address,billing_city,billing_state,billing_postal_code,billing_country_code,rate_class_id,
 payment_method,payment_terms,account_open_date,account_status,cost_center,general_ledger_account,currency_code,created_at,updated_at)
VALUES (s.utility_account_id,s.account_number,s.account_name,'PROP-NWK-001',concat('PS-PROP-NWK-001-',s.commodity_id),s.commodity_id,
 s.utility_vendor_id,'80 Park Place','Newark','NJ','07102','US',s.rate_class_id,'ACH','Net 30',
 DATE'2025-01-01','Active','CC-NWK-001',s.general_ledger_account,'USD',current_timestamp(),current_timestamp());

MERGE INTO dim_meter t
USING (SELECT * FROM VALUES
 ('MTR-NWK-001-ELEC-MAIN','US-NWK-001-ELEC-MAIN','Newark Corporate Plaza Electric Main Meter','UA-PROP-NWK-001-ELEC','COM-ELEC','Interval','Revenue','kWh',60,'House'),
 ('MTR-NWK-001-ELEC-HVAC','US-NWK-001-ELEC-HVAC','Newark Corporate Plaza HVAC Electricity Meter','UA-PROP-NWK-001-ELEC','COM-ELEC','Submeter','Tenant Allocation','kWh',60,'HVAC'),
 ('MTR-NWK-001-GAS-MAIN','US-NWK-001-GAS-MAIN','Newark Corporate Plaza Gas Main Meter','UA-PROP-NWK-001-GAS','COM-GAS','Interval','Revenue','therm',1440,'House'),
 ('MTR-NWK-001-WATER-MAIN','US-NWK-001-WATER-MAIN','Newark Corporate Plaza Water Main Meter','UA-PROP-NWK-001-WATER','COM-WATER','Interval','Revenue','CCF',1440,'House')
 AS s(meter_id,meter_number,meter_name,utility_account_id,commodity_id,meter_type,meter_role,unit_of_measure,interval_minutes,tenant_space)
) s ON t.meter_id=s.meter_id
WHEN NOT MATCHED THEN INSERT (meter_id,meter_number,meter_name,property_id,property_service_id,utility_account_id,
 commodity_id,meter_type,meter_role,unit_of_measure,multiplier,meter_manufacturer,meter_model,meter_serial_number,
 installation_date,interval_minutes,is_smart_meter,meter_status,tenant_space,created_at,updated_at)
VALUES (s.meter_id,s.meter_number,s.meter_name,'PROP-NWK-001',concat('PS-PROP-NWK-001-',s.commodity_id),s.utility_account_id,
 s.commodity_id,s.meter_type,s.meter_role,s.unit_of_measure,1.0,'Synthetic Meter Co.','SM-100',
 concat('SN-',s.meter_id),DATE'2025-01-01',s.interval_minutes,TRUE,'Active',s.tenant_space,current_timestamp(),current_timestamp());

-- ===== 4. Rate schedules, rate components, contracts =====
MERGE INTO dim_rate_schedule t
USING (SELECT * FROM VALUES
 ('RS-PSEG-ELEC-2026','LPL-S-2026','PSE&G Large Power and Light Secondary 2026','RC-PSEG-ELEC','VEND-PSEG','COM-ELEC','Time of Use'),
 ('RS-PSEG-GAS-2026','GSG-2026','PSE&G General Service Gas 2026','RC-PSEG-GAS','VEND-PSEG','COM-GAS','Fixed'),
 ('RS-NWK-WATER-2026','NWK-WATER-2026','Newark Commercial Water 2026','RC-NWK-WATER','VEND-NWK-WATER','COM-WATER','Fixed')
 AS s(rate_schedule_id,rate_code,rate_name,rate_class_id,utility_vendor_id,commodity_id,rate_basis)
) s ON t.rate_schedule_id=s.rate_schedule_id
WHEN NOT MATCHED THEN INSERT (rate_schedule_id,rate_code,rate_name,rate_class_id,utility_vendor_id,commodity_id,
 rate_basis,currency_code,effective_start_date,effective_end_date,billing_cycle,demand_charge_applicable,tax_applicable,rate_status,created_at)
VALUES (s.rate_schedule_id,s.rate_code,s.rate_name,s.rate_class_id,s.utility_vendor_id,s.commodity_id,
 s.rate_basis,'USD',DATE'2025-01-01',DATE'2027-12-31','Monthly',s.commodity_id='COM-ELEC',TRUE,'Active',current_timestamp());

MERGE INTO fact_rate_component t
USING (SELECT * FROM VALUES
 ('RC-PSEG-ELEC-SUPPLY','RS-PSEG-ELEC-2026','SUPPLY','Basic Generation Service','Supply','Per kWh',0.092,'kWh'),
 ('RC-PSEG-ELEC-DELIVERY','RS-PSEG-ELEC-2026','DELIVERY','Distribution Delivery','Delivery','Per kWh',0.050,'kWh'),
 ('RC-PSEG-ELEC-DEMAND','RS-PSEG-ELEC-2026','DEMAND','Monthly Demand','Demand','Per kW',11.80,'kW'),
 ('RC-PSEG-GAS-SUPPLY','RS-PSEG-GAS-2026','GAS-SUPPLY','Natural Gas Supply','Supply','Per therm',0.68,'therm'),
 ('RC-PSEG-GAS-DELIVERY','RS-PSEG-GAS-2026','GAS-DELIVERY','Natural Gas Delivery','Delivery','Per therm',0.34,'therm'),
 ('RC-NWK-WATER-USAGE','RS-NWK-WATER-2026','WATER-USAGE','Water Usage','Usage','Per CCF',4.25,'CCF'),
 ('RC-NWK-WATER-SEWER','RS-NWK-WATER-2026','SEWER','Sewer Service','Delivery','Per CCF',3.10,'CCF')
 AS s(rate_component_id,rate_schedule_id,component_code,component_name,charge_type,calculation_basis,unit_rate,unit_of_measure)
) s ON t.rate_component_id=s.rate_component_id
WHEN NOT MATCHED THEN INSERT (rate_component_id,rate_schedule_id,component_code,component_name,charge_type,
 calculation_basis,unit_rate,unit_of_measure,currency_code,effective_start_date,effective_end_date,created_at)
VALUES (s.rate_component_id,s.rate_schedule_id,s.component_code,s.component_name,s.charge_type,s.calculation_basis,
 s.unit_rate,s.unit_of_measure,'USD',DATE'2025-01-01',DATE'2027-12-31',current_timestamp());

MERGE INTO dim_contract t
USING (SELECT * FROM VALUES
 ('CON-PSEG-ELEC-2026','CTR-PSEG-ELEC-2026','PSE&G Electricity Service Agreement - Test','VEND-PSEG','Utility Supply','COM-ELEC','RC-PSEG-ELEC','RS-PSEG-ELEC-2026',1450000.00),
 ('CON-PSEG-GAS-2026','CTR-PSEG-GAS-2026','PSE&G Natural Gas Service Agreement - Test','VEND-PSEG','Utility Supply','COM-GAS','RC-PSEG-GAS','RS-PSEG-GAS-2026',310000.00),
 ('CON-NWK-WATER-2026','CTR-NWK-WATER-2026','Newark Water Service Agreement - Test','VEND-NWK-WATER','Utility Service','COM-WATER','RC-NWK-WATER','RS-NWK-WATER-2026',48000.00)
 AS s(contract_id,contract_number,contract_name,supplier_vendor_id,contract_type,commodity_id,rate_class_id,rate_schedule_id,estimated_annual_value)
) s ON t.contract_id=s.contract_id
WHEN NOT MATCHED THEN INSERT (contract_id,contract_number,contract_name,supplier_vendor_id,broker_vendor_id,contract_type,
 commodity_id,rate_class_id,rate_schedule_id,contract_start_date,contract_end_date,auto_renewal_flag,renewal_notice_days,
 termination_notice_days,pricing_type,currency_code,estimated_annual_value,payment_terms,contract_status,signed_date,notes,created_at,updated_at)
VALUES (s.contract_id,s.contract_number,s.contract_name,s.supplier_vendor_id,NULL,s.contract_type,
 s.commodity_id,s.rate_class_id,s.rate_schedule_id,DATE'2025-01-01',DATE'2027-12-31',TRUE,90,30,'Fixed','USD',
 s.estimated_annual_value,'Net 30','Active',DATE'2024-12-10','Fictional test contract only.',current_timestamp(),current_timestamp());

UPDATE dim_rate_schedule
SET contract_id = CASE rate_schedule_id
  WHEN 'RS-PSEG-ELEC-2026' THEN 'CON-PSEG-ELEC-2026'
  WHEN 'RS-PSEG-GAS-2026' THEN 'CON-PSEG-GAS-2026'
  WHEN 'RS-NWK-WATER-2026' THEN 'CON-NWK-WATER-2026' END
WHERE rate_schedule_id IN ('RS-PSEG-ELEC-2026','RS-PSEG-GAS-2026','RS-NWK-WATER-2026') AND contract_id IS NULL;

MERGE INTO bridge_property_contract t
USING (SELECT concat('PC-PROP-NWK-001-',contract_id) property_contract_id, contract_id
       FROM dim_contract WHERE contract_id IN ('CON-PSEG-ELEC-2026','CON-PSEG-GAS-2026','CON-NWK-WATER-2026')) s
ON t.property_contract_id=s.property_contract_id
WHEN NOT MATCHED THEN INSERT (property_contract_id,property_id,contract_id,allocation_pct,effective_start_date,effective_end_date,created_at)
VALUES (s.property_contract_id,'PROP-NWK-001',s.contract_id,100.0000,DATE'2025-01-01',DATE'2027-12-31',current_timestamp());

MERGE INTO bridge_meter_contract t
USING (SELECT * FROM VALUES
 ('MC-NWK-ELEC-MAIN','MTR-NWK-001-ELEC-MAIN','CON-PSEG-ELEC-2026'),
 ('MC-NWK-ELEC-HVAC','MTR-NWK-001-ELEC-HVAC','CON-PSEG-ELEC-2026'),
 ('MC-NWK-GAS-MAIN','MTR-NWK-001-GAS-MAIN','CON-PSEG-GAS-2026'),
 ('MC-NWK-WATER-MAIN','MTR-NWK-001-WATER-MAIN','CON-NWK-WATER-2026')
 AS s(meter_contract_id,meter_id,contract_id)
) s ON t.meter_contract_id=s.meter_contract_id
WHEN NOT MATCHED THEN INSERT (meter_contract_id,property_id,meter_id,contract_id,effective_start_date,effective_end_date,allocation_pct,created_at)
VALUES (s.meter_contract_id,'PROP-NWK-001',s.meter_id,s.contract_id,DATE'2025-01-01',DATE'2027-12-31',100.0000,current_timestamp());

-- ===== 5. Usage (Jan 2025 - Dec 2026), with summer electric and winter gas peaks =====
MERGE INTO fact_property_energy_usage t
USING (
 WITH months AS (SELECT explode(sequence(DATE'2025-01-01',DATE'2026-12-01',INTERVAL 1 MONTH)) month_start),
 meter_base AS (
   SELECT m.meter_id,m.property_id,m.utility_account_id,m.commodity_id,a.utility_vendor_id vendor_id,
          CASE m.commodity_id WHEN 'COM-ELEC' THEN 'CON-PSEG-ELEC-2026' WHEN 'COM-GAS' THEN 'CON-PSEG-GAS-2026' ELSE 'CON-NWK-WATER-2026' END contract_id,
          CASE m.commodity_id WHEN 'COM-ELEC' THEN 'RS-PSEG-ELEC-2026' WHEN 'COM-GAS' THEN 'RS-PSEG-GAS-2026' ELSE 'RS-NWK-WATER-2026' END rate_schedule_id,
          m.unit_of_measure
   FROM dim_meter m JOIN dim_utility_account a ON m.utility_account_id=a.utility_account_id
   WHERE m.meter_status='Active' AND m.property_id='PROP-NWK-001'
 ),
 generated AS (
   SELECT b.*,mo.month_start,
     CASE
       WHEN b.commodity_id='COM-ELEC' THEN
         (CASE WHEN b.meter_id LIKE '%HVAC' THEN 17000 ELSE 48000 END + pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),12000))
         * CASE WHEN month(mo.month_start) IN (6,7,8) THEN 1.25 WHEN month(mo.month_start) IN (12,1,2) THEN 1.08
                WHEN month(mo.month_start) IN (5,9) THEN 1.05 ELSE 0.95 END
       WHEN b.commodity_id='COM-GAS' THEN
         (1000 + pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),800))
         * CASE WHEN month(mo.month_start) IN (12,1,2) THEN 1.8 WHEN month(mo.month_start) IN (3,11) THEN 1.3
                WHEN month(mo.month_start) IN (4,10) THEN 0.9 ELSE 0.45 END
       ELSE 150 + pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),120)
     END usage_raw
   FROM meter_base b CROSS JOIN months mo
 ),
 sized AS (SELECT *,CAST(round(usage_raw,0) AS DECIMAL(20,6)) usage_quantity FROM generated)
 SELECT concat('USAGE-',meter_id,'-',date_format(month_start,'yyyyMM')) property_energy_usage_id,
        property_id,meter_id,utility_account_id,commodity_id,vendor_id,contract_id,rate_schedule_id,
        month_start period_start_date,last_day(month_start) period_end_date,usage_quantity,unit_of_measure usage_unit,
        CASE WHEN commodity_id='COM-ELEC' THEN usage_quantity/720.0 WHEN commodity_id='COM-GAS' THEN usage_quantity/30.0 END peak_demand_quantity,
        CASE WHEN commodity_id='COM-ELEC' THEN 'kW' WHEN commodity_id='COM-GAS' THEN 'therm/day' END peak_demand_unit,
        CAST(NULL AS DECIMAL(9,6)) power_factor,
        CAST(CASE WHEN commodity_id='COM-ELEC' THEN 68.0 END AS DECIMAL(9,4)) load_factor_pct,
        CAST(CASE commodity_id WHEN 'COM-ELEC' THEN usage_quantity*0.142 WHEN 'COM-GAS' THEN usage_quantity*1.02 ELSE usage_quantity*7.35 END AS DECIMAL(20,2)) cost_amount,
        'USD' currency_code,
        CAST(CASE commodity_id WHEN 'COM-ELEC' THEN usage_quantity*0.386 WHEN 'COM-GAS' THEN usage_quantity*5.30 ELSE 0 END AS DECIMAL(20,6)) emissions_kg_co2e,
        FALSE is_estimated,'SYNTHETIC_PSEG' source_system,
        concat('PSEG-',meter_id,'-',date_format(month_start,'yyyyMM')) source_record_id,current_timestamp() created_at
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
   FROM fact_property_energy_usage u WHERE u.source_system='SYNTHETIC_PSEG'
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

-- ===== 7. Energy bills (PSE&G electric and gas, Newark water) =====
MERGE INTO fact_energy_bill t
USING (
 SELECT concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')) energy_bill_id,
        concat(CASE WHEN vendor_id='VEND-PSEG' THEN 'PSEG-' ELSE 'NWKWTR-' END,date_format(period_start_date,'yyyyMM'),'-',substr(commodity_id,5)) bill_number,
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
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_PSEG'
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
 SELECT concat('BL-PSEG-',l.code,'-',u.meter_id,'-',date_format(u.period_start_date,'yyyyMM')) energy_bill_line_id,
        concat('BILL-',u.utility_account_id,'-',date_format(u.period_start_date,'yyyyMM')) energy_bill_id,
        u.property_id,u.meter_id,u.commodity_id,u.rate_schedule_id,l.rate_component_id,l.charge_code,l.charge_description,l.charge_type,
        u.usage_quantity quantity,u.usage_unit unit_of_measure,l.unit_rate,
        CAST(u.usage_quantity*l.unit_rate AS DECIMAL(20,2)) line_amount,'USD' currency_code,current_timestamp() created_at
 FROM fact_property_energy_usage u
 JOIN (SELECT * FROM VALUES
   ('COM-ELEC','ES','RC-PSEG-ELEC-SUPPLY','ELEC-SUPPLY','Basic Generation Service','Supply',0.092),
   ('COM-ELEC','ED','RC-PSEG-ELEC-DELIVERY','ELEC-DELIVERY','Distribution Delivery','Delivery',0.050),
   ('COM-GAS','GS','RC-PSEG-GAS-SUPPLY','GAS-SUPPLY','Natural Gas Supply','Supply',0.68),
   ('COM-GAS','GD','RC-PSEG-GAS-DELIVERY','GAS-DELIVERY','Natural Gas Delivery','Delivery',0.34),
   ('COM-WATER','WU','RC-NWK-WATER-USAGE','WATER-USAGE','Water usage','Usage',4.25),
   ('COM-WATER','WS','RC-NWK-WATER-SEWER','WATER-SEWER','Sewer service','Delivery',3.10)
   AS l(commodity_id,code,rate_component_id,charge_code,charge_description,charge_type,unit_rate)) l
   ON l.commodity_id=u.commodity_id
 WHERE u.source_system='SYNTHETIC_PSEG'
) s ON t.energy_bill_line_id=s.energy_bill_line_id
WHEN NOT MATCHED THEN INSERT (energy_bill_line_id,energy_bill_id,property_id,meter_id,commodity_id,rate_schedule_id,
 rate_component_id,charge_code,charge_description,charge_type,quantity,unit_of_measure,unit_rate,line_amount,currency_code,created_at)
VALUES (s.energy_bill_line_id,s.energy_bill_id,s.property_id,s.meter_id,s.commodity_id,s.rate_schedule_id,
 s.rate_component_id,s.charge_code,s.charge_description,s.charge_type,s.quantity,s.unit_of_measure,s.unit_rate,
 s.line_amount,s.currency_code,s.created_at);

-- ===== 8. PSE&G purchase orders, vendor invoices, invoice lines, payments (one per PSE&G bill) =====
CREATE OR REPLACE TEMP VIEW pseg_bills AS
SELECT b.*, replace(b.energy_bill_id,'BILL-','') AS key_id,
       (SELECT min(meter_id) FROM dim_meter m WHERE m.utility_account_id=b.utility_account_id) AS meter_id
FROM fact_energy_bill b WHERE b.vendor_id='VEND-PSEG' AND b.property_id='PROP-NWK-001';

MERGE INTO fact_purchase_order t
USING (SELECT * FROM pseg_bills) s ON t.purchase_order_id=concat('PO-',s.key_id)
WHEN NOT MATCHED THEN INSERT (purchase_order_id,purchase_order_number,property_id,vendor_id,contract_id,order_date,
 requested_delivery_date,approved_date,currency_code,subtotal_amount,tax_amount,total_amount,buyer_name,department,
 cost_center,approval_status,purchase_order_status,description,created_at)
VALUES (concat('PO-',s.key_id),concat('PO-',s.bill_number),s.property_id,s.vendor_id,s.contract_id,s.bill_period_start,
 s.bill_period_end,s.bill_period_start,'USD',s.subtotal_amount,s.tax_amount,s.total_amount,
 'Energy Procurement Team','Facilities','CC-NWK-001','Approved',
 CASE WHEN s.payment_status='Paid' THEN 'Closed' ELSE 'Open' END,
 concat('PSE&G service for ',date_format(s.bill_period_start,'MMM yyyy')),current_timestamp());

MERGE INTO fact_purchase_order_line t
USING (SELECT * FROM pseg_bills) s ON t.purchase_order_line_id=concat('POL-',s.key_id)
WHEN NOT MATCHED THEN INSERT (purchase_order_line_id,purchase_order_id,property_id,commodity_id,meter_id,item_description,
 procurement_category,quantity,unit_of_measure,unit_price,line_amount,currency_code,requested_start_date,requested_end_date,created_at)
VALUES (concat('POL-',s.key_id),concat('PO-',s.key_id),s.property_id,
 CASE WHEN s.utility_account_id LIKE '%ELEC' THEN 'COM-ELEC' ELSE 'COM-GAS' END,s.meter_id,
 concat(CASE WHEN s.utility_account_id LIKE '%ELEC' THEN 'Electric' ELSE 'Natural gas' END,' service'),
 CASE WHEN s.utility_account_id LIKE '%ELEC' THEN 'Electricity Supply' ELSE 'Gas Supply' END,
 1,'Each',s.total_amount,s.total_amount,'USD',s.bill_period_start,s.bill_period_end,current_timestamp());

MERGE INTO fact_vendor_invoice t
USING (SELECT * FROM pseg_bills) s ON t.vendor_invoice_id=concat('VINV-',s.key_id)
WHEN NOT MATCHED THEN INSERT (vendor_invoice_id,vendor_invoice_number,vendor_id,property_id,contract_id,purchase_order_id,
 invoice_date,due_date,subtotal_amount,tax_amount,total_amount,currency_code,invoice_status,approval_status,created_at)
VALUES (concat('VINV-',s.key_id),s.bill_number,s.vendor_id,s.property_id,s.contract_id,concat('PO-',s.key_id),
 s.invoice_date,s.due_date,s.subtotal_amount,s.tax_amount,s.total_amount,'USD',
 CASE WHEN s.payment_status='Paid' THEN 'Paid' ELSE 'Approved' END,'Approved',current_timestamp());

MERGE INTO fact_vendor_invoice_line t
USING (SELECT * FROM pseg_bills) s ON t.vendor_invoice_line_id=concat('VIL-',s.key_id)
WHEN NOT MATCHED THEN INSERT (vendor_invoice_line_id,vendor_invoice_id,purchase_order_line_id,property_id,commodity_id,description,
 quantity,unit_of_measure,unit_price,line_amount,currency_code,created_at)
VALUES (concat('VIL-',s.key_id),concat('VINV-',s.key_id),concat('POL-',s.key_id),s.property_id,
 CASE WHEN s.utility_account_id LIKE '%ELEC' THEN 'COM-ELEC' ELSE 'COM-GAS' END,
 concat('PSE&G ',CASE WHEN s.utility_account_id LIKE '%ELEC' THEN 'electric' ELSE 'gas' END,' charges'),
 1,'Each',s.total_amount,s.total_amount,'USD',current_timestamp());

MERGE INTO fact_vendor_payment t
USING (SELECT * FROM pseg_bills WHERE payment_status='Paid') s ON t.vendor_payment_id=concat('PAY-VINV-',s.key_id)
WHEN NOT MATCHED THEN INSERT (vendor_payment_id,vendor_invoice_id,vendor_id,property_id,payment_date,payment_reference,
 payment_method,payment_amount,currency_code,payment_status,created_at)
VALUES (concat('PAY-VINV-',s.key_id),concat('VINV-',s.key_id),s.vendor_id,s.property_id,date_add(s.invoice_date,25),
 concat('ACH-PSEG-',date_format(s.bill_period_start,'yyyyMM'),'-',substr(s.utility_account_id,-4)),'ACH',s.total_amount,'USD','Paid',current_timestamp());

-- ===== 9. Other pages: copy the New York rows (same climate and building type) for Newark =====
INSERT INTO fact_property_generation
SELECT replace(generation_id,'NYC','NWK'),'PROP-NWK-001',month_start_date,energy_source,installed_capacity_kw,
       round(generation_kwh*0.97),capacity_factor_pct,round(self_consumed_kwh*0.97),round(exported_kwh*0.97),
       emissions_avoided_tco2e,availability_pct,'Sample data extended'
FROM fact_property_generation s WHERE property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_generation x WHERE x.generation_id=replace(s.generation_id,'NYC','NWK'));

INSERT INTO fact_property_grid_reliability
SELECT replace(grid_record_id,'NYC','NWK'),'PROP-NWK-001',month_start_date,grid_availability_pct,outage_count,outage_duration_minutes,
       voltage_sag_events,power_factor,distribution_loss_pct,peak_demand_kw,avg_demand_kw,load_factor_pct,'Sample data extended'
FROM fact_property_grid_reliability s WHERE property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_grid_reliability x WHERE x.grid_record_id=replace(s.grid_record_id,'NYC','NWK'));

INSERT INTO fact_property_weather_monthly
SELECT replace(weather_id,'NYC','NWK'),'PROP-NWK-001',month_start_date,avg_temp_f,hdd,cdd,base_temp_f,'Sample data extended'
FROM fact_property_weather_monthly s WHERE property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_weather_monthly x WHERE x.weather_id=replace(s.weather_id,'NYC','NWK'));

INSERT INTO fact_property_sustainability_monthly
SELECT replace(record_id,'NYC','NWK'),'PROP-NWK-001',month_start_date,renewable_electricity_pct,waste_generated_kg,waste_diverted_kg,'Sample data extended'
FROM fact_property_sustainability_monthly s WHERE property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_sustainability_monthly x WHERE x.record_id=replace(s.record_id,'NYC','NWK'));

INSERT INTO fact_property_sustainability_goal
SELECT replace(goal_id,'NYC','NWK'),'PROP-NWK-001',goal_name,metric,baseline_year,target_year,target_value,unit,'Sample data extended'
FROM fact_property_sustainability_goal s WHERE property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_property_sustainability_goal x WHERE x.goal_id=replace(s.goal_id,'NYC','NWK'));

-- Certifications: Newark gets its own two (different from New York).
MERGE INTO fact_property_certification t
USING (SELECT * FROM VALUES
 ('CERT-NWK-01','LEED','Gold',CAST(NULL AS DOUBLE),DATE'2024-03-15',DATE'2029-03-14','Active'),
 ('CERT-NWK-02','ENERGY STAR','Score 82',82.0,DATE'2026-02-10',DATE'2027-02-09','Active')
 AS s(certification_id,certification,level_or_score,score_value,awarded_date,expiry_date,cert_status)
) s ON t.certification_id=s.certification_id
WHEN NOT MATCHED THEN INSERT (certification_id,property_id,certification,level_or_score,score_value,awarded_date,expiry_date,cert_status,data_source)
VALUES (s.certification_id,'PROP-NWK-001',s.certification,s.level_or_score,s.score_value,s.awarded_date,s.expiry_date,s.cert_status,'Sample data extended');

INSERT INTO dim_property_asset
SELECT replace(asset_id,'NYC','NWK'),'PROP-NWK-001',replace(asset_name,'NYC','Newark'),asset_type,asset_category,manufacturer,install_date,
       expected_life_years,condition_score,asset_status,criticality,location_in_building,replacement_cost,'Sample data extended'
FROM dim_property_asset s WHERE property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM dim_property_asset x WHERE x.asset_id=replace(s.asset_id,'NYC','NWK'));

INSERT INTO fact_asset_maintenance
SELECT concat('WO-NWK-',substr(work_order_id,4)),replace(asset_id,'NYC','NWK'),'PROP-NWK-001',work_type,scheduled_date,completed_date,
       work_status,cost_amount,downtime_hours,replace(vendor_name,'Lone Star','Garden State'),notes,'Sample data extended'
FROM fact_asset_maintenance s WHERE property_id='PROP-NYC-001'
  AND NOT EXISTS (SELECT 1 FROM fact_asset_maintenance x WHERE x.work_order_id=concat('WO-NWK-',substr(s.work_order_id,4)));

MERGE INTO fact_property_benchmark_target t
USING (SELECT * FROM VALUES
 ('BMT-NWK-COST','Cost per sq ft',2.80,'USD per sq ft'),
 ('BMT-NWK-USAGE','Usage per sq ft',58.0,'kBtu per sq ft'),
 ('BMT-NWK-EMIS','Emissions per sq ft',8.8,'kg CO2e per sq ft')
 AS s(target_id,metric,target_value,unit)
) s ON t.target_id=s.target_id
WHEN NOT MATCHED THEN INSERT (target_id,property_id,metric,target_value,unit,target_year,notes,created_at,updated_at)
VALUES (s.target_id,'PROP-NWK-001',s.metric,s.target_value,s.unit,2027,'Sample data extended',current_timestamp(),current_timestamp());

MERGE INTO fact_property_energy_budget t
USING (SELECT * FROM VALUES
 ('BUD-NWK-2026','2026 Energy Budget - Newark Corporate Plaza',2026,DATE'2026-01-01',DATE'2026-12-31',470000.00),
 ('BUD-NWK-2027','2027 Energy Budget - Newark Corporate Plaza',2027,DATE'2027-01-01',DATE'2027-12-31',495000.00)
 AS s(budget_id,budget_name,fiscal_year,period_start_date,period_end_date,budget_amount)
) s ON t.budget_id=s.budget_id
WHEN NOT MATCHED THEN INSERT (budget_id,property_id,budget_name,fiscal_year,commodity_id,period_start_date,period_end_date,budget_amount,currency_code,approval_status,notes,created_at,updated_at)
VALUES (s.budget_id,'PROP-NWK-001',s.budget_name,s.fiscal_year,NULL,s.period_start_date,s.period_end_date,s.budget_amount,'USD',
 CASE WHEN s.fiscal_year=2026 THEN 'Approved' ELSE 'Draft' END,'Synthetic demonstration budget; not a real finance approval.',current_timestamp(),current_timestamp());

MERGE INTO fact_property_savings_initiative t
USING (SELECT * FROM VALUES
 ('SAV-NWK-LIGHT','Lobby and Garage LED Upgrade','Lighting',13000.00,4100.00,'In Progress','2026-02-01',DATE'2026-12-31'),
 ('SAV-NWK-HVAC','Rooftop Unit Controls Tuning','HVAC',21000.00,6200.00,'In Progress','2026-03-01',DATE'2027-02-28')
 AS s(initiative_id,initiative_name,initiative_category,target_savings_amount,realized_savings_amount,initiative_status,start_date,target_completion_date)
) s ON t.initiative_id=s.initiative_id
WHEN NOT MATCHED THEN INSERT (initiative_id,property_id,initiative_name,initiative_category,target_savings_amount,realized_savings_amount,currency_code,initiative_status,start_date,target_completion_date,notes,created_at,updated_at)
VALUES (s.initiative_id,'PROP-NWK-001',s.initiative_name,s.initiative_category,s.target_savings_amount,s.realized_savings_amount,'USD',s.initiative_status,s.start_date,s.target_completion_date,
 'Synthetic demonstration initiative; replace estimates with measured and verified results.',current_timestamp(),current_timestamp());

MERGE INTO fact_property_service_confirmation t
USING (SELECT * FROM VALUES
 ('SVC-SAMPLE-NWK-01','Energy Management','Active',DATE'2025-12-05',DATE'2026-01-01'),
 ('SVC-SAMPLE-NWK-02','Bill Audit & Payment','Confirmed',DATE'2026-11-20',DATE'2027-01-01')
 AS s(confirmation_id,service_name,confirmation_status,confirmed_date,service_start_date)
) s ON t.confirmation_id=s.confirmation_id
WHEN NOT MATCHED THEN INSERT (confirmation_id,property_id,service_name,confirmation_status,confirmed_date,service_start_date,contact_name,contact_email,notes,created_at,updated_at)
VALUES (s.confirmation_id,'PROP-NWK-001',s.service_name,s.confirmation_status,s.confirmed_date,s.service_start_date,'Jordan Ellis','jordan.ellis@example.com','Sample data',current_timestamp(),current_timestamp());

-- ===== 10. Compliance: a New Jersey standard plus the corporate ones =====
MERGE INTO dim_compliance_standard t USING (SELECT * FROM VALUES
('STD-NJ-001','NJ-BENCH','New Jersey Commercial Building Energy Benchmarking','State','New Jersey','Benchmarking','Site EUI','kBtu/sq ft/year','DISCLOSE',CAST(NULL AS DOUBLE),DATE'2025-01-01',CAST(NULL AS DATE),'Annual','New Jersey state energy program (sample entry, confirm requirements with the authority)',CAST(NULL AS STRING),TRUE)
 AS v(standard_id,standard_code,standard_name,jurisdiction_level,jurisdiction_name,program_type,metric_name,metric_unit,threshold_operator,threshold_value,effective_start_date,effective_end_date,reporting_frequency,source_authority,source_url,is_active)
) s ON t.standard_id=s.standard_id
WHEN NOT MATCHED THEN INSERT (standard_id,standard_code,standard_name,jurisdiction_level,jurisdiction_name,program_type,metric_name,metric_unit,threshold_operator,threshold_value,effective_start_date,effective_end_date,reporting_frequency,source_authority,source_url,is_active,created_at,updated_at)
VALUES (s.standard_id,s.standard_code,s.standard_name,s.jurisdiction_level,s.jurisdiction_name,s.program_type,s.metric_name,s.metric_unit,s.threshold_operator,s.threshold_value,s.effective_start_date,s.effective_end_date,s.reporting_frequency,s.source_authority,s.source_url,s.is_active,current_timestamp(),current_timestamp());

MERGE INTO bridge_property_compliance_obligation t USING (SELECT * FROM VALUES
('OBL-S-NWK-001','STD-NJ-001','Compliant'),
('OBL-S-NWK-004','STD-S-004','Non-Compliant'),
('OBL-S-NWK-005','STD-S-005','Compliant'),
('OBL-S-NWK-006','STD-S-006','Compliant')
 AS v(obligation_id,standard_id,compliance_status)
) s ON t.obligation_id=s.obligation_id
WHEN NOT MATCHED THEN INSERT (obligation_id,property_id,standard_id,reporting_frequency,reporting_start_date,reporting_end_date,compliance_status,responsible_owner,next_submission_due_date,created_at,updated_at)
VALUES (s.obligation_id,'PROP-NWK-001',s.standard_id,'Annual',DATE'2025-01-01',DATE'2025-12-31',s.compliance_status,'Sustainability Manager',DATE'2026-05-01',current_timestamp(),current_timestamp());

MERGE INTO fact_property_compliance_report t USING (SELECT * FROM VALUES
('RPT-S-NWK-001','OBL-S-NWK-001'),('RPT-S-NWK-004','OBL-S-NWK-004'),('RPT-S-NWK-005','OBL-S-NWK-005'),('RPT-S-NWK-006','OBL-S-NWK-006')
 AS v(report_id,obligation_id)
) s ON t.report_id=s.report_id
WHEN NOT MATCHED THEN INSERT (report_id,obligation_id,property_id,reporting_period_start,reporting_period_end,energy_use_value,energy_use_unit,water_use_value,water_use_unit,emissions_tco2e,energy_use_intensity,energy_intensity_unit,water_use_intensity,water_intensity_unit,report_status,submission_date,submission_reference,prepared_by,notes,created_at,updated_at)
VALUES (s.report_id,s.obligation_id,'PROP-NWK-001',DATE'2025-01-01',DATE'2025-12-31',14070.0,'MMBtu',4838000.0,'gal',1330,84,'kBtu/sq ft/year',28.8,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-NWK-2025','Sustainability Manager','Sample data',current_timestamp(),current_timestamp());

-- ===== VALIDATION: PSE&G spend by property, and row counts for the new property =====
SELECT v.vendor_name, i.property_id, count(*) AS invoices, round(sum(i.total_amount),2) AS invoiced_usd
FROM fact_vendor_invoice i JOIN dim_vendor v ON v.vendor_id=i.vendor_id
WHERE v.vendor_id='VEND-PSEG' GROUP BY v.vendor_name, i.property_id;

SELECT 'usage' AS tbl, count(*) AS n FROM fact_property_energy_usage WHERE property_id='PROP-NWK-001'
UNION ALL SELECT 'bills', count(*) FROM fact_energy_bill WHERE property_id='PROP-NWK-001'
UNION ALL SELECT 'bill lines', count(*) FROM fact_energy_bill_line WHERE property_id='PROP-NWK-001'
UNION ALL SELECT 'purchase orders', count(*) FROM fact_purchase_order WHERE property_id='PROP-NWK-001'
UNION ALL SELECT 'payments', count(*) FROM fact_vendor_payment WHERE property_id='PROP-NWK-001';
