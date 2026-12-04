"""Restricted staging: real PostgreSQL, no external hosting."""
import hashlib,os,secrets
from uuid import uuid4
from pathlib import Path
import psycopg,pytest
from fastapi.testclient import TestClient
from wealthintel.infrastructure.migrations import migrate
from wealthintel.staging import create_staging,check_database,StagingCredential

def test_staging_rejects_admin_and_protects_planning():
    admin=os.environ["TEST_ADMIN_DSN"];app_dsn=os.environ["TEST_APP_DSN"]
    migrate(admin,Path(__file__).resolve().parents[1]/"migrations")
    owner=uuid4()
    with psycopg.connect(admin) as c:
        c.execute("GRANT USAGE ON SCHEMA public TO wealth_app")
        c.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON goals TO wealth_app")
        c.execute("INSERT INTO users(id,external_subject) VALUES(%s,%s)",(owner,str(owner)))
    token=secrets.token_urlsafe(32);digest=hashlib.sha256(token.encode()).hexdigest()
    try:
        with pytest.raises(RuntimeError,match="Unsafe"):check_database(admin)
        with pytest.raises(ValueError):StagingCredential("not-a-digest",str(owner))
        app=create_staging(app_dsn,digest,str(owner))
        with TestClient(app) as client:
            assert client.get("/ready").json()["mode"]=="restricted-staging"
            assert client.get("/v1/goals").status_code==401
            assert client.get("/v1/goals",headers={"Authorization":"Bearer "+"x"*43}).status_code==401
            headers={"Authorization":"Bearer "+token}
            response=client.post("/v1/goals",headers=headers,json={"name":"Synthetic staging","target":"10000","monthly":"1000","months":12,"annual_return":"0"})
            assert response.status_code==201
            assert client.get("/v1/goals",headers=headers).json()[0]["name"]=="Synthetic staging"
            assert client.post("/v1/research/requests",headers=headers,json={}).status_code==404
        with TestClient(create_staging(app_dsn,digest,str(owner))) as client:
            assert len(client.get("/v1/goals",headers=headers).json())==1
        print("RESTRICTED_STAGING_PERSISTENCE PASS",flush=True)
    finally:
        with psycopg.connect(admin) as c:c.execute("DELETE FROM users WHERE id=%s",(owner,))
