"""Exercise the local history reader without using the owner's index or conversations."""
import importlib.util
import json
import os
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
api = runpy.run_path(str(ROOT/"skills/context-organize/scripts/sessions.py"))


class History(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, CODEX_HOME=str(self.root), CONTEXT_GUARD_SKIP_RECALL="0")
        env.start()
        self.addCleanup(env.stop)
        spec = importlib.util.spec_from_file_location("test_guard_history",ROOT/"guard.py")
        self.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.g)
        self.base = self.g.private(self.g.APP)/"session-books"
        (self.root/"sessions").mkdir()
        self.db = sqlite3.connect(self.root/"state_1.sqlite")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE threads(id,name,cwd,rollout_path,source,attached_thread_parent_id)")
        self.raw = self.thread("thread-one", "one")
        self.thread("child-123", "one", "subagent")
        self.thread("helper-123", "one", parent="thread-one")
        self.scan = self.call("scan")
        self.note = dict(scope=self.scan["scope"], session=self.scan["session"],
                         end=self.scan["stats"]["end"], version=self.scan["stats"]["version"],
                         revision=self.scan["revision"], label="示例",
                         chapters=[dict(fields={"目标":"排班","更正":"按本地日期","已有结果":"历史回执","依据":"文本复核"},refs=[2,3])])

    def thread(self, sid, folder, source="local", parent=None):
        path = self.root/"sessions"/("rollout-test-"+sid+".jsonl")
        self.db.execute("INSERT INTO threads VALUES (?,?,?,?,?,?)",
                        (sid,"Demo",str(self.root/folder),str(path),source,parent))
        self.db.commit()
        lines = [dict(type="session_meta",payload=dict(id=sid,source=source))]
        for role,text,phase in [("user","unique_private_source",None),
                                ("assistant","结果","final_answer"),("assistant","进度","commentary")]:
            lines.append(dict(type="response_item",timestamp="2026-11-06T21:00:00Z",
                              payload=dict(type="message",role=role,phase=phase,
                                           content=[dict(type="text",text=text)])))
        path.write_bytes(b"".join(json.dumps(row).encode()+b"\n" for row in lines))
        return path

    def call(self, op, name="Demo", **kw):
        return api["execute"](self.g,dict(action=op,name=name,**kw),self.base)

    def test_replay_and_stale_writer(self):
        self.assertEqual(self.scan["dates"],{"2026-11-07":{"开始":2,"结束":3,"提问":1,"答复":1}})
        preview = self.call("review",limit=1)
        self.assertEqual(preview["stats"]["next"],3)
        self.assertEqual(self.call("review",start=3)["preview"][0][2],"assistant")
        with self.raw.open("ab") as f:
            f.write(b'{"type":"other"}\n')
        original = self.raw.read_bytes()
        saved = self.call("save",**self.note)
        self.assertTrue(saved["verified"] and saved["changed"])
        with self.assertRaises(ValueError):
            self.call("save",**self.note)
        self.note.update(revision=saved["revision"])
        self.assertFalse(self.call("save",**self.note)["changed"])
        doc = self.call("read")["saved"]
        self.assertNotIn("unique_private_source",self.g.dump(doc))
        self.assertEqual(original,self.raw.read_bytes())
        self.assertEqual(len(doc["chapters"]),1)
        self.raw.write_bytes(original.replace(b'unique',b'edited'))
        with self.assertRaises(ValueError):
            self.call("save",**self.note)

    def test_scope_and_identity(self):
        self.call("save",**self.note)
        self.thread("thread-two","two")
        with self.assertRaises(ValueError):
            self.call("scan")
        scope = self.scan["scope"]
        self.assertEqual(self.call("recall",terms=["排班"],scope=scope)["count"],1)
        self.assertEqual(self.call("recall",name=None,id="thread-two",terms=["排班"])["count"],0)
        with self.assertRaises(ValueError):
            self.call("recall",name=None,scope=scope,terms=["排班"])
        self.assertEqual(self.call("recall",name=None,terms=["排班"])["count"],0)
        self.assertEqual(self.call("scan",scope=scope)["session"],self.scan["session"])

    def test_privacy(self):
        with patch.dict(os.environ, CONTEXT_GUARD_SKIP_RECALL="1"):
            self.assertEqual(self.call("save",**self.note),{"skipped":"privacy"})
        self.note["chapters"][0]["fields"]["依据"]="密码：示例"
        with self.assertRaises(ValueError):
            self.call("save",**self.note)
        folder,_=self.g.directory("thread-one",True)
        self.g.atomic(folder/"state.json",'{"privacy":true}')
        with self.assertRaises(ValueError):
            self.call("review")
        self.assertFalse(self.base.exists())

    def test_wrong_refs_and_missing_evidence(self):
        for refs in ([2],[3],[2,4],[2,999]):
            self.note["chapters"][0]["refs"]=refs
            with self.assertRaises(ValueError):
                self.call("save",**self.note)
        self.note["chapters"][0]["refs"]=[2,3]
        del self.note["chapters"][0]["fields"]["依据"]
        with self.assertRaises(ValueError):
            self.call("save",**self.note)

    def test_source_mismatch_and_truncated_file(self):
        original=self.raw.read_bytes()
        self.raw.write_bytes(original[:-10])
        with self.assertRaises(ValueError):
            self.call("save",**self.note)
        self.raw.write_bytes(original.replace(b"thread-one",b"thread-xxx"))
        with self.assertRaises(ValueError):
            self.call("review")

    def test_archive_alias_and_move(self):
        self.call("save",**self.note)
        self.db.execute("ALTER TABLE threads ADD COLUMN title")
        self.db.execute("UPDATE threads SET title='Other' WHERE id='thread-one'")
        self.db.commit()
        self.assertEqual(self.call("scan",name="Other")["session"],self.scan["session"])
        self.raw.rename(self.raw.with_suffix(".moved"))
        self.assertEqual(self.call("recall",name="Other",terms=["排班"])["count"],1)
        self.assertTrue(self.call("read")["saved"])
        with self.assertRaises(ValueError):
            self.call("review")
        folder,_=self.g.directory("thread-one",True)
        self.g.atomic(folder/"state.json",'{"privacy":true}')
        with self.assertRaises(ValueError):
            self.call("read")

    def test_earliest_same_day_pagination_and_coverage(self):
        self.assertEqual(self.scan["uncovered_dates"],["2026-11-07"])
        self.note["chapters"]=[dict(fields={"目标":"排班%02d"%i,"更正":"示例"},refs=[2,3]) for i in reversed(range(14))]
        self.call("save",**self.note)
        self.assertEqual(self.call("scan")["uncovered_dates"],[])
        self.assertFalse(self.call("scan")["source_advanced"])
        first=self.call("recall",terms=["排班"])
        last=self.call("recall",terms=["排班"],offset=first["next"])
        self.assertEqual(len(last["matches"]),2)
        self.assertIsNone(last["next"])
        self.assertEqual(first["matches"][0]["主题"]["fields"]["目标"],"排班00")
        with self.raw.open("ab") as h:
            h.write(self.raw.read_bytes().splitlines(True)[1])
        self.assertTrue(self.call("scan")["source_advanced"])

    def test_work_mode_text_only(self):
        head='<in-app-browser-context>private chrome text</in-app-browser-context>'
        visible=api["visible"]
        def message(text):
            return visible(dict(role="user",type="message",content=[dict(type="input_text",text=text)]))
        self.assertEqual(message(head+"\n## My request:\nfirst item")[1],"first item")
        self.assertIsNone(message(head))
