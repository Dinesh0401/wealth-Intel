import sys
import tempfile
import unittest
import json
import threading
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from main import secure_runtime, BoundedServer, cloud_handler
from synthetic_service import Worker

class HardeningTests(unittest.TestCase):
    def test_runtime_permissions_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"runtime"
            secure_runtime(root)
            db=root/"synthetic.db"
            db.touch(mode=0o600)
            secure_runtime(root)
            db.chmod(0o644)
            with self.assertRaises(ValueError): secure_runtime(root)
            db.unlink()
            db.symlink_to(Path(tmp)/"missing")
            with self.assertRaises(ValueError): secure_runtime(root)

    def test_backoff_and_reset(self):
        w=Worker(Path("unused"),interval=10)
        w.batch=Mock(side_effect=[OSError(),OSError(),None])
        stop=Mock()
        stop.is_set.side_effect=[False,False,False,True]
        w.loop(stop)
        self.assertEqual([c.args[0] for c in stop.wait.call_args_list],[20,40,10])

    def test_actual_http_security_and_readiness_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker=Worker(Path(tmp)/"synthetic.db",interval=10)
            with BoundedServer(("127.0.0.1",0),cloud_handler(worker)) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                def request(path,headers=()):
                    conn=HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                    try:
                        conn.putrequest("GET",path)
                        for key,value in headers:
                            conn.putheader(key,value)
                        conn.endheaders()
                        res=conn.getresponse()
                        return res.status,dict(res.getheaders()),json.loads(res.read())
                    finally:
                        conn.close()
                try:
                    self.assertEqual(request("/health")[0],503)
                    worker.batch()
                    code,headers,data=request("/health")
                    self.assertEqual(code,200)
                    self.assertEqual(data["source"],"SYNTHETIC_ONLY")
                    self.assertIs(data["is_live"],False)
                    self.assertEqual(data["private_access"],"not_configured")
                    self.assertEqual(headers["Cache-Control"],"no-store")
                    self.assertEqual(headers["X-Frame-Options"],"DENY")
                    self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
                    for path in ("/api/snapshot","/api/synthetic/latest","/api/rehearsal/dashboard","/api/rehearsal/challenge"):
                        self.assertEqual(request(path)[0],403)
                    self.assertEqual(request("/health",[("Content-Length","1")])[0],400)
                    self.assertEqual(request("/health",[("X-WI-Time","1"),("X-WI-Time","2")])[0],400)
                    with worker.lock:
                        worker.failed=True
                    self.assertEqual(request("/health")[0],503)
                    worker.batch()
                    self.assertEqual(request("/health")[0],200)
                finally:
                    server.shutdown()
                    thread.join(timeout=3)
