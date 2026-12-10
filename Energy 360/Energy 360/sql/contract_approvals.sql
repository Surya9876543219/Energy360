-- Contract approval requests for Energy 360.
-- Adding or extending a contract from Property Energy Management creates a row here with
-- approval_status = 'Pending'. Nothing changes in dim_contract / bridge tables until the
-- request is Approved on the Contract Portfolio page.
CREATE TABLE IF NOT EXISTS energy.energy.fact_contract_approval (
  approval_id            STRING NOT NULL,
  request_type           STRING COMMENT 'New contract | Extend / Edit contract',
  scope                  STRING COMMENT 'Property | Meter',
  property_id            STRING,
  meter_id               STRING,
  link_id                STRING COMMENT 'bridge_property_contract / bridge_meter_contract id (edits only)',
  contract_id            STRING,
  contract_number        STRING,
  contract_name          STRING,
  supplier_vendor_id     STRING,
  commodity_id           STRING,
  current_start_date     DATE,
  current_end_date       DATE,
  requested_start_date   DATE,
  requested_end_date     DATE,
  currency_code          STRING,
  auto_renewal_flag      BOOLEAN,
  renewal_notice_days    INT,
  approval_status        STRING COMMENT 'Pending | Approved | Rejected',
  requested_by           STRING,
  requested_at           TIMESTAMP,
  decided_by             STRING,
  decided_at             TIMESTAMP,
  decision_note          STRING
) USING DELTA;

-- The app's service principal needs SELECT and MODIFY on this table (it reads, inserts and updates):
-- GRANT SELECT, MODIFY ON TABLE energy.energy.fact_contract_approval TO `<app service principal>`;
