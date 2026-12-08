import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from main import secure_runtime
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
