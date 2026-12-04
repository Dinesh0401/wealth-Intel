"""HTTP adapter. Authentication is injected; no public account provisioning."""
from decimal import Decimal
from uuid import UUID
from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from psycopg_pool import PoolTimeout
from wealthintel.modules.planning.domain import Money, Scenario, DomainError, NotFound, Conflict
from wealthintel.modules.planning.application import GoalService

class GoalInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name:str=Field(min_length=1,max_length=80)
    target:Decimal=Field(gt=0,le=Decimal("1000000000000"),max_digits=15,decimal_places=2)
    monthly:Decimal=Field(ge=0,le=Decimal("1000000000000"),max_digits=15,decimal_places=2)
    months:int=Field(strict=True,ge=1,le=600)
    annual_return:Decimal=Field(ge=Decimal("-.99"),le=1,max_digits=9,decimal_places=8)
    def parts(self):
        return self.name,Money(self.target),Scenario(Money(self.monthly),self.months,self.annual_return)

class GoalUpdate(GoalInput):
    expected_version:int=Field(strict=True,ge=1)

def present(g):
    return {"id":str(g.id),"name":g.name,"currency":g.target.currency,"target":str(g.target.amount),"monthly":str(g.scenario.monthly.amount),"months":g.scenario.months,"annual_return":str(g.scenario.annual_return),"projected":str(g.scenario.projected()),"version":g.version,"projection_kind":"hypothetical"}

def create_app(service:GoalService,auth,*,lifespan=None):
    app=FastAPI(title="WealthIntel planning slice",version="0.1.0",docs_url=None,redoc_url=None,lifespan=lifespan)
    bearer=HTTPBearer(auto_error=False)
    def owner(credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
        principal=auth.authenticate(credentials.credentials) if credentials else None
        if principal is None:raise HTTPException(401,"Authentication required",headers={"WWW-Authenticate":"Bearer"})
        return principal
    @app.middleware("http")
    async def no_cache(request,call_next):
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        return response
    @app.exception_handler(DomainError)
    async def domain_error(request,exc):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail":str(exc)},status_code=422)
    @app.exception_handler(NotFound)
    async def missing(request,exc):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail":"Goal not found"},status_code=404)
    @app.exception_handler(Conflict)
    async def conflict(request,exc):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail":"Goal version conflict"},status_code=409)
    @app.exception_handler(PoolTimeout)
    async def busy(request,exc):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail":"Database temporarily busy"},status_code=503,headers={"Retry-After":"1"})
    @app.get("/health")
    def health():return {"status":"ok","scope":"planning"}
    @app.post("/v1/goals",status_code=201)
    def create(body:GoalInput,uid:UUID=Depends(owner)):
        return present(service.create(uid,*body.parts()))
    @app.get("/v1/goals")
    def list_goals(uid:UUID=Depends(owner)):
        return [present(g) for g in service.list(uid)]
    @app.get("/v1/goals/{goal_id}")
    def get(goal_id:UUID,uid:UUID=Depends(owner)):
        return present(service.get(uid,goal_id))
    @app.put("/v1/goals/{goal_id}")
    def update(goal_id:UUID,body:GoalUpdate,uid:UUID=Depends(owner)):
        return present(service.update(uid,goal_id,*body.parts(),body.expected_version))
    @app.delete("/v1/goals/{goal_id}",status_code=204)
    def delete(goal_id:UUID,expected_version:int,uid:UUID=Depends(owner)):
        service.delete(uid,goal_id,expected_version)
        return Response(status_code=204)
    return app
