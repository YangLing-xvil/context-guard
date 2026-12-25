"""Exercise the packaged reader with a private, synthetic Codex home."""
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class Reader(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir(mode=0o700)
        with zipfile.ZipFile(ROOT / "downloads/Context-Guard.zip") as archive:
            archive.extractall(self.base)
        self.program = self.base / "Context-Guard" / "support" / "reader"
        for name in ("space.py", "index.html", "app.js", "style.css"):
            self.assertEqual((self.program/name).read_text(encoding="utf8"),
                             (ROOT/"reader"/name).read_text(encoding="utf8"))
        module = runpy.run_path(str(self.program / "space.py"))
        with patch.dict(os.environ, CODEX_HOME=str(self.home)):
            self.g = module["engine"]()
        self.reader = module["Space"](self.g)
        self.version = module["content_version"]
        self.project = "a" * 24

    def card(self, scope, body, stage="已确认"):
        folder, _ = self.g.directory("reader-demo", True)
        with self.g.library(folder, scope, True) as db:
            self.g.schema2(db)
            self.g.add_card(db, ("示范页面", "前端", stage, body, ""))

    def test_empty_and_first_habit(self):
        page = self.reader.call("space", {})
        self.assertEqual(page["warnings"], [])
        self.assertEqual(page["books"], [])
        self.assertTrue(page["projects"][0]["canWrite"])
        self.assertNotIn("/*app.js*/", self.reader.page)
        self.reader.call("change", dict(scope="global", op="add", title="展示格式",
                                       body="使用短标题", confirmed=True))
        page = self.reader.scan()
        self.assertEqual([b["scope"] for b in page["books"]], ["global"])
        self.assertIn("使用短标题", page["rows"][0]["search"])
        self.assertFalse((self.home / "hooks.json").exists())

    def test_same_title_kept_separate_and_session_linked(self):
        self.card(self.project, "首列固定")
        self.card("b" * 24, "首列不固定")
        folder = self.g.private(self.g.private(self.g.APP/"session-books")/self.project)
        sid = "c" * 24
        dates = {"2025-01-01": {}}
        book = dict(scope=self.project, session=sid, label="示例存档", dates=dates, chapters=[
            dict(fields={"目标":"界面检查", "关联主题":"示范页面"}, dates=list(dates), refs=[1])])
        self.g.atomic(folder/(sid+".json"), self.g.dump(book))
        page = self.reader.scan()
        self.assertEqual(page["warnings"], [])
        self.assertEqual(len(page["books"]), 2)
        section = page["sessions"][0]["sections"][0]
        self.assertEqual(section["book"], next(b["key"] for b in page["books"] if b["scope"] == self.project))
        self.assertNotIn("首列固定", self.reader.page)
        self.assertEqual(len([r for r in page["rows"] if r["ui"]]), 2)
        self.assertNotIn("sqlite3", json.dumps(page))

    def test_review_is_local_and_versioned(self):
        self.card(self.project, "确认按钮位置", "待核实")
        page = self.reader.scan()
        row = page["rows"][0]
        self.assertEqual(page["books"][0]["open"], [row["id"]])
        mark = dict(id=row["id"], ver=row["ver"], type="finish", value="已对照示例")
        self.reader.call("mark", mark)
        page = self.reader.scan()
        self.assertFalse(page["books"][0]["open"])
        self.assertEqual(page["books"][0]["done"][0]["text"], "已对照示例")
        self.assertEqual(page["rows"][0]["stage"], "待核实")
        with self.assertRaises(ValueError):
            self.reader.call("mark", dict(mark, ver="stale"))
        with self.assertRaises(ValueError):
            self.reader.call("diagram", dict(key="../unknown"))

    def test_preview_links_keep_images_local_and_reject_changes(self):
        import base64
        import hashlib
        self.card(self.project, "查看按钮布局")
        row = self.reader.scan()["rows"][0]
        pin = self.version(self.reader.rows[row["id"]])
        # Minimal PNG used only in the temporary test directory.
        sample = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        folder = self.g.private(self.reader.prefs/"images")
        path = folder/"demo.png"
        path.write_bytes(sample)
        digest = hashlib.sha256(sample).hexdigest()
        items = [dict(id=k, title="示例", file="demo.png", sha=digest) for k in ("d1", "d2")]
        items.append(dict(id="d3", title="未配图"))
        manual = {row["id"]: dict(scope=self.project, pin=pin, items=items)}
        self.g.atomic(self.reader.prefs/"manual.json", self.g.dump(manual))
        page = self.reader.scan()
        first, second, third = page["rows"][0]["manual"]
        self.assertEqual(first["ratio"], 1)
        self.assertEqual(first["imageGroup"], second["imageGroup"])
        self.assertNotIn("picture", third)
        for private in ("demo.png", digest, "iVBORw0KGgo"):
            self.assertNotIn(private, json.dumps(page))
        ref = dict(key="d1", id=row["id"], ver=row["ver"])
        self.assertEqual(base64.b64decode(self.reader.call("diagram", ref)["content"]), sample)
        with self.assertRaises(ValueError):
            self.reader.call("diagram", dict(ref, ver="old"))
        self.assertIsNone(self.reader.image_ratio("../demo.png"))
        path.write_bytes(b"updated")
        with self.assertRaises(ValueError):
            self.reader.call("diagram", ref)
