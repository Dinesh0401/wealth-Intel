"""Use cases and repository port; infrastructure is supplied by composition root."""
from typing import Protocol
from uuid import UUID
from .domain import Goal, Money, Scenario, NotFound

class GoalRepository(Protocol):
    def add(self,goal:Goal)->None:...
    def get(self,owner:UUID,goal_id:UUID)->Goal|None:...
    def list(self,owner:UUID)->list[Goal]:...
    def update(self,goal:Goal,expected_version:int)->None:...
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
        goal=self.get(owner,goal_id).revise(name,target,scenario,expected_version)
        self.repo.update(goal,expected_version)
        return goal
    def delete(self,owner,goal_id,expected_version):
        self.get(owner,goal_id)
        self.repo.delete(owner,goal_id,expected_version)
