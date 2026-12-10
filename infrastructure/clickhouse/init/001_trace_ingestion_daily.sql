-- Daily per-tenant trace-ingestion counters for the API analytics adapter
-- (services/api/tracewarden_api/services/analytics.py). The API inserts one
-- row per ingestion and aggregates with sum(ingestions) grouped by day.
CREATE DATABASE IF NOT EXISTS tracewarden;

CREATE TABLE IF NOT EXISTS tracewarden.trace_ingestion_daily
(
    tenant_id String,
    day       Date,
    ingestions UInt64
)
ENGINE = MergeTree
ORDER BY (tenant_id, day);
