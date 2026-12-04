"""Authentication port and test-only credential adapter.

No signup, passwords or self-issued production tokens. Opaque test credentials
are injected by a trusted test harness; no public endpoint provisions them.
"""
from typing import Protocol
from uuid import UUID
import hashlib,hmac
class Authenticator(Protocol):
    def authenticate(self,credential:str)->UUID|None:...
class TestCredentials:
    __test__=False
    def __init__(self,entries:dict[str,UUID]):
        self.entries=[(hashlib.sha256(t.encode()).digest(),owner) for t,owner in entries.items()]
    def authenticate(self,credential):
        if not credential or len(credential)>256:return None
        key=hashlib.sha256(credential.encode()).digest()
        result=None
        for digest,owner in self.entries:
            if hmac.compare_digest(key,digest):result=owner
        return result
