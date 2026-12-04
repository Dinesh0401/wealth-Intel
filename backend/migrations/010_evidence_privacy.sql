-- Optional exact canonical observation provenance; legacy external evidence remains valid.
ALTER TABLE research_evidence ADD COLUMN observation_id uuid REFERENCES observations(id);
CREATE INDEX research_evidence_observation_idx ON research_evidence(observation_id) WHERE observation_id IS NOT NULL;
-- Identity records must also default deny when a restricted privacy role is granted access.
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;
CREATE POLICY users_owner ON users USING(id=nullif(current_setting('wealthintel.owner_id',true),'')::uuid)
 WITH CHECK(id=nullif(current_setting('wealthintel.owner_id',true),'')::uuid);
