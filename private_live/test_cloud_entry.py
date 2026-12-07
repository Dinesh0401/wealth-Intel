import importlib.util
import json
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from http.client import HTTPConnection

spec=importlib.util.spec_from_file_location("wispbyte_entry",Path(__file__).resolve().parents[1]/"main.py")
entry=importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)

class CloudEntryTests(unittest.TestCase):
    def test_allocated_port(self):
        self.assertEqual(entry.port_from_env({}),15397)
        self.assertEqual(entry.port_from_env({"SERVER_PORT":"18000","PORT":"19000"}),18000)
        with self.assertRaises(ValueError):entry.port_from_env({"PORT":"0"})

    def test_health_only_even_with_authorization(self):
        class Worker:
            path="unused"
            def ready(self):return True
        with ThreadingHTTPServer(("127.0.0.1",0),entry.cloud_handler(Worker())) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                def get(path):
                    conn=HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                    try:
                        conn.request("GET",path,headers={"Authorization":"Basic ZmFrZQ=="})
                        res=conn.getresponse()
                        return res.status,json.loads(res.read())
                    finally:conn.close()
                code,data=get("/health")
                self.assertEqual(code,200)
                self.assertFalse(data["is_live"])
                self.assertEqual(data["source"],"SYNTHETIC_ONLY")
                for path in ("/api/synthetic/latest","/api/snapshot","/api/health"):
                    self.assertEqual(get(path)[0],403)
            finally:
                server.shutdown()
                thread.join()

    def test_bounded_server_capacity(self):
        with entry.BoundedServer(("127.0.0.1",0),entry.cloud_handler(type("Worker",(),{"path":"unused","ready":lambda self:True})())) as server:
            for _ in range(8):self.assertTrue(server.slots.acquire(blocking=False))
            self.assertFalse(server.slots.acquire(blocking=False))
            for _ in range(8):server.slots.release()
            self.assertTrue(server.slots.acquire(blocking=False))
            server.slots.release()

    def test_real_local_http_probe(self):
        class Worker:
            path="unused"
            ready_flag=True
            def ready(self):return self.ready_flag
        worker=Worker()
        with entry.BoundedServer(("127.0.0.1",0),entry.cloud_handler(worker)) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                self.assertTrue(entry.local_probe(server.server_port))
                worker.ready_flag=False
                self.assertFalse(entry.local_probe(server.server_port))
            finally:
                server.shutdown()
                thread.join()
