"""Dependency composition. Pool lifecycle belongs to the application."""
from contextlib import asynccontextmanager
from wealthintel.infrastructure.database import Database
from wealthintel.modules.planning.application import GoalService
from wealthintel.modules.planning.adapters.postgres import PostgresGoalRepository
from wealthintel.modules.planning.adapters.http import create_app
def build_app(dsn,auth):
    # Create a fresh pool for each lifespan (including server restarts).
    class Binding:
        database=None
        def transaction(self,owner):return self.database.transaction(owner)
    binding=Binding()
    @asynccontextmanager
    async def lifespan(app):
        db=Database(dsn)
        try:
            db.open();binding.database=db
            yield
        finally:
            binding.database=None
            db.close()
    return create_app(GoalService(PostgresGoalRepository(binding)),auth,lifespan=lifespan)
