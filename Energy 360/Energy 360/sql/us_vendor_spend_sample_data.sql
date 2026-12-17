-- Energy 360: extra US sample data for vendors and vendor spend (all fictional test records).
-- Additive and repeatable: MERGE only inserts rows that are not there yet. Nothing is updated or deleted.
-- Fills: dim_vendor, fact_purchase_order, fact_purchase_order_line, fact_vendor_invoice,
--        fact_vendor_invoice_line, fact_vendor_payment  (12 vendors x every PROP-% property x 24 months, Jan 2025 to Dec 2026).
-- Run in the Databricks SQL editor.

USE CATALOG energy;
USE SCHEMA energy;

MERGE INTO dim_vendor t
USING (SELECT * FROM VALUES
 ('VEND-GEN-01','GEN-01','Lone Star Power & Light','Utility','Net 30','TX','Houston'),
 ('VEND-GEN-02','GEN-02','Great Lakes Natural Gas Co.','Utility','Net 30','IL','Chicago'),
 ('VEND-GEN-03','GEN-03','Pacific Coast Water District','Utility','Net 30','AZ','Phoenix'),
 ('VEND-GEN-04','GEN-04','Summit Energy Services','ESCO','Net 45','TX','Dallas'),
 ('VEND-GEN-05','GEN-05','Liberty Energy Brokers','Broker','Net 30','NY','New York'),
 ('VEND-GEN-06','GEN-06','Beacon Metering Solutions','Meter Provider','Net 30','TX','Austin'),
 ('VEND-GEN-07','GEN-07','Ironclad Controls and Automation','Contractor','Net 30','IL','Chicago'),
 ('VEND-GEN-08','GEN-08','BrightPath Lighting Retrofits','Contractor','Net 30','AZ','Tempe'),
 ('VEND-GEN-09','GEN-09','Northstar HVAC Services','Contractor','Net 30','NY','Albany'),
 ('VEND-GEN-10','GEN-10','Evergreen Solar Partners','Supplier','Net 45','AZ','Phoenix'),
 ('VEND-GEN-11','GEN-11','Atlas Facility Maintenance','Contractor','Net 30','TX','Dallas'),
 ('VEND-GEN-12','GEN-12','Keystone Energy Analytics','Consultant','Net 30','NY','New York')
 AS s(vendor_id,vendor_code,vendor_name,vendor_type,payment_terms,remit_state,remit_city)
) s ON t.vendor_id=s.vendor_id
WHEN NOT MATCHED THEN INSERT (vendor_id,vendor_code,vendor_name,vendor_type,payment_terms,vendor_status,
 remit_state,remit_city,remit_country_code,created_at,updated_at)
VALUES (s.vendor_id,s.vendor_code,s.vendor_name,s.vendor_type,s.payment_terms,'Active',
 s.remit_state,s.remit_city,'US',current_timestamp(),current_timestamp());

-- One row per property, vendor and month, with a spread of amounts so the vendors rank differently.
CREATE OR REPLACE TEMP VIEW gen_vendor_spend AS
SELECT p.property_id,
       substr(p.property_id,6) AS prop_code,
       v.vendor_id, substr(v.vendor_id,10) AS vend_code, v.category, v.item, v.weight,
       m.n,
       add_months(DATE'2025-01-10', m.n-1) AS order_date,
       round(v.weight * (0.60 + pmod(hash(p.property_id, v.vendor_id, m.n), 80)/100.0) * 1000, 2) AS total_amount
FROM (SELECT property_id FROM dim_property WHERE property_id LIKE 'PROP-%') p
CROSS JOIN (SELECT * FROM VALUES
   ('VEND-GEN-01','Electricity Supply','Electric supply service',48.0),
   ('VEND-GEN-02','Gas Supply','Natural gas supply service',36.0),
   ('VEND-GEN-03','Water Service','Water and sewer service',14.0),
   ('VEND-GEN-04','Energy Services','Supply management fee',29.0),
   ('VEND-GEN-05','Energy Procurement','Procurement advisory',9.0),
   ('VEND-GEN-06','Metering Equipment','Meter service and data',11.0),
   ('VEND-GEN-07','Energy Controls','Controls maintenance',18.0),
   ('VEND-GEN-08','Energy Efficiency','Lighting retrofit work',22.0),
   ('VEND-GEN-09','Maintenance','HVAC service',25.0),
   ('VEND-GEN-10','Renewable Energy','Solar power purchase',31.0),
   ('VEND-GEN-11','Maintenance','Facility maintenance',16.0),
   ('VEND-GEN-12','Consulting','Energy analytics subscription',7.0)
   AS v(vendor_id,category,item,weight)) v
CROSS JOIN (SELECT explode(sequence(1,24)) AS n) m;

MERGE INTO fact_purchase_order t
USING (SELECT concat('PO-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS purchase_order_id, g.* FROM gen_vendor_spend g) s
ON t.purchase_order_id=s.purchase_order_id
WHEN NOT MATCHED THEN INSERT (purchase_order_id,purchase_order_number,property_id,vendor_id,order_date,
 requested_delivery_date,approved_date,currency_code,subtotal_amount,tax_amount,total_amount,buyer_name,department,
 cost_center,approval_status,purchase_order_status,description,created_at)
VALUES (s.purchase_order_id,concat('PO-2026-',s.prop_code,'-',s.vend_code,'-',lpad(s.n,2,'0')),s.property_id,s.vendor_id,s.order_date,
 date_add(s.order_date,20),date_add(s.order_date,2),'USD',round(s.total_amount*0.94,2),round(s.total_amount*0.06,2),s.total_amount,
 'Energy Procurement Team','Facilities',concat('CC-',s.property_id),'Approved',
 CASE WHEN s.order_date < add_months(current_date(),-1) THEN 'Closed' ELSE 'Open' END,s.item,current_timestamp());

MERGE INTO fact_purchase_order_line t
USING (SELECT concat('POL-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS purchase_order_line_id,
              concat('PO-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS purchase_order_id, g.* FROM gen_vendor_spend g) s
ON t.purchase_order_line_id=s.purchase_order_line_id
WHEN NOT MATCHED THEN INSERT (purchase_order_line_id,purchase_order_id,property_id,item_description,procurement_category,
 quantity,unit_of_measure,unit_price,line_amount,currency_code,requested_start_date,requested_end_date,created_at)
VALUES (s.purchase_order_line_id,s.purchase_order_id,s.property_id,s.item,s.category,1,'Each',s.total_amount,s.total_amount,'USD',
 s.order_date,last_day(s.order_date),current_timestamp());

MERGE INTO fact_vendor_invoice t
USING (SELECT concat('VINV-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS vendor_invoice_id,
              concat('PO-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS purchase_order_id, g.* FROM gen_vendor_spend g) s
ON t.vendor_invoice_id=s.vendor_invoice_id
WHEN NOT MATCHED THEN INSERT (vendor_invoice_id,vendor_invoice_number,vendor_id,property_id,purchase_order_id,invoice_date,due_date,
 subtotal_amount,tax_amount,total_amount,currency_code,invoice_status,approval_status,created_at)
VALUES (s.vendor_invoice_id,concat('SUP-',s.prop_code,'-',s.vend_code,'-',lpad(s.n,2,'0')),s.vendor_id,s.property_id,s.purchase_order_id,
 date_add(s.order_date,12),date_add(s.order_date,42),round(s.total_amount*0.94,2),round(s.total_amount*0.06,2),s.total_amount,'USD',
 CASE WHEN date_add(s.order_date,42) < current_date() THEN 'Paid' ELSE 'Approved' END,'Approved',current_timestamp());

MERGE INTO fact_vendor_invoice_line t
USING (SELECT concat('VIL-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS vendor_invoice_line_id,
              concat('VINV-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS vendor_invoice_id,
              concat('POL-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS purchase_order_line_id, g.* FROM gen_vendor_spend g) s
ON t.vendor_invoice_line_id=s.vendor_invoice_line_id
WHEN NOT MATCHED THEN INSERT (vendor_invoice_line_id,vendor_invoice_id,purchase_order_line_id,property_id,description,
 quantity,unit_of_measure,unit_price,line_amount,currency_code,created_at)
VALUES (s.vendor_invoice_line_id,s.vendor_invoice_id,s.purchase_order_line_id,s.property_id,s.item,1,'Each',s.total_amount,s.total_amount,'USD',current_timestamp());

MERGE INTO fact_vendor_payment t
USING (SELECT concat('PAY-VINV-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS vendor_payment_id,
              concat('VINV-GEN-',prop_code,'-',vend_code,'-',lpad(n,2,'0')) AS vendor_invoice_id, g.*
       FROM gen_vendor_spend g WHERE date_add(order_date,42) < current_date()) s
ON t.vendor_payment_id=s.vendor_payment_id
WHEN NOT MATCHED THEN INSERT (vendor_payment_id,vendor_invoice_id,vendor_id,property_id,payment_date,payment_reference,
 payment_method,payment_amount,currency_code,payment_status,created_at)
VALUES (s.vendor_payment_id,s.vendor_invoice_id,s.vendor_id,s.property_id,date_add(s.order_date,38),
 concat('ACH-',s.vendor_payment_id),'ACH',s.total_amount,'USD','Paid',current_timestamp());

-- VALIDATION: top US vendors by invoiced spend.
SELECT v.vendor_name, v.vendor_type, count(*) AS invoices, round(sum(i.total_amount),2) AS invoiced_usd
FROM fact_vendor_invoice i JOIN dim_vendor v ON v.vendor_id=i.vendor_id
GROUP BY v.vendor_name, v.vendor_type ORDER BY invoiced_usd DESC LIMIT 15;
