USE CATALOG energy;
USE SCHEMA energy;
-- ENERGY 360 | MORE COMPLIANCE STANDARDS, OBLIGATIONS AND SAMPLE REPORTS
-- Safe to re-run (MERGE on fixed IDs). Requires sql/property_compliance_and_budgeting.sql to have been run.
-- NYC LL84 / LL97 and Chicago CEBO are real programs, but check the thresholds and due dates with the authority before relying on them.
-- The corporate targets (EUI 80, water 40) are example internal targets. The 2025 report values are SAMPLE numbers (some deliberately above the limit so the Issue column has something to show).

MERGE INTO dim_compliance_standard t USING (SELECT * FROM VALUES
('STD-S-001','NYC-LL84','NYC Local Law 84 Energy and Water Benchmarking','Municipal','New York City','Benchmarking','Site EUI','kBtu/sq ft/year','DISCLOSE',NULL,DATE'2025-01-01',NULL,'Annual','NYC Mayors Office of Climate and Sustainability','https://www.nyc.gov/site/sustainablebuildings/',TRUE),
('STD-S-002','NYC-LL97','NYC Local Law 97 Emissions Limit (office, 2024-2029)','Municipal','New York City','Building Performance Standard','GHG Emissions','tCO2e/year','<=',1201.32,DATE'2025-01-01',NULL,'Annual','NYC Department of Buildings','https://www.nyc.gov/site/buildings/',TRUE),
('STD-S-003','CHI-CEBO','Chicago Energy Benchmarking Ordinance','Municipal','Chicago','Benchmarking','Site EUI','kBtu/sq ft/year','DISCLOSE',NULL,DATE'2025-01-01',NULL,'Annual','City of Chicago','https://www.chicago.gov/',TRUE),
('STD-S-004','CORP-EUI','Corporate Site EUI Target','Corporate','Portfolio','Internal Target','Site EUI','kBtu/sq ft/year','<=',80,DATE'2025-01-01',NULL,'Annual','Internal sustainability policy',NULL,TRUE),
('STD-S-005','CORP-WUI','Corporate Water Use Intensity Target','Corporate','Portfolio','Internal Target','Water Use Intensity','gal/sq ft/year','<=',40,DATE'2025-01-01',NULL,'Annual','Internal sustainability policy',NULL,TRUE),
('STD-S-006','CORP-GHG','Corporate GHG Emissions Disclosure','Corporate','Portfolio','Disclosure','GHG Emissions','tCO2e/year','DISCLOSE',NULL,DATE'2025-01-01',NULL,'Annual','Internal sustainability policy',NULL,TRUE)
 AS v(standard_id,standard_code,standard_name,jurisdiction_level,jurisdiction_name,program_type,metric_name,metric_unit,threshold_operator,threshold_value,effective_start_date,effective_end_date,reporting_frequency,source_authority,source_url,is_active)
) s ON t.standard_id=s.standard_id
WHEN MATCHED THEN UPDATE SET t.standard_code=s.standard_code,t.standard_name=s.standard_name,t.jurisdiction_level=s.jurisdiction_level,t.jurisdiction_name=s.jurisdiction_name,t.program_type=s.program_type,t.metric_name=s.metric_name,t.metric_unit=s.metric_unit,t.threshold_operator=s.threshold_operator,t.threshold_value=s.threshold_value,t.reporting_frequency=s.reporting_frequency,t.source_authority=s.source_authority,t.source_url=s.source_url,t.is_active=s.is_active,t.updated_at=current_timestamp()
WHEN NOT MATCHED THEN INSERT (standard_id,standard_code,standard_name,jurisdiction_level,jurisdiction_name,program_type,metric_name,metric_unit,threshold_operator,threshold_value,effective_start_date,effective_end_date,reporting_frequency,source_authority,source_url,is_active,created_at,updated_at)
VALUES (s.standard_id,s.standard_code,s.standard_name,s.jurisdiction_level,s.jurisdiction_name,s.program_type,s.metric_name,s.metric_unit,s.threshold_operator,s.threshold_value,s.effective_start_date,s.effective_end_date,s.reporting_frequency,s.source_authority,s.source_url,s.is_active,current_timestamp(),current_timestamp());

MERGE INTO bridge_property_compliance_obligation t USING (SELECT * FROM VALUES
('OBL-S-HOU-004','PROP-HOU-001','STD-S-004','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-HOU-005','PROP-HOU-001','STD-S-005','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-HOU-006','PROP-HOU-001','STD-S-006','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-DAL-004','PROP-DAL-001','STD-S-004','Annual',DATE'2025-01-01',DATE'2025-12-31','Non-Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-DAL-005','PROP-DAL-001','STD-S-005','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-DAL-006','PROP-DAL-001','STD-S-006','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-PHX-004','PROP-PHX-001','STD-S-004','Annual',DATE'2025-01-01',DATE'2025-12-31','Non-Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-PHX-005','PROP-PHX-001','STD-S-005','Annual',DATE'2025-01-01',DATE'2025-12-31','Non-Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-PHX-006','PROP-PHX-001','STD-S-006','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-CHI-003','PROP-CHI-001','STD-S-003','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-CHI-004','PROP-CHI-001','STD-S-004','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-CHI-005','PROP-CHI-001','STD-S-005','Annual',DATE'2025-01-01',DATE'2025-12-31','Non-Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-CHI-006','PROP-CHI-001','STD-S-006','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-NYC-001','PROP-NYC-001','STD-S-001','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-NYC-002','PROP-NYC-001','STD-S-002','Annual',DATE'2025-01-01',DATE'2025-12-31','Non-Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-NYC-004','PROP-NYC-001','STD-S-004','Annual',DATE'2025-01-01',DATE'2025-12-31','Non-Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-NYC-005','PROP-NYC-001','STD-S-005','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01'),
('OBL-S-NYC-006','PROP-NYC-001','STD-S-006','Annual',DATE'2025-01-01',DATE'2025-12-31','Compliant','Sustainability Manager',DATE'2026-05-01')
 AS v(obligation_id,property_id,standard_id,reporting_frequency,reporting_start_date,reporting_end_date,compliance_status,responsible_owner,next_submission_due_date)
) s ON t.obligation_id=s.obligation_id
WHEN MATCHED THEN UPDATE SET t.compliance_status=s.compliance_status,t.next_submission_due_date=s.next_submission_due_date,t.updated_at=current_timestamp()
WHEN NOT MATCHED THEN INSERT (obligation_id,property_id,standard_id,reporting_frequency,reporting_start_date,reporting_end_date,compliance_status,responsible_owner,next_submission_due_date,created_at,updated_at)
VALUES (s.obligation_id,s.property_id,s.standard_id,s.reporting_frequency,s.reporting_start_date,s.reporting_end_date,s.compliance_status,s.responsible_owner,s.next_submission_due_date,current_timestamp(),current_timestamp());

MERGE INTO fact_property_compliance_report t USING (SELECT * FROM VALUES
('RPT-S-HOU-004','OBL-S-HOU-004','PROP-HOU-001',DATE'2025-01-01',DATE'2025-12-31',13320.0,'MMBtu',6382500.0,'gal',1480,72,'kBtu/sq ft/year',34.5,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-HOU-2025','Sustainability Manager','Sample data'),
('RPT-S-HOU-005','OBL-S-HOU-005','PROP-HOU-001',DATE'2025-01-01',DATE'2025-12-31',13320.0,'MMBtu',6382500.0,'gal',1480,72,'kBtu/sq ft/year',34.5,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-HOU-2025','Sustainability Manager','Sample data'),
('RPT-S-HOU-006','OBL-S-HOU-006','PROP-HOU-001',DATE'2025-01-01',DATE'2025-12-31',13320.0,'MMBtu',6382500.0,'gal',1480,72,'kBtu/sq ft/year',34.5,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-HOU-2025','Sustainability Manager','Sample data'),
('RPT-S-DAL-004','OBL-S-DAL-004','PROP-DAL-001',DATE'2025-01-01',DATE'2025-12-31',29450.0,'MMBtu',9238000.0,'gal',2210,95,'kBtu/sq ft/year',29.8,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-DAL-2025','Sustainability Manager','Sample data'),
('RPT-S-DAL-005','OBL-S-DAL-005','PROP-DAL-001',DATE'2025-01-01',DATE'2025-12-31',29450.0,'MMBtu',9238000.0,'gal',2210,95,'kBtu/sq ft/year',29.8,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-DAL-2025','Sustainability Manager','Sample data'),
('RPT-S-DAL-006','OBL-S-DAL-006','PROP-DAL-001',DATE'2025-01-01',DATE'2025-12-31',29450.0,'MMBtu',9238000.0,'gal',2210,95,'kBtu/sq ft/year',29.8,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-DAL-2025','Sustainability Manager','Sample data'),
('RPT-S-PHX-004','OBL-S-PHX-004','PROP-PHX-001',DATE'2025-01-01',DATE'2025-12-31',8448.0,'MMBtu',4147200.0,'gal',760,88,'kBtu/sq ft/year',43.2,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-PHX-2025','Sustainability Manager','Sample data'),
('RPT-S-PHX-005','OBL-S-PHX-005','PROP-PHX-001',DATE'2025-01-01',DATE'2025-12-31',8448.0,'MMBtu',4147200.0,'gal',760,88,'kBtu/sq ft/year',43.2,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-PHX-2025','Sustainability Manager','Sample data'),
('RPT-S-PHX-006','OBL-S-PHX-006','PROP-PHX-001',DATE'2025-01-01',DATE'2025-12-31',8448.0,'MMBtu',4147200.0,'gal',760,88,'kBtu/sq ft/year',43.2,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-PHX-2025','Sustainability Manager','Sample data'),
('RPT-S-CHI-003','OBL-S-CHI-003','PROP-CHI-001',DATE'2025-01-01',DATE'2025-12-31',17775.0,'MMBtu',10372500.0,'gal',1610,79,'kBtu/sq ft/year',46.1,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-CHI-2025','Sustainability Manager','Sample data'),
('RPT-S-CHI-004','OBL-S-CHI-004','PROP-CHI-001',DATE'2025-01-01',DATE'2025-12-31',17775.0,'MMBtu',10372500.0,'gal',1610,79,'kBtu/sq ft/year',46.1,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-CHI-2025','Sustainability Manager','Sample data'),
('RPT-S-CHI-005','OBL-S-CHI-005','PROP-CHI-001',DATE'2025-01-01',DATE'2025-12-31',17775.0,'MMBtu',10372500.0,'gal',1610,79,'kBtu/sq ft/year',46.1,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-CHI-2025','Sustainability Manager','Sample data'),
('RPT-S-CHI-006','OBL-S-CHI-006','PROP-CHI-001',DATE'2025-01-01',DATE'2025-12-31',17775.0,'MMBtu',10372500.0,'gal',1610,79,'kBtu/sq ft/year',46.1,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-CHI-2025','Sustainability Manager','Sample data'),
('RPT-S-NYC-001','OBL-S-NYC-001','PROP-NYC-001',DATE'2025-01-01',DATE'2025-12-31',11928.0,'MMBtu',5254000.0,'gal',1290,84,'kBtu/sq ft/year',37.0,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-NYC-2025','Sustainability Manager','Sample data'),
('RPT-S-NYC-002','OBL-S-NYC-002','PROP-NYC-001',DATE'2025-01-01',DATE'2025-12-31',11928.0,'MMBtu',5254000.0,'gal',1290,84,'kBtu/sq ft/year',37.0,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-NYC-2025','Sustainability Manager','Sample data'),
('RPT-S-NYC-004','OBL-S-NYC-004','PROP-NYC-001',DATE'2025-01-01',DATE'2025-12-31',11928.0,'MMBtu',5254000.0,'gal',1290,84,'kBtu/sq ft/year',37.0,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-NYC-2025','Sustainability Manager','Sample data'),
('RPT-S-NYC-005','OBL-S-NYC-005','PROP-NYC-001',DATE'2025-01-01',DATE'2025-12-31',11928.0,'MMBtu',5254000.0,'gal',1290,84,'kBtu/sq ft/year',37.0,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-NYC-2025','Sustainability Manager','Sample data'),
('RPT-S-NYC-006','OBL-S-NYC-006','PROP-NYC-001',DATE'2025-01-01',DATE'2025-12-31',11928.0,'MMBtu',5254000.0,'gal',1290,84,'kBtu/sq ft/year',37.0,'gal/sq ft/year','Submitted',DATE'2026-04-20','SUB-NYC-2025','Sustainability Manager','Sample data')
 AS v(report_id,obligation_id,property_id,reporting_period_start,reporting_period_end,energy_use_value,energy_use_unit,water_use_value,water_use_unit,emissions_tco2e,energy_use_intensity,energy_intensity_unit,water_use_intensity,water_intensity_unit,report_status,submission_date,submission_reference,prepared_by,notes)
) s ON t.report_id=s.report_id
WHEN MATCHED THEN UPDATE SET t.energy_use_value=s.energy_use_value,t.water_use_value=s.water_use_value,t.emissions_tco2e=s.emissions_tco2e,t.energy_use_intensity=s.energy_use_intensity,t.water_use_intensity=s.water_use_intensity,t.updated_at=current_timestamp()
WHEN NOT MATCHED THEN INSERT (report_id,obligation_id,property_id,reporting_period_start,reporting_period_end,energy_use_value,energy_use_unit,water_use_value,water_use_unit,emissions_tco2e,energy_use_intensity,energy_intensity_unit,water_use_intensity,water_intensity_unit,report_status,submission_date,submission_reference,prepared_by,notes,created_at,updated_at)
VALUES (s.report_id,s.obligation_id,s.property_id,s.reporting_period_start,s.reporting_period_end,s.energy_use_value,s.energy_use_unit,s.water_use_value,s.water_use_unit,s.emissions_tco2e,s.energy_use_intensity,s.energy_intensity_unit,s.water_use_intensity,s.water_intensity_unit,s.report_status,s.submission_date,s.submission_reference,s.prepared_by,s.notes,current_timestamp(),current_timestamp());
