-- Apply once as a database administrator, then grant both roles to the NOINHERIT app login.
BEGIN;
CREATE ROLE yarscout_tenant NOLOGIN NOSUPERUSER NOBYPASSRLS;
CREATE ROLE yarscout_service NOLOGIN NOSUPERUSER NOBYPASSRLS;
CREATE SCHEMA yarscout;
REVOKE ALL ON SCHEMA yarscout FROM PUBLIC;
CREATE SEQUENCE yarscout.task_id AS bigint;
CREATE TABLE yarscout.records (
    kind text NOT NULL,
    record_key text NOT NULL,
    owner_id bigint,
    expires_at double precision,
    ciphertext bytea NOT NULL,
    PRIMARY KEY (kind, record_key),
    CHECK ((kind IN ('users','tasks','alerts','blocked_sellers','auth_codes','admin_codes','sessions')
            AND owner_id IS NOT NULL)
        OR (kind IN ('promocodes','audit_logs','migration') AND owner_id IS NULL))
);
CREATE INDEX records_owner_kind ON yarscout.records (owner_id, kind);
CREATE INDEX records_expiry ON yarscout.records (kind, expires_at) WHERE expires_at IS NOT NULL;
ALTER TABLE yarscout.records ENABLE ROW LEVEL SECURITY;
ALTER TABLE yarscout.records FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_records ON yarscout.records TO yarscout_tenant
    USING (owner_id = nullif(current_setting('yarscout.owner_id', true), '')::bigint
        OR (kind = 'promocodes' AND record_key = current_setting('yarscout.promo', true)));
CREATE POLICY service_records ON yarscout.records TO yarscout_service USING (true);
GRANT USAGE ON SCHEMA yarscout TO yarscout_tenant, yarscout_service;
GRANT SELECT, INSERT, UPDATE, DELETE ON yarscout.records TO yarscout_tenant, yarscout_service;
GRANT USAGE ON SEQUENCE yarscout.task_id TO yarscout_tenant, yarscout_service;
GRANT UPDATE ON SEQUENCE yarscout.task_id TO yarscout_service;
COMMIT;
