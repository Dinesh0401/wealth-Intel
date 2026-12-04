-- Additive catalogue and workspace schema. No provider approval is seeded.
CREATE TABLE sources (
 source_key varchar(80) PRIMARY KEY CHECK (source_key=lower(trim(source_key)) AND length(source_key)>0),
 name varchar(200) NOT NULL CHECK (length(trim(name))>0),
 rights_status text NOT NULL DEFAULT 'pending' CHECK (rights_status IN ('pending','approved','blocked')),
 retain_raw boolean NOT NULL DEFAULT false,
 freshness_days integer NOT NULL DEFAULT 7 CHECK (freshness_days BETWEEN 0 AND 365),
 CHECK (NOT retain_raw OR rights_status='approved')
);
CREATE TABLE instruments (
 id uuid PRIMARY KEY,
 canonical_key varchar(128) NOT NULL UNIQUE CHECK (length(trim(canonical_key))>0),
 name varchar(200) NOT NULL CHECK (length(trim(name))>0),
 kind text NOT NULL CHECK (kind IN ('fund','equity','index')),
 currency char(3) NOT NULL CHECK (currency='INR'),
 distribution text,
 CHECK ((kind='fund' AND distribution IS NOT NULL AND distribution IN ('growth','distribution')) OR (kind<>'fund' AND distribution IS NULL))
);
CREATE TABLE instrument_sources (
 source_key varchar(80) NOT NULL REFERENCES sources(source_key),
 external_key varchar(128) NOT NULL CHECK (length(trim(external_key))>0),
 instrument_id uuid NOT NULL REFERENCES instruments(id),
 PRIMARY KEY(source_key,external_key)
);
CREATE INDEX instrument_sources_instrument_idx ON instrument_sources(instrument_id,source_key,external_key);
CREATE TABLE workspaces (
 id uuid PRIMARY KEY,
 owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 name varchar(80) NOT NULL CHECK (length(trim(name))>0),
 UNIQUE(owner_id,id)
);
CREATE TABLE watchlists (
 id uuid PRIMARY KEY,
 owner_id uuid NOT NULL,
 workspace_id uuid NOT NULL,
 name varchar(80) NOT NULL CHECK (length(trim(name))>0),
 version integer NOT NULL CHECK (version>0),
 UNIQUE(owner_id,id),
 FOREIGN KEY(owner_id,workspace_id) REFERENCES workspaces(owner_id,id) ON DELETE CASCADE
);
CREATE INDEX watchlists_owner_workspace_idx ON watchlists(owner_id,workspace_id,id);
CREATE TABLE watchlist_items (
 owner_id uuid NOT NULL,
 watchlist_id uuid NOT NULL,
 instrument_id uuid NOT NULL REFERENCES instruments(id),
 position integer NOT NULL CHECK(position BETWEEN 1 AND 100),
 PRIMARY KEY(owner_id,watchlist_id,instrument_id),
 UNIQUE(owner_id,watchlist_id,position),
 FOREIGN KEY(owner_id,watchlist_id) REFERENCES watchlists(owner_id,id) ON DELETE CASCADE
);
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces FORCE ROW LEVEL SECURITY;
CREATE POLICY workspaces_owner ON workspaces USING (owner_id=nullif(current_setting('wealthintel.owner_id',true),'')::uuid) WITH CHECK (owner_id=nullif(current_setting('wealthintel.owner_id',true),'')::uuid);
ALTER TABLE watchlists ENABLE ROW LEVEL SECURITY;
ALTER TABLE watchlists FORCE ROW LEVEL SECURITY;
CREATE POLICY watchlists_owner ON watchlists USING (owner_id=nullif(current_setting('wealthintel.owner_id',true),'')::uuid) WITH CHECK (owner_id=nullif(current_setting('wealthintel.owner_id',true),'')::uuid);
ALTER TABLE watchlist_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE watchlist_items FORCE ROW LEVEL SECURITY;
CREATE POLICY watchlist_items_owner ON watchlist_items USING (owner_id=nullif(current_setting('wealthintel.owner_id',true),'')::uuid) WITH CHECK (owner_id=nullif(current_setting('wealthintel.owner_id',true),'')::uuid);
