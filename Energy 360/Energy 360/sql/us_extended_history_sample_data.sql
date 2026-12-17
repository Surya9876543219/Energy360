-- Energy 360: extended US sample history (all fictional test records).
-- Additive and repeatable: only rows that are not there yet get inserted. Nothing is updated or deleted.
-- 1. Usage, meter readings, energy bills and bill lines: Jan 2025 to Dec 2026 for every active meter (was Jan to Nov 2026).
-- 2. December 2026 for generation, grid reliability, weather and sustainability (they stopped at Nov 2026).
-- 3. Benchmark targets for all five properties (cost, usage and emissions per sqft).
-- Run in the Databricks SQL editor. Run us_vendor_spend_sample_data.sql too for the vendor tables.

USE CATALOG energy;
USE SCHEMA energy;

-- ===== 1. Usage, readings, bills, bill lines =====
MERGE INTO fact_property_energy_usage t
USING (
 WITH months AS (SELECT explode(sequence(DATE'2025-01-01',DATE'2026-12-01',INTERVAL 1 MONTH)) month_start),
 meter_base AS (
   SELECT m.meter_id,m.property_id,m.utility_account_id,m.commodity_id,a.utility_vendor_id vendor_id,
          CASE m.commodity_id WHEN 'COM-ELEC' THEN 'CON-ELEC-2026' WHEN 'COM-GAS' THEN 'CON-GAS-2026' ELSE 'CON-WATER-2026' END contract_id,
          CASE m.commodity_id WHEN 'COM-ELEC' THEN 'RS-ELEC-2026' WHEN 'COM-GAS' THEN 'RS-GAS-2026' ELSE 'RS-WATER-2026' END rate_schedule_id,
          m.unit_of_measure
   FROM dim_meter m JOIN dim_utility_account a ON m.utility_account_id=a.utility_account_id
   WHERE m.meter_status='Active' AND m.property_id LIKE 'PROP-%'
 ),
 generated AS (
   SELECT b.*,mo.month_start,
     CASE b.commodity_id
       WHEN 'COM-ELEC' THEN CAST(18000+pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),12000) AS DECIMAL(20,6))
       WHEN 'COM-GAS' THEN CAST(800+pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),900) AS DECIMAL(20,6))
       ELSE CAST(120+pmod(abs(hash(concat(b.meter_id,CAST(mo.month_start AS STRING)))),160) AS DECIMAL(20,6))
     END usage_quantity
   FROM meter_base b CROSS JOIN months mo
 )
 SELECT concat('USAGE-',meter_id,'-',date_format(month_start,'yyyyMM')) property_energy_usage_id,
        property_id,meter_id,utility_account_id,commodity_id,vendor_id,contract_id,rate_schedule_id,
        month_start period_start_date,last_day(month_start) period_end_date,usage_quantity,unit_of_measure usage_unit,
        CASE WHEN commodity_id='COM-ELEC' THEN usage_quantity/720.0 WHEN commodity_id='COM-GAS' THEN usage_quantity/30.0 END peak_demand_quantity,
        CASE WHEN commodity_id='COM-ELEC' THEN 'kW' WHEN commodity_id='COM-GAS' THEN 'therm/day' END peak_demand_unit,
        CAST(NULL AS DECIMAL(9,6)) power_factor,
        CAST(CASE WHEN commodity_id='COM-ELEC' THEN 68.0 END AS DECIMAL(9,4)) load_factor_pct,
        CAST(CASE commodity_id WHEN 'COM-ELEC' THEN usage_quantity*0.13 WHEN 'COM-GAS' THEN usage_quantity*1.03 ELSE usage_quantity*7.35 END AS DECIMAL(20,2)) cost_amount,
        'USD' currency_code,
        CAST(CASE commodity_id WHEN 'COM-ELEC' THEN usage_quantity*0.386 WHEN 'COM-GAS' THEN usage_quantity*5.30 ELSE 0 END AS DECIMAL(20,6)) emissions_kg_co2e,
        FALSE is_estimated,'SYNTHETIC_US_SEED' source_system,
        concat('SYN-',meter_id,'-',date_format(month_start,'yyyyMM')) source_record_id,current_timestamp() created_at
 FROM generated
) s ON t.property_energy_usage_id=s.property_energy_usage_id
WHEN NOT MATCHED THEN INSERT (property_energy_usage_id,property_id,meter_id,utility_account_id,commodity_id,vendor_id,
 contract_id,rate_schedule_id,period_start_date,period_end_date,usage_quantity,usage_unit,peak_demand_quantity,
 peak_demand_unit,power_factor,load_factor_pct,cost_amount,currency_code,emissions_kg_co2e,is_estimated,
 source_system,source_record_id,created_at)
VALUES (s.property_energy_usage_id,s.property_id,s.meter_id,s.utility_account_id,s.commodity_id,s.vendor_id,
 s.contract_id,s.rate_schedule_id,s.period_start_date,s.period_end_date,s.usage_quantity,s.usage_unit,
 s.peak_demand_quantity,s.peak_demand_unit,s.power_factor,s.load_factor_pct,s.cost_amount,s.currency_code,
 s.emissions_kg_co2e,s.is_estimated,s.source_system,s.source_record_id,s.created_at);

-- Monthly cumulative meter register reads corresponding to usage facts.
MERGE INTO fact_meter_reading t
USING (
 WITH cumulative AS (
   SELECT u.*,SUM(u.usage_quantity) OVER (PARTITION BY u.meter_id, year(u.period_start_date) ORDER BY u.period_start_date
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) cumulative_reading
   FROM fact_property_energy_usage u WHERE u.source_system='SYNTHETIC_US_SEED'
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

-- Utility bill headers: one account / billing month.
MERGE INTO fact_energy_bill t
USING (
 SELECT concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')) energy_bill_id,
        concat('INV-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')) bill_number,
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
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_US_SEED'
 GROUP BY utility_account_id,property_id,vendor_id,contract_id,period_start_date,period_end_date,usage_unit
) s ON t.energy_bill_id=s.energy_bill_id
WHEN NOT MATCHED THEN INSERT (energy_bill_id,bill_number,property_id,utility_account_id,vendor_id,contract_id,
 bill_period_start,bill_period_end,invoice_date,due_date,total_usage_quantity,usage_unit,subtotal_amount,tax_amount,
 total_amount,currency_code,amount_paid,balance_amount,payment_status,bill_status,created_at)
VALUES (s.energy_bill_id,s.bill_number,s.property_id,s.utility_account_id,s.vendor_id,s.contract_id,
 s.bill_period_start,s.bill_period_end,s.invoice_date,s.due_date,s.total_usage_quantity,s.usage_unit,s.subtotal_amount,
 s.tax_amount,s.total_amount,s.currency_code,s.amount_paid,s.balance_amount,s.payment_status,s.bill_status,s.created_at);

-- Bill lines split by rate components; blended line totals reconcile to bill usage amounts.
MERGE INTO fact_energy_bill_line t
USING (
 SELECT concat('BL-E-S-',meter_id,'-',date_format(period_start_date,'yyyyMM')) energy_bill_line_id,
        concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')) energy_bill_id,
        property_id,meter_id,commodity_id,rate_schedule_id,'RC-ELEC-SUPPLY' rate_component_id,
        'ELEC-SUPPLY' charge_code,'Electricity supply' charge_description,'Supply' charge_type,
        usage_quantity quantity,usage_unit unit_of_measure,0.085 unit_rate,
        CAST(usage_quantity*0.085 AS DECIMAL(20,2)) line_amount,'USD' currency_code,current_timestamp() created_at
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_US_SEED' AND commodity_id='COM-ELEC'
 UNION ALL
 SELECT concat('BL-E-D-',meter_id,'-',date_format(period_start_date,'yyyyMM')),
        concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')),
        property_id,meter_id,commodity_id,rate_schedule_id,'RC-ELEC-DELIVERY','ELEC-DELIVERY',
        'Electricity delivery','Delivery',usage_quantity,usage_unit,0.045,
        CAST(usage_quantity*0.045 AS DECIMAL(20,2)),'USD',current_timestamp()
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_US_SEED' AND commodity_id='COM-ELEC'
 UNION ALL
 SELECT concat('BL-G-S-',meter_id,'-',date_format(period_start_date,'yyyyMM')),
        concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')),
        property_id,meter_id,commodity_id,rate_schedule_id,'RC-GAS-SUPPLY','GAS-SUPPLY',
        'Natural gas supply','Supply',usage_quantity,usage_unit,0.72,
        CAST(usage_quantity*0.72 AS DECIMAL(20,2)),'USD',current_timestamp()
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_US_SEED' AND commodity_id='COM-GAS'
 UNION ALL
 SELECT concat('BL-G-D-',meter_id,'-',date_format(period_start_date,'yyyyMM')),
        concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')),
        property_id,meter_id,commodity_id,rate_schedule_id,'RC-GAS-DELIVERY','GAS-DELIVERY',
        'Natural gas delivery','Delivery',usage_quantity,usage_unit,0.31,
        CAST(usage_quantity*0.31 AS DECIMAL(20,2)),'USD',current_timestamp()
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_US_SEED' AND commodity_id='COM-GAS'
 UNION ALL
 SELECT concat('BL-W-U-',meter_id,'-',date_format(period_start_date,'yyyyMM')),
        concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')),
        property_id,meter_id,commodity_id,rate_schedule_id,'RC-WATER-USAGE','WATER-USAGE',
        'Water usage','Usage',usage_quantity,usage_unit,4.25,
        CAST(usage_quantity*4.25 AS DECIMAL(20,2)),'USD',current_timestamp()
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_US_SEED' AND commodity_id='COM-WATER'
 UNION ALL
 SELECT concat('BL-W-S-',meter_id,'-',date_format(period_start_date,'yyyyMM')),
        concat('BILL-',utility_account_id,'-',date_format(period_start_date,'yyyyMM')),
        property_id,meter_id,commodity_id,rate_schedule_id,'RC-WATER-SEWER','WATER-SEWER',
        'Sewer service','Delivery',usage_quantity,usage_unit,3.10,
        CAST(usage_quantity*3.10 AS DECIMAL(20,2)),'USD',current_timestamp()
 FROM fact_property_energy_usage WHERE source_system='SYNTHETIC_US_SEED' AND commodity_id='COM-WATER'
) s ON t.energy_bill_line_id=s.energy_bill_line_id
WHEN NOT MATCHED THEN INSERT (energy_bill_line_id,energy_bill_id,property_id,meter_id,commodity_id,rate_schedule_id,
 rate_component_id,charge_code,charge_description,charge_type,quantity,unit_of_measure,unit_rate,line_amount,currency_code,created_at)
VALUES (s.energy_bill_line_id,s.energy_bill_id,s.property_id,s.meter_id,s.commodity_id,s.rate_schedule_id,
 s.rate_component_id,s.charge_code,s.charge_description,s.charge_type,s.quantity,s.unit_of_measure,s.unit_rate,
 s.line_amount,s.currency_code,s.created_at);


-- ===== 2. December 2026: copy December 2025 forward one year (small change in values keeps charts from looking flat) =====
INSERT INTO fact_property_generation
SELECT replace(generation_id,'202512','202612'), property_id, add_months(month_start_date,12), energy_source, installed_capacity_kw,
       round(generation_kwh*1.03), capacity_factor_pct, round(self_consumed_kwh*1.03),
       round(exported_kwh*1.03), emissions_avoided_tco2e, availability_pct, 'Sample data extended'
FROM fact_property_generation s
WHERE month_start_date=DATE'2025-12-01'
  AND NOT EXISTS (SELECT 1 FROM fact_property_generation x WHERE x.generation_id=replace(s.generation_id,'202512','202612'));

INSERT INTO fact_property_grid_reliability
SELECT replace(grid_record_id,'202512','202612'), property_id, add_months(month_start_date,12), grid_availability_pct, outage_count,
       outage_duration_minutes, voltage_sag_events, power_factor, distribution_loss_pct, peak_demand_kw, avg_demand_kw, load_factor_pct,
       'Sample data extended'
FROM fact_property_grid_reliability s
WHERE month_start_date=DATE'2025-12-01'
  AND NOT EXISTS (SELECT 1 FROM fact_property_grid_reliability x WHERE x.grid_record_id=replace(s.grid_record_id,'202512','202612'));

INSERT INTO fact_property_weather_monthly
SELECT replace(weather_id,'202512','202612'), property_id, add_months(month_start_date,12), avg_temp_f, hdd, cdd, base_temp_f, 'Sample data extended'
FROM fact_property_weather_monthly s
WHERE month_start_date=DATE'2025-12-01'
  AND NOT EXISTS (SELECT 1 FROM fact_property_weather_monthly x WHERE x.weather_id=replace(s.weather_id,'202512','202612'));

INSERT INTO fact_property_sustainability_monthly
SELECT replace(record_id,'202512','202612'), property_id, add_months(month_start_date,12), renewable_electricity_pct,
       waste_generated_kg, waste_diverted_kg, 'Sample data extended'
FROM fact_property_sustainability_monthly s
WHERE month_start_date=DATE'2025-12-01'
  AND NOT EXISTS (SELECT 1 FROM fact_property_sustainability_monthly x WHERE x.record_id=replace(s.record_id,'202512','202612'));

-- ===== 3. Benchmark targets for every property and metric =====
MERGE INTO fact_property_benchmark_target t
USING (
 SELECT concat('BMT-',substr(p.property_id,6,3),'-',m.code) target_id, p.property_id, m.metric, m.unit,
        CAST(round(m.base*(0.9+pmod(hash(p.property_id,m.code),30)/100.0),2) AS DOUBLE) target_value
 FROM (SELECT property_id FROM dim_property WHERE property_id LIKE 'PROP-%') p
 CROSS JOIN (SELECT * FROM VALUES
   ('COST','Cost per sq ft','USD per sq ft',2.50),
   ('USAGE','Usage per sq ft','kBtu per sq ft',55.0),
   ('EMIS','Emissions per sq ft','kg CO2e per sq ft',9.0)
   AS m(code,metric,unit,base)) m
) s ON t.target_id=s.target_id
WHEN NOT MATCHED THEN INSERT (target_id,property_id,metric,target_value,unit,target_year,notes,created_at,updated_at)
VALUES (s.target_id,s.property_id,s.metric,s.target_value,s.unit,2027,'Sample data extended',current_timestamp(),current_timestamp());
