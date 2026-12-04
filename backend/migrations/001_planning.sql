-- Phase 2 vertical slice. Applied by explicit migration command, not by HTTP requests.
CREATE TABLE IF NOT EXISTS schema_migrations (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS users (
 id uuid PRIMARY KEY,
 external_subject text NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS goals (
 id uuid PRIMARY KEY,
 owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 name varchar(80) NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 80),
 target_amount numeric(15,2) NOT NULL CHECK (target_amount > 0 AND target_amount <= 1000000000000),
 currency char(3) NOT NULL CHECK (currency = 'INR'),
 monthly_amount numeric(15,2) NOT NULL CHECK (monthly_amount >= 0 AND monthly_amount <= 1000000000000),
 months integer NOT NULL CHECK (months BETWEEN 1 AND 600),
 annual_return numeric(9,8) NOT NULL CHECK (annual_return BETWEEN -0.99 AND 1),
 version integer NOT NULL CHECK (version > 0)
);
CREATE INDEX IF NOT EXISTS goals_owner_id_idx ON goals(owner_id,id);
ALTER TABLE goals ENABLE ROW LEVEL SECURITY;
ALTER TABLE goals FORCE ROW LEVEL SECURITY;
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='goals' AND policyname='goals_owner') THEN
   CREATE POLICY goals_owner ON goals USING (owner_id = nullif(current_setting('wealthintel.owner_id', true),'')::uuid)
   WITH CHECK (owner_id = nullif(current_setting('wealthintel.owner_id', true),'')::uuid);
 END IF;
END $$;
INSERT INTO schema_migrations(version) VALUES(1) ON CONFLICT DO NOTHING;
