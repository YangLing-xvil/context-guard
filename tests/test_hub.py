"""End-to-end local library tests; synthetic data and temporary Codex homes only."""
from contextlib import redirect_stdout
from io import StringIO
import http.client
import importlib.util
import json
import os
from pathlib import Path
import runpy
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]


class Library(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name).resolve()
        self.home=self.base/"配置 Test"
        self.home.mkdir()
        saved=Path.cwd()
        self.addCleanup(os.chdir,saved)
        self.a=self.base/"设计台"
        self.b=self.base/"报表"
        self.a.mkdir()
        self.b.mkdir()
        os.chdir(self.a)
        with patch.dict(os.environ, CODEX_HOME=str(self.home)):
            spec=importlib.util.spec_from_file_location("local_test",ROOT/"guard.py")
            self.g=g=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(g)
        self.h=g.hub()
        self.f,_=g.directory("demo-hub",True)
        self.s=g.project_id()
        self.api=self.h.Hub(g,self.f)

    def view(self,scope="all",**kw):
        return self.api.call("list",dict(scope=scope,**kw))

    def change(self,row,op,fields=None,other=None,**kw):
        payload=dict(op=op,scope=row["scope"],rows=[dict(id=i["id"],ver=i["ver"])
            for i in ([row,other] if other else [row])],confirmed=True,fields=fields)
        payload.update(kw)
        return self.api.call("change",payload)

    def habit(self,title="排版",body="优先使用小标题"):
        return self.api.call("change",dict(op="add",confirmed=True,scope="global",title=title,body=body))

    def card(self,title="订单页",body="搜索在左",scope=None):
        with self.g.library(self.f,scope or self.s,True) as db:
            self.g.schema2(db)
            self.g.add_card(db,(title,"前端","已确认",body,""))

    def seed(self):
        g=self.g
        obj=dict(目标="导入核对",约束="保留源表",决定="只读核对")
        g.save_checked(self.f/"latest.json",dict(更新时间=g.stamp(),摘要=obj))
        g.bind_scope(self.f,obj)
        g.snapshot(self.f,False)
        g.merge_facts(self.f,self.s,self.f.name,obj)
        return self.view("notes")["rows"][0]

    def test_global_separate_project_switch_and_filter(self):
        self.habit()
        self.card()
        os.chdir(self.b)
        other=self.g.project_id()
        self.card("日汇总","分组显示",other)
        self.assertEqual(self.view()["total"],2)
        self.assertEqual(self.view("ui",q="订单 搜索")["total"],1)
        self.assertEqual(self.view("global")["total"],1)
        self.assertEqual(self.view(other,kind="前端")["rows"][0]["project"],"报表")
        self.assertEqual(self.view(self.s,q="日汇总")["total"],0)
        self.assertEqual(self.g.project_id(),other)
        self.assertEqual(self.g.lookup(self.f,other),[])
        self.assertEqual(self.g.rank_prefs(self.f,"排版"),["优先使用小标题"])

    def test_no_cutoff_and_read_only_links(self):
        with self.g.library(self.f,self.s,True) as db:
            self.g.schema2(db)
            for i in range(1072):
                self.g.add_card(db,("页面"+str(i),"前端","已确认","位置"+str(i),""))
        self.assertEqual(self.view("ui",start=1040)["total"],1072)
        self.assertEqual(len(self.view("ui",start=1040)["rows"]),32)
        self.assertEqual(self.view("ui",q="页面1071")["total"],1)
        self.assertFalse(self.view("../../../")["rows"])
        before=self.g.knowledge_base(self.f,self.s)/(self.s+".sqlite3")
        raw=before.read_bytes()
        self.view()
        self.assertEqual(before.read_bytes(),raw)

    def test_update_and_restore_summary_and_recall(self):
        g=self.g
        row=self.seed()
        self.change(row,"edit",{"约束":"保留源表","决定":"核对三列"})
        self.assertTrue(g.indexed_note(self.f,g.recover(self.f)))
        self.assertEqual(g.remember(self.f)["本会话记忆"]["决定"],"核对三列")
        self.assertEqual(g.note(self.f/"before-compact.json")["摘要"]["决定"],"核对三列")
        with self.assertRaises(ValueError):
            self.change(row,"delete")
        self.change(self.view("notes")["rows"][0],"delete")
        self.assertFalse(g.remember(self.f))
        self.assertFalse(g.lookup(self.f,self.s))
        self.change(self.view("trash")["rows"][0],"restore")
        self.assertEqual(g.remember(self.f)["本会话记忆"]["决定"],"核对三列")
        self.assertTrue(g.indexed_note(self.f,g.recover(self.f)))

    def test_failed_file_sync_rolls_back(self):
        g=self.g
        row=self.seed()
        with patch.object(g,"publish_view",side_effect=OSError):
            with self.assertRaises(OSError):
                self.change(row,"edit",{"决定":"变更失败"})
        self.assertTrue(g.indexed_note(self.f,g.recover(self.f)))
        self.assertEqual(self.view("notes")["rows"][0]["ver"],row["ver"])

    def test_global_edit_soft_delete_and_recover(self):
        self.habit()
        row=self.view("global")["rows"][0]
        self.change(row,"edit",{"已验证":"使用中文标题"})
        self.assertEqual(self.g.rank_prefs(self.f,"排版"),["使用中文标题"])
        row=self.view("global")["rows"][0]
        self.change(row,"delete")
        self.assertFalse(self.g.rank_prefs(self.f,"排版"))
        self.change(self.view("trash")["rows"][0],"restore")
        self.assertEqual(self.g.rank_prefs(self.f,"排版"),["使用中文标题"])

    def test_reject_cross_scope_stale_and_unconfirmed(self):
        self.card()
        row=self.view()["rows"][0]
        for override in (dict(scope="global"),dict(scope="../"),dict(confirmed=False)):
            with self.assertRaises(ValueError):
                self.change(row,"delete",**override)
        with self.assertRaises(ValueError):
            self.change(row,"edit",{"内容":"https://example.invalid","证据":""})
        self.change(row,"edit",{"内容":"筛选在上","证据":""})
        with self.assertRaises(ValueError):
            self.change(row,"delete")
        self.assertEqual(self.view(q="筛选在上")["total"],1)

    def test_merge_is_reviewed_same_scope_and_reversible(self):
        self.card("页面甲")
        self.card("页面乙","搜索在左。")
        self.card("页面丙","搜索在右")
        pair=self.view("dupes")["rows"]
        self.assertEqual(len(pair),2)
        with self.assertRaises(ValueError):
            self.change(pair[0],"merge",pair[0]["fields"],self.view(q="页面丙")["rows"][0])
        self.change(pair[0],"merge",pair[0]["fields"],pair[1])
        self.assertEqual(self.view("dupes")["total"],0)
        self.assertEqual(self.view()["total"],2)
        self.change(self.view("trash")["rows"][0],"restore")
        self.assertEqual(self.view()["total"],3)

    def test_precise_rule_bundle_keeps_aliases(self):
        g=self.g
        with g.library(self.f,self.s,True) as db:
            g.schema2(db)
            g.record_rule(db,dict(目标="导出面板",包="前端",规则="顶部筛选",验收="总数一致",依据="样例",入口="菜单",别名=["核对面板"]))
        row=self.view("ui")["rows"][0]
        self.assertEqual(len(row["fields"]),4)
        self.change(row,"edit",dict(row["fields"],规则="先核对筛选"))
        row=self.view(q="核对面板")["rows"][0]
        self.assertEqual(row["fields"]["规则"],"先核对筛选")
        self.change(row,"delete")
        self.assertEqual(self.view()["total"],0)
        self.change(self.view("trash")["rows"][0],"restore")
        with g.library(self.f,self.s) as db:
            self.assertEqual(g.rule_topics(db,"核对面板",[]),["导出面板"])
            self.assertEqual(g.rule_version(db,"导出面板"),g.rule_snapshot(db,"导出面板")[2])

    def test_launcher_and_global_skill_preserve_custom(self):
        g=self.g
        g.configure()
        launcher=runpy.run_path(str(ROOT/"installer/launch.py"))
        desktop=self.base/"Desktop"
        desktop.mkdir()
        # Calling the module directly skips the standalone launcher's UTF-8 setup.
        with redirect_stdout(StringIO()) as log:
            launcher["library_install"](g,desktop)
        self.assertIn("已核对全局",log.getvalue())
        self.assertIn("桌面入口已安装",log.getvalue())
        shortcut=next(desktop.iterdir())
        skill=self.home/"skills/context-guard/SKILL.md"
        self.assertIn(g.VERSION,skill.read_text(encoding="utf-8"))
        self.assertIn("center",shortcut.read_text(encoding="utf-8"))
        skill.write_bytes(b"custom")
        shortcut.write_bytes(b"existing")
        with redirect_stdout(StringIO()) as log:
            launcher["library_install"](g,desktop)
        self.assertIn("保留自定义",log.getvalue())
        self.assertIn("桌面存在同名文件",log.getvalue())
        self.assertEqual(skill.read_bytes(),b"custom")
        self.assertEqual(shortcut.read_bytes(),b"existing")

    def test_loopback_http(self):
        self.card()
        server,url=self.g.desk().server_for(self.api)
        origin,token=url.split("/#")
        with server:
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=4)
                c.request("GET","/")
                html=c.getresponse().read().decode()
                self.assertIn("全部项目",html)
                self.assertNotIn("订单页",html)
                for value,code in (("wrong",403),(token,200)):
                    c.request("POST","/list","{}",{"Content-Type":"application/json","Origin":origin,"X-Guard":value})
                    res=c.getresponse()
                    self.assertEqual(res.status,code)
                    obj=json.loads(res.read())
                    if code==200:
                        self.assertEqual(obj["total"],1)
                c.close()
            finally:
                server.shutdown()
                worker.join(3)
