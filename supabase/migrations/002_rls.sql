-- Row Level Security for the Supabase Data API.
-- Run AFTER 001_schema.sql in the Supabase SQL editor.
-- The FastAPI service must use the database owner or service role, which bypasses RLS.
-- Do not point DATABASE_URL at the anon role.

CREATE OR REPLACE FUNCTION kin_role() RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT COALESCE(
    auth.jwt() -> 'app_metadata' ->> 'role',
    auth.jwt() -> 'user_metadata' ->> 'role',
    'viewer'
  );
$$;

GRANT USAGE ON SCHEMA public TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'investigations','sources','source_versions','investigation_sources','chunks','entities',
    'entity_mentions','relationships','events','claims','claim_evidence','findings','agent_runs',
    'reports','approvals','documents','hypotheses','assessments','alerts','watchlists'
  ]
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS %I ON %I', t || '_read', t);
    EXECUTE format('CREATE POLICY %I ON %I FOR SELECT TO authenticated USING (true)', t || '_read', t);
    EXECUTE format('DROP POLICY IF EXISTS %I ON %I', t || '_write', t);
    EXECUTE format(
      'CREATE POLICY %I ON %I FOR ALL TO authenticated USING (kin_role() IN (''analyst'',''admin'')) WITH CHECK (kin_role() IN (''analyst'',''admin''))',
      t || '_write', t
    );
  END LOOP;
END $$;

ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS audit_log_read ON audit_log;
CREATE POLICY audit_log_read ON audit_log FOR SELECT TO authenticated USING (true);
DROP POLICY IF EXISTS audit_log_insert ON audit_log;
CREATE POLICY audit_log_insert ON audit_log FOR INSERT TO authenticated
  WITH CHECK (kin_role() IN ('analyst', 'admin'));
-- No UPDATE or DELETE policy: combined with kin_audit_immutable(), the log is append-only.

REVOKE UPDATE, DELETE ON audit_log FROM authenticated;
