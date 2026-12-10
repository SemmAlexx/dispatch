CREATE TABLE IF NOT EXISTS schema_version(version integer PRIMARY KEY);
INSERT INTO schema_version VALUES(1) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS users(
 id uuid PRIMARY KEY, email text UNIQUE NOT NULL,
 display_name text NOT NULL, password_hash text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS sessions(
 token_hash text PRIMARY KEY, user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 csrf_token text NOT NULL, expires_at timestamptz NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS login_limits(
 key_hash text PRIMARY KEY, failures integer NOT NULL DEFAULT 0,
 window_start timestamptz NOT NULL DEFAULT now());

-- Registry rows expose routing identifiers only, never customer or secret data.
CREATE TABLE IF NOT EXISTS workspace_registry(id uuid PRIMARY KEY);
CREATE TABLE IF NOT EXISTS hook_registry(id uuid PRIMARY KEY, workspace_id uuid NOT NULL);
CREATE TABLE IF NOT EXISTS workspaces(
 id uuid PRIMARY KEY REFERENCES workspace_registry(id), name text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS memberships(
 workspace_id uuid NOT NULL REFERENCES workspaces(id), user_id uuid NOT NULL REFERENCES users(id),
 role text NOT NULL CHECK(role IN ('owner','operator','viewer')),
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(workspace_id,user_id));
CREATE TABLE IF NOT EXISTS integrations(
 id uuid PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces(id),
 name text NOT NULL, inbound_cipher text NOT NULL, outbound_cipher text NOT NULL,
 active boolean NOT NULL DEFAULT true,
 approval_threshold integer NOT NULL DEFAULT 100000 CHECK(approval_threshold>=0),
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(workspace_id,id));
CREATE TABLE IF NOT EXISTS orders(
 id uuid PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces(id),
 integration_id uuid NOT NULL, external_id text NOT NULL,
 order_number text NOT NULL, customer text NOT NULL,
 amount_cents bigint NOT NULL CHECK(amount_cents>0), currency text NOT NULL CHECK(currency='USD'),
 payload_hash text NOT NULL, status text NOT NULL CHECK(status IN ('pending_approval','queued','delivered','rejected','dead_letter')),
 scenario text NOT NULL DEFAULT 'success' CHECK(scenario IN ('success','transient','permanent','timeout_once')),
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(workspace_id,external_id), UNIQUE(workspace_id,id),
 FOREIGN KEY(workspace_id,integration_id) REFERENCES integrations(workspace_id,id));
CREATE TABLE IF NOT EXISTS approvals(
 id uuid PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces(id),
 order_id uuid NOT NULL UNIQUE, actor_id uuid NOT NULL REFERENCES users(id),
 decision text NOT NULL CHECK(decision IN ('approved','rejected')), note text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(workspace_id,order_id) REFERENCES orders(workspace_id,id));
CREATE TABLE IF NOT EXISTS deliveries(
 id uuid PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces(id), order_id uuid NOT NULL UNIQUE,
 state text NOT NULL CHECK(state IN ('queued','sending','retry_wait','delivered','dead_letter')),
 attempts integer NOT NULL DEFAULT 0, generation integer NOT NULL DEFAULT 1,
 next_attempt_at timestamptz NOT NULL DEFAULT now(), lease_until timestamptz,
 claim_token uuid, receipt text, last_http_status integer, last_error text,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(workspace_id,order_id) REFERENCES orders(workspace_id,id), UNIQUE(workspace_id,id));
CREATE TABLE IF NOT EXISTS delivery_attempts(
 id uuid PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces(id), delivery_id uuid NOT NULL,
 generation integer NOT NULL, attempt integer NOT NULL,
 http_status integer, outcome text NOT NULL, duration_ms integer NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(workspace_id,delivery_id) REFERENCES deliveries(workspace_id,id));
CREATE TABLE IF NOT EXISTS audit_events(
 id uuid PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces(id), actor_id uuid REFERENCES users(id),
 action text NOT NULL, entity_id uuid, detail jsonb NOT NULL DEFAULT '{}'::jsonb,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS deliveries_due ON deliveries(state,next_attempt_at);
CREATE INDEX IF NOT EXISTS orders_recent ON orders(workspace_id,created_at DESC);
CREATE INDEX IF NOT EXISTS audit_recent ON audit_events(workspace_id,created_at DESC);

CREATE OR REPLACE FUNCTION app_workspace() RETURNS uuid LANGUAGE sql STABLE AS
 $$ SELECT NULLIF(current_setting('opsrelay.workspace_id',true),'')::uuid $$;
CREATE OR REPLACE FUNCTION app_user() RETURNS uuid LANGUAGE sql STABLE AS
 $$ SELECT NULLIF(current_setting('opsrelay.user_id',true),'')::uuid $$;

ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS workspace_scope ON workspaces;
CREATE POLICY workspace_scope ON workspaces USING(
 id=app_workspace() OR id IN (SELECT workspace_id FROM memberships WHERE user_id=app_user()))
 WITH CHECK(id=app_workspace());
ALTER TABLE memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE memberships FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS membership_scope ON memberships;
CREATE POLICY membership_scope ON memberships USING(workspace_id=app_workspace() OR user_id=app_user())
 WITH CHECK(workspace_id=app_workspace());

DO $$
DECLARE table_name text;
BEGIN
 FOREACH table_name IN ARRAY ARRAY['integrations','orders','approvals','deliveries','delivery_attempts','audit_events'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',table_name);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',table_name);
  EXECUTE format('DROP POLICY IF EXISTS tenant_scope ON %I',table_name);
  EXECUTE format('CREATE POLICY tenant_scope ON %I USING(workspace_id=app_workspace()) WITH CHECK(workspace_id=app_workspace())',table_name);
 END LOOP;
END $$;
