"""Dependency composition. No production authentication adapter yet."""
from wealthintel.modules.planning.application import GoalService
from wealthintel.modules.planning.adapters.postgres import PostgresGoalRepository
from wealthintel.modules.planning.adapters.http import create_app
def build_app(dsn,auth):
    return create_app(GoalService(PostgresGoalRepository(dsn)),auth)
