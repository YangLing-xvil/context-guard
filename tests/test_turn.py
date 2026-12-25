"""Exercise the per-turn fallback without desktop events or shared state."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "guard.py"


class TurnTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home = self.base / "config"
        self.home.mkdir()
        for project in ("A", "B", "empty"):
            (self.base / project).mkdir()

    def call(self, mode, body, sid="first-thread", project="A", fail=False):
        env = dict(os.environ, CODEX_HOME=str(self.home), TMPDIR=str(self.base),
                   CODEX_THREAD_ID=sid, CODEX_SESSION_ID="", CONTEXT_GUARD_NO_UI="1")
        text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), mode],
            input=text, encoding="utf-8", capture_output=True, env=env,
            cwd=self.base/project, timeout=20)
        if fail:
            self.assertNotEqual(r.returncode, 0)
            self.assertNotIn(text, r.stdout + r.stderr)
            return
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_new_old_and_hook_agree(self):
        self.call("learn", dict(主题="习惯·展示", 经验="标明比较基准"))
        self.call("card", dict(目标="批次入库", 包="数据", 状态="已确认", 内容="每批单独核对"))
        self.call("save", dict(目标="清点", 下一步="核对仓位"))
        for sid in ("first-thread", "second-thread"):
            result = self.call("turn", "批次入库\n", sid)
            self.assertEqual(result["通用习惯"], ["标明比较基准"])
            self.assertEqual(result["相关记录"][0]["内容"], "每批单独核对")
            self.assertEqual("本会话记忆" in result, sid == "first-thread")
            ev = dict(session_id=sid, hook_event_name="UserPromptSubmit",
                      prompt="批次入库", cwd=str(self.base/"A"), turn_id="demo")
            msg = self.call("hook", ev, sid)["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(result, json.loads(msg.split("\n",1)[1]))
        self.assertNotIn("相关记录", self.call("turn", "继续"))

    def test_same_title_separate_projects(self):
        for name in ("A", "B"):
            self.call("card", dict(目标="核对日期",包="数据",状态="已确认",内容="选用日期"+name),project=name)
        self.call("save", dict(目标="测试摘要",决定="只属于甲项目"))
        for name in ("A", "B"):
            result=self.call("turn", "核对日期",project=name)
            self.assertEqual(result["相关记录"][0]["内容"],"选用日期"+name)
            self.assertEqual("本会话记忆" in result, name=="A")
        self.assertEqual(self.call("turn","核对日期",project="empty"),{})

    def test_no_id_or_consent_and_no_write(self):
        self.call("save",dict(目标="库存规则",决定="只查汇总"))
        self.call("learn",dict(主题="习惯·展示",经验="简洁"))
        def snapshot():
            return {p:p.read_bytes() for p in self.home.rglob("*") if p.is_file()}
        before=snapshot()
        for text in ("本轮不要读取任何记忆","临时对话","无痕","暂停"):
            self.assertEqual(self.call("turn",text),{})
        for text in ("多行\n输入","测试"*52,"https://example.org","/Users/demo/private"):
            self.call("turn",text,fail=True)
        result=self.call("turn","库存规则",sid="")
        self.assertNotIn("本会话记忆",result)
        self.assertEqual(result["通用习惯"],["简洁"])
        self.assertEqual(before,snapshot())

    def test_title_tie_and_pending(self):
        for name,body in (("仓储与费用","仓储费用需要单独复核"),("日常与复核","入库抽样")):
            self.call("card",dict(目标=name,包="数据",状态="已确认",内容=body))
        self.assertEqual(self.call("turn","仓储费用要不要复核")["相关记录"][0]["内容"],"仓储费用需要单独复核")
        self.call("card",dict(目标="旧版计划",包="数据",状态="待核实",内容="等待复核"))
        self.call("save",dict(目标="当前计划",下一步="清点"))
        self.assertNotIn("相关记录",self.call("turn","旧版计划"))
        parts=self.call("turn","仓储与费用和日常与复核")["分项检索"]
        self.assertEqual([r["本项目上次记录"]["目标"] for r in parts],['仓储与费用', '日常与复核'])
        self.assertTrue(all(r.get("相关记录") and "候选目标，先确认" not in r for r in parts))

    def sample_rule(self):
        return dict(目标="日结库存", 包="后端", 规则="按入库日扣除退货，缺数量时保留空值",
                    验收="入库8件退2件应得6件", 依据="2026-01-01 库存说明第3条",
                    入口="示例表的入库页", 别名=["盘点", "退回+件数"])

    def test_precision_on_resume_and_fresh(self):
        data = self.sample_rule()
        rev = self.call("rule", data)["版本"]
        self.call("save", dict(目标="准备报告", 下一步="核对汇总"))
        for sid in ("first-thread","new-thread"):
            q = "数据里退回的件数怎么算"
            r = self.call("turn", q, sid)
            self.assertEqual(r["规则版本"],rev)
            self.assertEqual("本会话记忆" in r,sid=="first-thread")
            self.assertEqual([x["内容"] for x in r["相关记录"]],
                [data["规则"],"验收示例｜"+data["验收"],"依据｜"+data["依据"],"入口｜"+data["入口"]])
            ev = dict(session_id=sid,hook_event_name="UserPromptSubmit",prompt=q,
                      cwd=str(self.base/"A"),turn_id="demo")
            msg = self.call("hook",ev,sid)["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(json.loads(msg.split("\n",1)[1]),r)
        self.assertEqual(self.call("turn","盘点",project="B"),{})
        self.assertEqual(self.call("turn","无痕盘点"),{})

    def test_precision_replacement(self):
        data = self.sample_rule()
        rev = self.call("rule",data)["版本"]
        self.assertFalse(self.call("rule",data)["已更改"])
        data.update(规则="改按出库日", 别名=["进销存"])
        self.call("rule",data,fail=True)
        new = self.call("rule",dict(data,版本=rev))["版本"]
        self.assertNotEqual(new,rev)
        self.call("rule",dict(data,版本=rev,验收="旧版"),fail=True)
        self.assertEqual(self.call("turn","盘点"),{})
        self.assertEqual(self.call("turn","进销存")["相关记录"][0]["内容"],"改按出库日")
        self.call("card",dict(目标=data["目标"],包="数据",状态="已确认",内容="另一个口径"))
        self.assertNotIn("相关记录", self.call("turn","进销存"))
        self.call("rule",dict(data,版本=new),fail=True)

    def test_precision_conflict(self):
        a = self.sample_rule()
        self.call("rule",a)
        self.call("rule",dict(a,目标="退货日期",别名=["盘点+日期","汇总表+日期"]))
        self.assertEqual(self.call("turn","日期如何盘点")["本项目上次记录"]["目标"],"退货日期")
        self.call("card",dict(目标="汇总表",包="数据",状态="已确认",内容="合计"))
        self.assertEqual(self.call("turn","汇总表的日期")["本项目上次记录"]["目标"],"退货日期")
        parts=self.call("turn","日结库存和退货日期")["分项检索"]
        self.assertEqual([r["本项目上次记录"]["目标"] for r in parts],['日结库存', '退货日期'])
        self.assertTrue(all(r.get("相关记录") and "候选目标，先确认" not in r for r in parts))

    def test_precision_invalid(self):
        for patch in [dict(别名=["验证码"]),dict(依据=""),dict(入口="甲"*100),
                      dict(验收="a\nb"),dict(规则="甲"*101),dict(版本="old")]:
            self.call("rule",dict(self.sample_rule(),**patch),fail=True)
        self.assertEqual(self.call("turn","日结库存"),{})

    def test_first_prompt_after_private_turn_uses_current_state(self):
        import hashlib
        def key(s):
            return hashlib.sha256(s.encode()).hexdigest()[:24]
        scope=key(os.path.normcase(str((self.base/"A").resolve())))
        sid="first-thread"
        owner=key(sid)
        self.call("save",dict(目标="版本核对",决定="先验收"))
        root=self.home/"context-guard/session-books"/scope
        root.mkdir(mode=0o700,parents=True)
        root.parent.chmod(0o700)
        doc=dict(scope=scope,session=owner,label="示例",chapters=[
            dict(fields={"目标":"查验安装文件","已有结果":"核对过来源"},refs=[2,3],dates=["2025-02-04"])])
        path=root/(owner+".json")
        path.write_text(json.dumps(doc))
        path.chmod(0o600)
        def submit(prompt,turn):
            return self.call("hook",dict(session_id=sid,hook_event_name="UserPromptSubmit",
                 prompt=prompt,cwd=str(self.base/"A"),turn_id=turn),sid)
        topic="查验安装文件"
        self.assertEqual(submit("无痕 "+topic,"private"),{})
        self.assertEqual(self.call("pulse",{"主题":topic},sid),{"skipped":"privacy"})
        self.assertNotIn("核对过来源",str(self.call("turn",topic,"second-thread")))
        self.assertIn("核对过来源",str(submit(topic,"resume")))
        self.assertEqual(submit("暂停记忆 "+topic,"pause-again"),{})

    def test_project_history_is_scoped_and_separate_from_rules(self):
        import hashlib
        def key(s):
            return hashlib.sha256(s.encode()).hexdigest()[:24]
        scope=key(os.path.normcase(str((self.base/"A").resolve())))
        owner=key("first-thread")
        self.call("save",dict(目标="库存核实",决定="先核对日期"))
        self.call("card",dict(目标="仓储日期",包="数据",状态="已确认",内容="以入库日为准"))
        folder=self.home/"context-guard/session-books"/scope
        folder.parent.mkdir(mode=0o700)
        folder.mkdir(mode=0o700)
        path=folder/(owner+".json")
        doc=dict(scope=scope,session=owner,label="仓库",chapters=[
            dict(fields={"目标":"仓储日期的显示和重置","更正":"标签统一使用八位日期"},refs=[2,3],dates=["2026-11-07"]),
            dict(fields={"目标":"跳过的第 42 项","例外":"没有合适样本"},refs=[4],dates=["2026-11-08"])])
        path.write_text(json.dumps(doc))
        path.chmod(0o600)
        name="同项目会话历史，仅供核对，以现行规则为准"
        query="仓储日期如何重置"
        for sid in ("first-thread","second-thread"):
            result=self.call("turn",query,sid)
            self.assertEqual(result[name][0]["要点"]["更正"],"标签统一使用八位日期")
            self.assertEqual(result["相关记录"][0]["内容"],"以入库日为准")
            self.assertEqual("本会话记忆" in result,sid=="first-thread")
            self.assertEqual(self.call("turn","请问第42项",sid)[name][0]["要点"]["例外"],"没有合适样本")
            self.assertNotIn(name,self.call("turn",query,sid,project="B"))
            for q in ("继续","无痕 "+query,"天气怎么样"):
                self.assertNotIn(name,self.call("turn",q,sid))
        doc["scope"]=key("other")
        path.write_text(json.dumps(doc))
        self.assertNotIn(name,self.call("turn",query))
        path.write_text("bad json")
        result=self.call("turn",query)
        self.assertNotIn(name,result)
        self.assertEqual(result["相关记录"][0]["内容"],"以入库日为准")

    def test_specific_history_beats_partial_titles(self):
        import hashlib
        def key(s):
            return hashlib.sha256(s.encode()).hexdigest()[:24]
        scope=key(os.path.normcase(str((self.base/"A").resolve())))
        owner=key("first-thread")
        self.call("save",dict(目标="库房盘点",决定="先核对标签"))
        for title,body in (("库房统计的颜色","数量不足时标红"),("货架图例配色","字体用深色"),
                           ("出库表重置","清空备注"),("入库表批号查找","使用条码")):
            self.call("card",dict(目标=title,包="数据",状态="已确认",内容=body))
        folder=self.home/"context-guard/session-books"/scope
        folder.mkdir(mode=0o700,parents=True)
        folder.parent.chmod(0o700)
        path=folder/(owner+".json")
        fields=[dict(目标="库房统计合格率",当前做法="合格件数除以抽查件数"),
                dict(目标="设备布置",相关文件="货架图例.svg"),
                dict(目标="出库表的批号查找",当前做法="扫描标签")]
        path.write_text(json.dumps(dict(scope=scope,session=owner,label="仓库",chapters=[
            dict(fields=f,refs=[i],dates=["2026-01-01"]) for i,f in enumerate(fields,1)])))
        path.chmod(0o600)
        for sid in ("first-thread","new-thread",""):
            for i,q in enumerate(("库房统计合格率怎么算","查一下货架图例.svg","出库表批号怎么查找")):
                r=self.call("turn",q,sid)
                self.assertEqual(r["检索依据"]["主题"],fields[i]["目标"])
                self.assertNotIn("相关记录",r)
                self.assertNotIn("候选目标，先确认",r)
                self.assertEqual("本会话记忆" in r,sid=="first-thread")
        missing=self.call("turn","库房统计损耗率公式")
        self.assertNotIn("相关记录",missing)
        self.assertNotIn("检索依据",missing)
        self.assertIn("相关记录",self.call("turn","出库表重置"))
        self.assertNotIn("检索依据",self.call("turn","无痕 货架图例.svg"))
        self.assertNotIn("检索依据",self.call("turn","查一下货架图例.svg",project="B"))

    def test_independent_questions_and_missing_measure(self):
        import hashlib
        def key(s):
            return hashlib.sha256(s.encode()).hexdigest()[:24]
        scope=key(os.path.normcase(str((self.base/"A").resolve())))
        owner=key("first-thread")
        self.call("save",dict(目标="整理清单",决定="先看库存"))
        self.call("learn",dict(主题="习惯·格式",经验="先列结论"))
        self.call("rule",self.sample_rule())
        self.call("rule",dict(self.sample_rule(),目标="仓库报告",规则="每周核对库存",别名=["清点汇总"]))
        folder=self.home/"context-guard/session-books"/scope
        folder.mkdir(mode=0o700,parents=True)
        folder.parent.chmod(0o700)
        path=folder/(owner+".json")
        path.write_text(json.dumps(dict(scope=scope,session=owner,label="库房",chapters=[
            dict(fields=dict(目标="首次校正标签",当前做法="统一纸张尺寸"),dates=["2026-02-01"],refs=[2]),
            dict(fields=dict(目标="整套系统的仓库报告",当前做法="按货架统计数量"),dates=["2026-03-01"],refs=[4])])))
        path.chmod(0o600)
        history="同项目会话历史，仅供核对，以现行规则为准"
        q="整套系统最开始修复的文件是什么？仓库报告的平均装卸时长怎么算？日结库存、仓库报告"
        for sid in ("first-thread","other-thread"):
            result=self.call("turn",q,sid)
            self.assertEqual("本会话记忆" in result,sid=="first-thread")
            self.assertEqual(result["通用习惯"],["先列结论"])
            rows=result["分项检索"]
            self.assertEqual([x["序号"] for x in rows],[1,2,3,4])
            self.assertEqual(rows[0][history][0]["要点"]["目标"],"首次校正标签")
            self.assertIn("未找到",rows[1]["检索状态"])
            self.assertNotIn(history,rows[1])
            self.assertNotIn("相关记录",rows[1])
            self.assertEqual([x["本项目上次记录"]["目标"] for x in rows[2:]],["日结库存","仓库报告"])
            self.assertNotIn("候选目标，先确认",result)
            self.assertEqual(self.call("turn","无痕 "+q,sid),{})
        result=self.call("turn","日结库存；仓库报告；日结库存；仓库报告；日结库存；仓库报告")
        self.assertEqual(len(result["分项检索"]),5)
        self.assertIn("提示",result)
        # One ambiguous alias is still one unresolved question.
        self.call("rule",dict(self.sample_rule(),目标="出货单核对",别名=["盘点"]))
        conflict=self.call("turn","盘点")
        self.assertEqual(set(conflict["候选目标，先确认"]),{"出货单核对","日结库存"})
        self.assertNotIn("相关记录",conflict)

    def test_whole_alias_and_short_identifier_on_resume(self):
        self.call("save",dict(目标="库房清点",决定="核对标签"))
        self.call("rule",dict(self.sample_rule(),目标="货箱入库",别名=["入库流程"]))
        self.call("rule",dict(self.sample_rule(),目标="货箱出库",别名=["出库流程"]))
        self.call("rule",dict(self.sample_rule(),目标="货箱对照",别名=["入库流程和出库流程有什么区别","第7项","A列"]))
        for sid in ("first-thread","new-thread"):
            for q in ("入库流程和出库流程有什么区别？","第7项","A列"):
                r=self.call("turn",q,sid)
                self.assertEqual(r.get("匹配的项目主题") or r["本项目上次记录"]["目标"],"货箱对照")
                self.assertNotIn("分项检索",r)
            self.assertEqual(len(self.call("turn","入库流程、出库流程",sid)["分项检索"]),2)

    def test_progress_requires_progress_question(self):
        self.call("save",dict(目标="库存核实",下一步="核对数量"))
        self.assertIn("核对数量",str(self.call("turn","现在进度怎么样？","second-thread")))
        self.assertNotIn("核对数量",str(self.call("turn","今天天气怎么样","second-thread")))

    def test_followup_is_scoped_and_expires_after_topic_change(self):
        self.call("rule",self.sample_rule())
        for mode in ("pulse","hook"):
            def ask(q,sid):
                if mode=="pulse":
                    return self.call(mode,{"主题":q},sid).get("memory",{})
                result=self.call(mode,dict(session_id=sid,hook_event_name="UserPromptSubmit",
                           prompt=q,cwd=str(self.base/"A"),turn_id="sample"),sid)
                ctx=result.get("hookSpecificOutput",{}).get("additionalContext","")
                return json.loads(ctx.split("\n",1)[1]) if ctx else {}
            sid="sample-"+mode
            self.assertIn("规则版本",ask("日结库存",sid))
            self.assertNotIn("规则版本",ask("刚才那个呢","different-"+mode))
            self.assertIn("指代依据",ask("刚才那个呢",sid))
            ask("天气怎么样",sid)
            self.assertNotIn("指代依据",ask("刚才那个呢",sid))

    def test_ranked_data_not_taken_as_topic(self):
        self.call("rule",self.sample_rule())
        self.call("rule",dict(self.sample_rule(),目标="文档访问统计",别名=["访问排行"]))
        sid="list-example"
        q="访问排行\n"+"\n".join(f"{i}. 日结库存 {i}次" for i in range(1,12))+"\n按什么统计？"
        event=dict(session_id=sid,hook_event_name="UserPromptSubmit",cwd=str(self.base/"A"),
                   prompt=q,turn_id="sample")
        result=self.call("hook",event,sid)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("文档访问统计",result)
        self.assertNotIn("日结库存",result)

    def test_dated_formula_is_qualified_only_with_unique_same_project_rule(self):
        field="按日期适用的规则，不能直接套用通用公式"
        base=dict(self.sample_rule(),目标="仓储费清单",规则="入库费率＝总金额的5%。",别名=["核算仓储"])
        later=dict(self.sample_rule(),目标="指定仓库入库费率",规则="2026年11月1日起按2%计算。",别名=["指定仓库"])
        self.call("rule",base)
        self.call("rule",later,project="B")
        self.assertNotIn(field,self.call("turn","仓储费清单"))
        self.call("rule",later)
        self.call("save",dict(目标="核对仓储进度",已验证="数量相符"))
        for sid in ("first-thread","second-thread"):
            self.assertEqual(self.call("turn","仓储费清单",sid)[field]["规则"],later["规则"])
        self.call("rule",dict(later,目标="其他仓库入库费率",别名=["其他仓库"]))
        self.assertNotIn(field,self.call("turn","仓储费清单"))
