-- MySQL 8 DDL for the current-phase Case Log schema.
-- Creates three case tables but loads no data.
-- Does not modify orders, drivers, or deliveries.
-- Raw workbook values and source locations are preserved in raw_case_log.

CREATE TABLE IF NOT EXISTS raw_case_log (
    raw_case_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_file_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    source_ref VARCHAR(512) NOT NULL,
    sheet_name VARCHAR(128) NOT NULL,
    `row_number` INT UNSIGNED NOT NULL,
    raw_values JSON NOT NULL,
    parse_status VARCHAR(32) NOT NULL,

    PRIMARY KEY (raw_case_id),
    UNIQUE KEY uq_raw_case_source (
        source_file_hash,
        sheet_name,
        `row_number`
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS clean_cases (
    case_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    case_no VARCHAR(64) NULL,
    opened_on DATE NULL,
    opened_date_status VARCHAR(32) NULL,
    closed_on DATE NULL,
    closed_date_status VARCHAR(32) NULL,
    case_type VARCHAR(64) NULL,
    category VARCHAR(128) NULL,
    category_status VARCHAR(32) NULL,
    system_version VARCHAR(16) NULL,
    order_id INT NULL,
    order_link_status VARCHAR(32) NULL,
    driver_id INT NULL,
    driver_link_status VARCHAR(32) NULL,
    reporting_zone VARCHAR(64) NULL,
    zone_status VARCHAR(32) NULL,
    historical_resolution VARCHAR(255) NULL,
    refund_amount DECIMAL(13, 2) NULL,
    refund_status VARCHAR(32) NULL,
    voucher_amount DECIMAL(13, 2) NULL,
    voucher_status VARCHAR(32) NULL,
    approval_status VARCHAR(32) NULL,
    guide_gap_status VARCHAR(64) NULL,
    review_flags JSON NULL,

    PRIMARY KEY (case_id),
    KEY ix_clean_cases_opened_on (opened_on),
    KEY ix_clean_cases_driver_id (driver_id),
    KEY ix_clean_cases_reporting_zone (reporting_zone),
    KEY ix_clean_cases_system_order (system_version, order_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE clean_cases
    MODIFY COLUMN guide_gap_status VARCHAR(64) NULL;

CREATE TABLE IF NOT EXISTS clean_case_members (
    raw_case_id BIGINT UNSIGNED NOT NULL,
    case_id BIGINT UNSIGNED NOT NULL,
    member_role VARCHAR(32) NOT NULL,
    dedup_status VARCHAR(32) NOT NULL,
    candidate_group_id VARCHAR(64) NULL,
    dedup_reason VARCHAR(255) NULL,
    rule_version VARCHAR(64) NOT NULL,

    PRIMARY KEY (raw_case_id),
    KEY ix_case_members_case_id (case_id),

    CONSTRAINT fk_case_members_raw
        FOREIGN KEY (raw_case_id) REFERENCES raw_case_log (raw_case_id),
    CONSTRAINT fk_case_members_case
        FOREIGN KEY (case_id) REFERENCES clean_cases (case_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE OR REPLACE VIEW view_weekly_complaints_by_driver AS
SELECT
    DATE_SUB(c.opened_on, INTERVAL WEEKDAY(c.opened_on) DAY) AS week_start,
    COALESCE(NULLIF(TRIM(d.driver_code), ''), 'Unknown') AS driver_code,
    COUNT(*) AS complaints
FROM clean_cases c
LEFT JOIN drivers d ON d.driver_id = c.driver_id
WHERE c.opened_on IS NOT NULL
  AND LOWER(COALESCE(c.category, '')) NOT LIKE '%compliment%'
GROUP BY
    DATE_SUB(c.opened_on, INTERVAL WEEKDAY(c.opened_on) DAY),
    COALESCE(NULLIF(TRIM(d.driver_code), ''), 'Unknown');

CREATE OR REPLACE VIEW view_weekly_complaints_by_zone AS
SELECT
    DATE_SUB(opened_on, INTERVAL WEEKDAY(opened_on) DAY) AS week_start,
    COALESCE(NULLIF(TRIM(reporting_zone), ''), 'Unknown') AS reporting_zone,
    COUNT(*) AS complaints
FROM clean_cases
WHERE opened_on IS NOT NULL
  AND LOWER(COALESCE(category, '')) NOT LIKE '%compliment%'
GROUP BY
    DATE_SUB(opened_on, INTERVAL WEEKDAY(opened_on) DAY),
    COALESCE(NULLIF(TRIM(reporting_zone), ''), 'Unknown');