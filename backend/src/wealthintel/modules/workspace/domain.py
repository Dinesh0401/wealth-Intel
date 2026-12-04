"""Owner-bound workspace and watchlist aggregates."""
from dataclasses import dataclass,replace
from uuid import UUID,uuid4
from wealthintel.shared.domain import Invalid,require_uuid,bounded_text
class WorkspaceConflict(RuntimeError):pass

@dataclass(frozen=True)
class Workspace:
    id:UUID
    owner_id:UUID
    name:str
    def __post_init__(self):
        require_uuid(self.id);require_uuid(self.owner_id)
        object.__setattr__(self,"name",bounded_text(self.name,80))
@dataclass(frozen=True)
class Watchlist:
    id:UUID
    workspace:Workspace
    name:str
    instruments:tuple[UUID,...]=()
    version:int=1
    def __post_init__(self):
        require_uuid(self.id)
        if not isinstance(self.workspace,Workspace):raise Invalid("Workspace required")
        object.__setattr__(self,"name",bounded_text(self.name,80))
        if not isinstance(self.instruments,tuple) or len(self.instruments)>100 or any(not isinstance(i,UUID) for i in self.instruments) or len(set(self.instruments))!=len(self.instruments):raise Invalid("Unique instrument identities required")
        if type(self.version) is not int or self.version<1:raise Invalid("Invalid version")
    @property
    def owner_id(self):return self.workspace.owner_id
    @classmethod
    def create(cls,workspace,name):return cls(uuid4(),workspace,name)
    def add(self,instrument):
        require_uuid(instrument)
        if instrument in self.instruments:return self
        return replace(self,instruments=(*self.instruments,instrument),version=self.version+1)
    def remove(self,instrument):
        require_uuid(instrument)
        if instrument not in self.instruments:return self
        return replace(self,instruments=tuple(i for i in self.instruments if i!=instrument),version=self.version+1)
