"""Static integrity check for the mobile UI, independent of browser JavaScript."""
from html.parser import HTMLParser
from pathlib import Path
from collections import Counter
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]
ROUTES = {"home","plan","stock","fund","trade","market","research","more","settings"}

class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.routes = []
        self.anchors = []
        self.assets = []
        self.buttons = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a: self.ids.append(a["id"])
        if "data-modern-route" in a: self.routes.append(a["data-modern-route"])
        if "data-anchor" in a: self.anchors.append(a["data-anchor"])
        if tag == "script" and "src" in a: self.assets.append(a["src"])
        if tag == "link" and a.get("rel") in {"stylesheet","manifest","icon"}: self.assets.append(a["href"])
        if tag == "button" and a.get("id") in {"modernMenu","modernClose","modernFocusSearch","modernQuick"}:
            self.buttons.append(a)

class MobileIntegrity(unittest.TestCase):
    def setUp(self):
        self.doc = Document()
        self.doc.feed((ROOT/"index.html").read_text(encoding="utf8"))
    def test_unique_ids(self):
        self.assertFalse([k for k,v in Counter(self.doc.ids).items() if v>1])
    def test_routes(self):
        self.assertEqual(set(self.doc.routes), ROUTES)
        self.assertTrue(set(self.doc.anchors).issubset(self.doc.ids))
    def test_assets(self):
        for asset in self.doc.assets:
            if "://" not in asset:
                self.assertTrue((ROOT/asset).is_file(),asset)
    def test_named_icon_controls(self):
        self.assertEqual(len(self.doc.buttons),4)
        for b in self.doc.buttons:
            self.assertTrue(b.get("aria-label"))
    def test_manifest_scope(self):
        manifest=json.loads((ROOT/"manifest.webmanifest").read_text())
        self.assertEqual(manifest["scope"],"./")
        self.assertEqual(manifest["start_url"],"./")
        self.assertEqual(manifest["display"],"standalone")
if __name__=="__main__":unittest.main()
