"""Use cases and repository port; infrastructure is supplied by composition root."""
from typing import Protocol
from uuid import UUID
from .domain import Goal, Money, Scenario, NotFound

class GoalRepository(Protocol):
    def add(self,goal:Goal)->None:...
    def get(self,owner:UUID,goal_id:UUID)->Goal|None:...
    def list(self,owner:UUID)->list[Goal]:...
    def revise(self,owner:UUID,goal_id:UUID,name:str,target:Money,scenario:Scenario,expected_version:int)->Goal:...
    def delete(self,owner:UUID,goal_id:UUID,expected_version:int)->None:...

class GoalService:
    def __init__(self,repo:GoalRepository):self.repo=repo
    def create(self,owner:UUID,name:str,target:Money,scenario:Scenario):
        goal=Goal.create(owner,name,target,scenario)
        self.repo.add(goal)
        return goal
    def get(self,owner:UUID,goal_id:UUID):
        goal=self.repo.get(owner,goal_id)
        if goal is None:raise NotFound("Goal not found")
        return goal
    def list(self,owner:UUID):return self.repo.list(owner)
    def update(self,owner,goal_id,name,target,scenario,expected_version):
        return self.repo.revise(owner,goal_id,name,target,scenario,expected_version)
    def delete(self,owner,goal_id,expected_version):
        self.get(owner,goal_id)
        self.repo.delete(owner,goal_id,expected_version)
