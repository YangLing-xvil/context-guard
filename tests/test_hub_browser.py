"""Run a real offline browser against an isolated temporary library on Linux CI."""
from pathlib import Path
from unittest.mock import patch
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT=Path(__file__).resolve().parents[1]
CHROME=shutil.which("google-chrome") or shutil.which("chromium")
if sys.platform=="darwin":
    CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

SCRIPT=r"""
<script>
(async()=>{
 const wait=async(fn)=>{for(let i=0;i<200;i++){if(fn())return;await new Promise(r=>setTimeout(r,50))}throw Error('timeout')};
 const click=(parent,label)=>Array.from($(parent).querySelectorAll("button")).find(b=>b.textContent===label).click();
 const pane=k=>document.querySelector('[data-scope="'+k+'"]').click();
 const title=t=>$('details').querySelector('h2')?.textContent===t;
 let step=1;
 try{
 await wait(()=>document.querySelector('[data-scope="global"]'));
 if(document.body.scrollWidth>innerWidth+1)throw Error('overflow')
 pane("global");await wait(()=>$('title').textContent==="全局记忆")
 step++;$('new').click()
 const type=(name,v)=>$('form').elements.namedItem(name).value=v
 type('主题','演示偏好');type('内容','使用短标题');$('confirm').click()
 await wait(()=>title('习惯·演示偏好'))
 step++;click('details','编辑');type('已验证','中文标题');$('confirm').click()
 await wait(()=>$('details').textContent.includes('中文标题'))
 step++;click('details','删除');$('confirm').click()
 await wait(()=>$('page').textContent.endsWith('/ 0'));pane('trash')
 await wait(()=>title('习惯·演示偏好'));click('details','恢复');$('confirm').click()
 await wait(()=>$('page').textContent.endsWith('/ 0'))
 step++;pane('ui');await wait(()=>$('page').textContent.endsWith('/ 2'))
 $('q').value='界面甲';$('q').dispatchEvent(new Event('input'))
 await wait(()=>title('界面甲')&&$('page').textContent.endsWith('/ 1'))
 step++;pane('dupes');await wait(()=>$('page').textContent.endsWith('/ 2'))
 click('details','保留此条');$('list').children[1].click()
 click('details','合并到保留项');$('confirm').click()
 await wait(()=>$('page').textContent.endsWith('/ 0'))
 step++;$('projects').querySelector('button').click();await wait(()=>$('page').textContent.endsWith('/ 1'))
 await api('testResult',{step:0})
 }catch(e){await api('testResult',{step})}
})();
</script>"""


@unittest.skipUnless(CHROME and (sys.platform.startswith("linux") or os.getenv("CG_TEST_BROWSER")=="1"),
                     "Needs a local Chrome runner")
class Browser(unittest.TestCase):
    def test_browser_interactions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with patch.dict(os.environ,CODEX_HOME=str(root)):
                g=runpy.run_path(str(ROOT/"guard.py"))["engine"]()
            folder,_=g.directory("sample",True)
            with g.library(folder,g.project_id(),True) as db:
                g.schema2(db)
                for name in ("界面甲","界面乙"):
                    g.add_card(db,(name,"前端","已确认","先查表头",""))
            result=[]
            done=threading.Event()
            class Demo(g.hub().Hub):
                def call(self,action,data):
                    if action=="testResult":
                        result.append(data["step"])
                        done.set()
                        return {}
                    return super().call(action,data)
            app=Demo(g,folder)
            app.page=app.page.replace("</body>",SCRIPT+"</body>")
            server,url=g.desk().server_for(app)
            with server:
                worker=threading.Thread(target=server.serve_forever,daemon=True)
                worker.start()
                try:
                    with subprocess.Popen([CHROME,"--headless","--disable-background-networking",
                            "--no-first-run","--disable-sync","--window-size=1280,820",
                            "--user-data-dir="+str(root/"browser"),url],
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as proc:
                        try:
                            for _ in range(300):
                                if done.wait(.1) or proc.poll() is not None:
                                    break
                            self.assertEqual(result,[0],"Browser stage, 1–7")
                        finally:
                            proc.terminate()
                            try:
                                proc.wait(timeout=6)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                finally:
                    server.shutdown()
                    worker.join(3)
