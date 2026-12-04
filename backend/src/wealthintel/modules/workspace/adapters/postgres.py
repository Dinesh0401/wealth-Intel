"""Owner-scoped PostgreSQL workspace and watchlist repository."""
from wealthintel.shared.domain import Invalid,require_uuid
from ..domain import Workspace,Watchlist,WorkspaceConflict
class WorkspaceRepository:
    def __init__(self,database):self.database=database
    def add_workspace(self,workspace):
        if not isinstance(workspace,Workspace):raise Invalid("Workspace required")
        with self.database.transaction(workspace.owner_id) as c:
            c.execute("INSERT INTO workspaces(id,owner_id,name) VALUES(%s,%s,%s)",(workspace.id,workspace.owner_id,workspace.name))
    def get_workspace(self,owner,workspace_id):
        require_uuid(workspace_id)
        with self.database.transaction(owner) as c:
            r=c.execute("SELECT * FROM workspaces WHERE owner_id=%s AND id=%s",(owner,workspace_id)).fetchone()
            return Workspace(r["id"],r["owner_id"],r["name"]) if r else None
    def list_workspaces(self,owner,limit=20,after=None):
        if type(limit) is not int or not 1<=limit<=100:raise Invalid("Invalid page size")
        if after is not None:require_uuid(after)
        with self.database.transaction(owner) as c:
            rows=c.execute("SELECT * FROM workspaces WHERE owner_id=%s AND (%s::uuid IS NULL OR id>%s::uuid) ORDER BY id LIMIT %s",(owner,after,after,limit)).fetchall()
            return tuple(Workspace(r["id"],r["owner_id"],r["name"]) for r in rows)
    @staticmethod
    def _items(c,watch):
        for position,instrument in enumerate(watch.instruments,1):
            c.execute("INSERT INTO watchlist_items(owner_id,watchlist_id,instrument_id,position) VALUES(%s,%s,%s,%s)",(watch.owner_id,watch.id,instrument,position))
    def add_watchlist(self,watch):
        if not isinstance(watch,Watchlist) or watch.version!=1:raise Invalid("New watchlist version must be 1")
        with self.database.transaction(watch.owner_id) as c:
            c.execute("INSERT INTO watchlists(id,owner_id,workspace_id,name,version) VALUES(%s,%s,%s,%s,%s)",(watch.id,watch.owner_id,watch.workspace.id,watch.name,watch.version))
            self._items(c,watch)
    def get_watchlist(self,owner,watch_id):
        require_uuid(watch_id)
        with self.database.transaction(owner) as c:
            # One statement gives a consistent aggregate snapshot.
            r=c.execute("""SELECT w.*,s.name AS workspace_name,
              ARRAY(SELECT i.instrument_id FROM watchlist_items i WHERE i.owner_id=w.owner_id AND i.watchlist_id=w.id ORDER BY i.position) AS instruments
              FROM watchlists w JOIN workspaces s ON (s.owner_id,s.id)=(w.owner_id,w.workspace_id)
              WHERE w.owner_id=%s AND w.id=%s""",(owner,watch_id)).fetchone()
            if not r:return None
            return Watchlist(r["id"],Workspace(r["workspace_id"],r["owner_id"],r["workspace_name"]),r["name"],tuple(r["instruments"]),r["version"])
    def compare_and_swap(self,watch,expected_version):
        if not isinstance(watch,Watchlist) or type(expected_version) is not int or watch.version!=expected_version+1:raise Invalid("Invalid version transition")
        with self.database.transaction(watch.owner_id) as c:
            changed=c.execute("UPDATE watchlists SET name=%s,version=%s WHERE owner_id=%s AND id=%s AND workspace_id=%s AND version=%s",(watch.name,watch.version,watch.owner_id,watch.id,watch.workspace.id,expected_version))
            if changed.rowcount!=1:raise WorkspaceConflict("Watchlist changed or missing")
            c.execute("DELETE FROM watchlist_items WHERE owner_id=%s AND watchlist_id=%s",(watch.owner_id,watch.id))
            self._items(c,watch)
    def delete_workspace(self,owner,workspace_id):
        require_uuid(workspace_id)
        with self.database.transaction(owner) as c:
            return c.execute("DELETE FROM workspaces WHERE owner_id=%s AND id=%s",(owner,workspace_id)).rowcount==1

    def list_watchlists(self,owner,workspace_id,limit=20,after=None):
        require_uuid(workspace_id)
        if type(limit) is not int or not 1<=limit<=100:raise Invalid("Invalid page size")
        if after is not None:require_uuid(after)
        with self.database.transaction(owner) as c:
            rows=c.execute("""SELECT w.*,s.name AS workspace_name,
              ARRAY(SELECT i.instrument_id FROM watchlist_items i WHERE i.owner_id=w.owner_id AND i.watchlist_id=w.id ORDER BY i.position) AS instruments
              FROM watchlists w JOIN workspaces s ON (s.owner_id,s.id)=(w.owner_id,w.workspace_id)
              WHERE w.owner_id=%s AND w.workspace_id=%s AND (%s::uuid IS NULL OR w.id>%s::uuid)
              ORDER BY w.id LIMIT %s""",(owner,workspace_id,after,after,limit)).fetchall()
            return tuple(Watchlist(r["id"],Workspace(r["workspace_id"],r["owner_id"],r["workspace_name"]),r["name"],tuple(r["instruments"]),r["version"]) for r in rows)
    def delete_watchlist(self,owner,watch_id,expected_version):
        require_uuid(watch_id)
        if type(expected_version) is not int or expected_version<1:raise Invalid("Invalid version")
        with self.database.transaction(owner) as c:
            changed=c.execute("DELETE FROM watchlists WHERE owner_id=%s AND id=%s AND version=%s",(owner,watch_id,expected_version))
            if changed.rowcount!=1:raise WorkspaceConflict("Watchlist changed or missing")
