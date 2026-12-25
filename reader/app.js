(()=>{
'use strict'
const $=id=>document.getElementById(id),token=location.hash.slice(1)||sessionStorage.getItem('access')
if(token)sessionStorage.setItem('access',token)
history.replaceState(null,'',location.pathname)
const strokes={
 home:'M3 10 12 3l9 7v11H3z M9 21v-8h6v8',folder:'M3 5h7l2 3h9v12H3z M3 10h18',
 globe:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M2 12h20M12 2c-6 6-6 14 0 20 6-6 6-14 0-20',
 notes:'M4 3h16v14H9l-5 4z M8 8h8 M8 12h5',layout:'M3 4h18v16H3z M3 9h18M9 9v11',
 star:'M12 3l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z',
 check:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v6 M12 16v.2',
 dupes:'M4 5h4c3 0 4 7 8 7h5m-4-4 4 4-4 4 M4 19h4c3 0 4-7 8-7',
 trash:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
 arrow:'m9 6 6 6-6 6',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l4 2',
 disk:'M3 4h18v13H3z M8 21h8m-4-4v4',layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5M2 17l10 5 10-5',
 map:'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16',
 image:'M3 4h18v16H3z M3 17l6-6 5 5 3-3 4 4 M15 8h1',
 chart:'M4 20V10h4v10z M10 20V4h4v16z M16 20v-7h4v7z',
 workflow:'M3 3h7v6H3z M14 15h7v6h-7z M6 9v9h8 M10 6h8v9',
 wallet:'M4 6l13-3v4H4v14h17V7h-4 M21 12h-7v5h7 M16 14.5h1',
 user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
 film:'M2 5h14v14H2z M16 10l6-4v12l-6-4',
 refresh:'M20 5v6h-6 M20 11a8 8 0 1 0-1 6'
}
const palette=[['#4260de','#e9efff'],['#16836f','#dbf4ed'],['#9061bd','#f2e9fc'],['#b56c16','#fff1d6'],['#c25474','#fdeaf0'],['#1582a0','#e3f6fb']]
function icon(n,size=18,color='currentColor'){
 const x=document.createElementNS('http://www.w3.org/2000/svg','svg'),p=document.createElementNS(x.namespaceURI,'path')
 for(const [a,v] of Object.entries({width:size,height:size,viewBox:'0 0 24 24',fill:'none',stroke:color,'stroke-width':1.8,'stroke-linejoin':'round','stroke-linecap':'round','aria-hidden':true}))x.setAttribute(a,v)
 p.setAttribute('d',strokes[n]||strokes.folder);x.append(p);return x}
const el=(tag,text='',cls='')=>{let n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;return n}
function wrap(cls,...parts){let d=el('div','',cls);d.append(...parts);return d}
function btn(name,click,cls=''){let b=el('button',name,cls);b.type='button';b.onclick=()=>Promise.resolve(click()).catch(error);return b}
function bytes(n){return n>=1048576?(n/1048576).toFixed(2)+' MB':n>=1024?+(n/1024).toFixed(1)+' KB':n+' B'}
function when(t){if(!t)return '';return new Date(t).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})}
function opt(list,fn){let s=el('select');s.setAttribute('aria-label','筛选或排序');for(const [v,t] of list)s.append(new Option(t,v));s.onchange=()=>fn(s.value);return s}
let toast,seq=0
function say(t){clearTimeout(toast);$('toast').textContent=t;$('toast').hidden=false;toast=setTimeout(()=>{$('toast').hidden=true},3300)}
function error(e){$('warning').textContent=e.message||'暂时无法读取，请重新打开本地数据空间。'}
async function api(path,data={}){
 let res
 try{res=await fetch('/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Guard':token},body:JSON.stringify(data)})}
 catch{throw Error('连接已断开。请重新打开「Reader」。')}
 if(res.status===403)throw Error('本地入口已失效，请重新双击启动文件。')
 let out=await res.json();if(!res.ok)throw Error(out.error||'无法保存，请刷新后重试。');return out}
const sections={
 manuals:['项目手册','folder','按项目查阅操作、图稿和进度。'],
 sources:['主题原文','notes','以下记录属于同一篇主题。'],
 done:['已完成','layers','只列有完成依据的事项。一个主题中其他未完成的部分仍会单独列出。'],
 home:['空间概览','home',''],all:['主题知识库','folder','同一件事的规则、进度与结果合在一起。点击主题即可阅读整篇。'],
 global:['全局记忆','globe','这些习惯和经验供各项目参考。具体项目的设计和业务要求仍单独保存。'],
 ui:['UI 与前端','layout','各个项目的页面布局、按钮、弹窗、抽屉和交互。'],
 sessions:['项目与会话','notes',''],
 notes:['会话摘要','notes','按目标保留的进度和下一步。一段对话可以有多个目标。'],
 stars:['我的收藏','star','收藏只用于快速找到资料，不改变自动读取规则。'],
 review:['待核对','check','这里列出每个项目还没做完的部分。核对后填写实际结果，仍可重新打开。'],
 dupes:['重复内容','dupes','在同一个库内比较相同类型和内容。先选要保留的一条，再选另一条核对。'],
 expired:['已过期','clock','这些条目已停用，不再用于日常回读。'],
 trash:['回收站','trash','删除或合并移出的内容可在这里恢复。'],
 storage:['本机存储','disk','统计当前记忆库和最近写入的文件大小。旧备份、程序、附件、聊天原文和独立备注不计入。'],
 search:['搜索结果','search','在全局记忆和所有项目的有效内容里查找，支持用空格分隔多个词。']}
let data,projects,byId,scope='manuals',kind='',filter='',sort='count',selected='',start=0,keeper=null,busy=false,saveFn,refreshId=0,prevScope='manuals'
const refs=r=>({id:r.id,ver:r.ver})
function subset(key){
 return data.rows.filter(r=>{
 if(key==='expired')return r.stage==='已过期'
 if(key==='trash')return r.stage==='回收站'
 if(!r.active)return false
 switch(key){case 'sources':return r.book===bookId;case 'global':return r.scope==='global';case 'all':return r.scope!=='global';case 'ui':return r.ui
 case 'notes':return r.kind==='会话摘要';case 'stars':return r.personal.star;case 'review':return !!r.why
 case 'dupes':return r.duplicate;case 'search':return filter.toLowerCase().split(/\s+/).every(t=>r.search.includes(t))
 default:return r.scope===key}})}
let libraryScope='', listOnly=false
const phone=()=>matchMedia('(max-width:740px)').matches
function changePane(showList){
 const pane=$('body').querySelector('.workspace')
 if(!pane)return
 listOnly=showList
 pane.classList.toggle('isList',showList)
 if(phone()){
  const target=showList?$('list'):$('details')
  target.focus({preventScroll:true})
  if(showList)positionList(target)
 }
}
function paneFilter(items,value,fn,label){
 const menu=opt(items,fn)
 menu.value=value;menu.setAttribute('aria-label',label)
 return menu
}
function projectFilter(rows,onchange){
 const values=new Map(rows.map(x=>[x.scope,byId[x.scope].name]))
 if(!values.has(libraryScope))libraryScope=''
 if(values.size<2)return null
 return paneFilter([['','所有项目'],...values],libraryScope,v=>{libraryScope=v;onchange()},'按项目筛选')
}
function workspace(name,count,list,reader,menus=[],actions=[],foot=null,showList=false){
 const head=wrap('paneHead',wrap('paneName',el('h1',name),el('small',count)))
 const filters=menus.filter(Boolean)
 if(filters.length)head.append(wrap('paneFilters',...filters))
 if(actions.length===1)head.append(actions[0])
 else if(actions.length){
  const menu=fold('项目管理',wrap('manage',...actions));menu.className='projectMenu'
  head.append(menu)
 }
 const rail=wrap('left',head,list)
 if(foot)rail.append(foot)
 const back=btn('返回'+name,()=>changePane(true),'mobileList')
 back.prepend(el('span','‹'))
 const stage=wrap('paneStage',back,reader)
 list.tabIndex=-1;reader.tabIndex=-1
 list.setAttribute('aria-label',name+'列表')
 reader.setAttribute('aria-label','详细内容')
 const content=wrap('workspace readingDesk',rail,stage)
 $('body').classList.add('subView')
 $('body').replaceChildren(content)
 content.classList.toggle('isList',showList)
 listOnly=showList
}
function emptyReader(message,hint,action){
 const node=wrap('blankReader',icon('folder',30),el('h2',message),el('p',hint))
 if(action)node.append(action)
 $('details').replaceChildren(node)
}
function richValue(text){
 const node=el('span','','excerpt')
 const words=filter.trim().split(/\s+/).filter(Boolean)
 const keys=words.filter(w=>text.toLowerCase().includes(w.toLowerCase())).sort((a,b)=>b.length-a.length)
 if(!keys.length){node.textContent=text;return node}
 const pos=text.toLowerCase().indexOf(keys[0].toLowerCase())
 const start=Math.max(0,pos-13),clip=(start?'…':'')+text.slice(start)
 const escaped=keys.map(k=>k.replace(/[.*+?^$(){}|[\]\\]/g,'\\$&'))
 for(const [i,v] of clip.split(new RegExp('('+escaped.join('|')+')','ig')).entries())
  node.append(i%2?el('mark',v):v)
 return node
}
function resultPreview(b){
 const sources=[...(b.walk?.rows||[]).map(([k,v])=>k+' · '+v),...partsOf(b).map(({x})=>x.title+' · '+x.body),
  ...b.ids.flatMap(i=>rowMap[i].facts.map(([k,v])=>v)),...b.arch.flatMap(({x})=>x.parts.map(([k,v])=>'历史 · '+v))]
 const num=manualNumber(),drawing=num&&designItems(b).find(({x})=>x.id==='d'+Number(num))
 if(drawing)return el('span','第 '+Number(num)+' 项 · '+drawing.x.title,'excerpt')
 let best=(b.focus||b.question||b.name).replace(/[【】]/g,''),score=0
 for(const s of sources){
  const n=textScore(s)
  if(n>score){score=n;best=s}
 }
 return richValue(best)
}
function readerTitle(box,heading,where,meta=''){
 const line=wrap('readerPath',where)
 if(meta)line.append(el('small',meta))
 box.append(line,el('h2',heading))
}
function fieldSheet(pairs){
 const sheet=el('dl','','fieldSheet')
 for(const [k,v] of pairs){
  if(!v)continue
  const tone=/待核|未核|待确认|错误|不适用|例外|风险|限制|尚未/.test(k)?'cautionText':
   /已经核实|已验证|验证结果|核实结果|已核实|完成结果/.test(k)?'okText':/更正|决定|做法|规则/.test(k)?'decidedText':''
  sheet.append(el('dt',k,tone),readable('dd',v))
 }
 return sheet
}
function jumpMenu(items,label){
 const select=paneFilter([['',label],...items.map(([name],i)=>[String(i),name])],'',v=>{
   if(v==='')return
   const target=items[Number(v)][1]
   if(target.tagName==='DETAILS')target.open=true
   target.scrollIntoView({block:'start'})
   target.tabIndex=-1;target.focus({preventScroll:true});select.value=''
 },label)
 select.className='jumpMenu'
 return select
}
function directory(view,box){
 const labels={guide:'本章定位',source:'按记录查找',history:'按主题查找',progress:'按事项查找',design:'按图稿查找'}
 const rows=[]
 for(const node of box.querySelectorAll('.guidePart,.job,.sourceRow,.past,.instruction,.drawingDetail,.logDetail')){
  const title=node.querySelector('h3,h4,summary,b')?.textContent
  if(title)rows.push([node.classList.contains('guidePart')?title:'　'+title,node])
 }
 if(rows.length>1)box.querySelector('.readerPath').append(jumpMenu(rows,labels[view]))
}
function positionList(list){
 const item=list.querySelector('.active')
 if(!item||!list.clientHeight)return
 const start=item.getBoundingClientRect().top-list.getBoundingClientRect().top
 if(start<0||start+item.offsetHeight>list.clientHeight)list.scrollTop+=start-list.clientHeight/3
}

function findOnPage(box,label){
 const q=el('input');q.type='search';q.placeholder=label;q.setAttribute('aria-label',label)
 const total=el('small');total.setAttribute('role','status')
 const bar=el('div')
 bar.setAttribute('role','search')
 bar.setAttribute('aria-label','在当前章节中查找')
 bar.append(q,total)
 const entries=[...box.children].filter(n=>n.classList.contains('docJob')||n.classList.contains('indexLine'))
 if(!entries.length)return
 const rows=entries.map(n=>({n,value:plain(n.textContent),number:n.classList.contains('indexLine')?Number(n.firstChild.textContent):0}))
 const groups=[]
 for(const n of [...box.children]){
  if(n.classList.contains('line')||n.classList.contains('sectionTitle'))groups.push({n,members:[]})
  if(groups.length&&entries.includes(n))groups.at(-1).members.push(n)
 }
 const empty=el('p','没有匹配的条目。请修改或清空关键词。','empty')
 box.firstChild.after(bar,empty)
 function apply(){
  const query=q.value.trim(),terms=query.split(/\s+/).map(plain)
  const id=manualSection==='drawings'&&plain(query).match(/^(?:第|#|设计|图稿)?(\d{1,3})(?:项|号|图)?$/)
  let count=0
  for(const {n,value,number} of rows){
   n.hidden=id?number!==Number(id[1]):!terms.every(w=>value.includes(w))
   if(!n.hidden)count++
  }
  for(const {n,members} of groups)n.hidden=!!query&&members.length>0&&members.every(x=>x.hidden)
  total.textContent=query?count+' / '+rows.length+' 条':rows.length+' 条'
  empty.hidden=count>0
 }
 q.oninput=apply
 apply()
}

function go(k,cat='',target='',view=''){scope=k;libraryScope='';listOnly=!target;bookId=target;mode=view;kind=cat;selected='';start=0;keeper=null;filter='';$('search').value='';$('frame').classList.remove('open');render()}
function title(k){return sections[k]?.[0]||byId[k]?.name||'项目'}
function nav(){
 $('projects').hidden=$('projectCount').parentElement.hidden=scope==='manuals'
 $('nav').replaceChildren();$('projects').replaceChildren();$('projectCount').textContent=projects.length
 for(const k of ['manuals','all','review','done','sessions','global','ui','stars','notes','home','dupes','expired','trash','storage']){
  let b=btn('',()=>{if(k==='manuals')manualSection='auto';go(k)},k===scope?'active':'');b.dataset.scope=k;b.append(icon(sections[k][1]),el('span',title(k)))
  if(!['home','storage'].includes(k))b.append(el('small',howMany(k)))
  if(k==='home')$('nav').append(el('div','管理','navtitle'))
  $('nav').append(b)}
 for(const [i,p] of projects.entries()){
  let b=btn('',()=>manualHome(p.id),scope===p.id?'active':'');b.title=p.name;b.dataset.scope=p.id
  b.append(icon(p.icon,17,palette[i%6][0]),el('span',p.name),el('small',p.topics+' 篇'));$('projects').append(b)}
 $('sidefooter').replaceChildren(icon('disk',17),el('span','仅本机 · '+bytes(totalBytes())))}
function totalBytes(){return data.projects.reduce((n,p)=>n+p.bytes,0)}
function top(k,subtitle,...actions){
 let h=el('h1',title(k)),name=wrap('',h,el('p',subtitle))
 return wrap('top',name,wrap('buttons',...actions))}
function metrics(){
 let box=wrap('metrics')
 for(const [k,name,value,desc] of [['all','主题知识库',data.books.length+' 篇','按事情查看完整来龙去脉'],['review','未完成 · 待核对',howMany('review')+' 项','看还有哪些问题需要处理'],['done','已完成',howMany('done')+' 项','查看已完成的部分和验证依据'],['global','全局记忆',subset('global').length+' 条','跨项目共用的习惯和经验']]){
  let b=btn('',()=>go(k));b.append(wrap('metriclabel',icon(sections[k][1],18,k==='review'?'#b76c19':'#3d59ce'),name),el('strong',value),el('small',desc));box.append(b)}
 return box}
function storage(){
 let st=wrap('storage'),bar=wrap('bar'),legend=wrap('legends'),total=totalBytes()
 st.append(wrap('line',wrap('row',el('h3','记忆库占用'),el('strong',bytes(total))),scope==='home'?btn('查看存储位置',()=>go('storage'),'flat'):el('small','本机文件大小')))
 let sorted=[...projects].sort((a,b)=>b.bytes-a.bytes)
 let buckets=[...sorted.slice(0,3),{id:'storage',name:'其他项目',bytes:sorted.slice(3).reduce((v,p)=>v+p.bytes,0)},byId.global].filter(Boolean)
 buckets.forEach((p,i)=>{if(!p.bytes)return
  let color=['#4762db','#36aa95','#a385d7','#9bb4d8','#edb047'][i],slice=el('i')
  slice.style.flexGrow=p.bytes;slice.style.background=color;slice.title=p.name+' '+bytes(p.bytes);bar.append(slice)
  let dot=el('span','','dot');dot.style.background=color
  let b=btn('',()=>go(p.id));b.append(dot,p.name,el('b',bytes(p.bytes)));legend.append(b)})
 st.append(bar,legend);return st}
function overview(){
 const here=scope==='storage'
 let heading=top(scope,here?sections.storage[2]:'先选项目，再看整篇说明。已完成和待核对按事项统计，同一个项目可以同时有两种进度。',el('span','本机私有','live'))
 let choices=opt([['count','按内容数量'],['bytes','按占用空间'],['latest','按最近更新'],['review','按待核对数量']],v=>{sort=v;overview()});choices.value=sort
 let head=wrap('sectionhead',el('h2',here?'各资料库的位置':'我的项目'),choices)
 let table=wrap('projectTable'),labels=['项目与用途','主题','已完成','待核对','占用空间','']
 table.append(wrap('projectRow',...labels.map(t=>el('span',t))))
 let list=[...(here?data.projects:projects)].sort((a,b)=>sort==='latest'?b.latest.localeCompare(a.latest):b[sort]-a[sort])
 for(const p of list){
  let b=btn('',()=>here?locationInfo(p):go(p.id),'projectRow')
  let [c,bg]=palette[Math.max(0,projects.indexOf(p))%6]
  let ic=el('div','','icon');ic.style.background=bg;ic.append(icon(p.icon,21,c))
  const desc=p.desc||data.rows.find(r=>r.scope===p.id)?.heading||'还没有保存记录'
  let text=wrap('trim',el('b',p.name,'trim'),el('small',desc,'trim'));text.title=desc
  b.append(wrap('identity',ic,text),el('span',p.topics+' 篇'),el('span',p.finished?p.finished+' 项':'—'),el('span',p.review?p.review+' 项':'—'),el('span',bytes(p.bytes)),icon('arrow',16,'#8591a8'))
  table.append(b)}
 const body=$('body');body.replaceChildren(heading)
 if(!here)body.append(metrics())
 body.append(storage(),head,table,el('p',here?'点击项目可查看文件夹位置。多个项目可以共用一个文件夹，无需打开或修改数据库文件。':'仅确认了做法的规则保留在主题内。没有完成依据时，已完成一栏显示横线。','info'))
}
function category(r){return r.kind==='会话摘要'?'会话摘要':r.pack==='前端'?'界面设计':r.pack==='后端'?'后台处理':r.pack==='执行命令'?'运行步骤':r.pack==='云服务'?'云端配置':r.pack==='数据'?'数据规则':r.kind}
function fieldLabel(k,r){return r.scope==='global'&&k==='已验证'?'记忆内容':({规则:'以后怎么做',决定:'已决定的做法',约束:'要遵守的限制',验收:'怎么检查',入口:'位置及出处',已验证:'已核实的结果',待核实:'待确认的事项'})[k]||k}
let bookId='',mode='',bookMap={},rowMap={},trail=null
const matchTopic=b=>weight(b)>0
const byBook=k=>data.books.filter(b=>k==='search'?matchTopic(b):k==='all'||(k==='review'?b.open.length:k==='done'?b.done.length:k==='ui'?b.ids.some(i=>rowMap[i].ui):b.scope===k))
function howMany(k){
 if(k==='manuals')return projects.filter(p=>inProject(p.id).length).length+' 本'
 if(k==='sessions')return data.sessions.length
 if(k==='review'||k==='done')return data.books.reduce((n,b)=>n+(k==='review'?b.open:b.done).length,0)
 if(['all','ui','global'].includes(k))return byBook(k).length+' 篇'
 return subset(k).length}
function enterBook(k){
 const b=bookMap[k]
 if(!b)return
 go(b.scope,'',k)}
function sourceOf(r){
 trail={scope,mode,bookId,filter,readingView,libraryScope,scroll:$('details').scrollTop}
 scope='sources';libraryScope='';listOnly=false;kind='';start=0;selected=r.id;render()}
function backBook(){
 if(!trail)return go('all')
 let back=trail
 jumpView=back.readingView;requestAnimationFrame(()=>{if($('details'))$('details').scrollTop=back.scroll})
 scope=back.scope;kind='';mode=back.mode;bookId=back.bookId;filter=back.filter;libraryScope=back.libraryScope
 selected='';start=0;listOnly=false;$('search').value=filter;render()}
function statusMark(r){
 const closing=!!r.why
 popup(closing?'标记这项已完成':'加入未完成清单',[r.why||r.heading,'只更新本地管理页的进度。原记录和自动读取的规则保持不变。'],closing?'保存完成结果':'加入待核对',async f=>{
  if(!f.text.trim())throw Error(closing?'请填写这次实际核对的结果。':'请填写还有什么要处理。')
  await mark(r,closing?'finish':'check',f.text.trim())})
 field('text',closing?'实际完成了什么，怎么确认的？':'还需要做什么？','',200).focus()}
function pill(t,c){return el('span',t,'pill '+c)}
function badges(b){
 let line=wrap('badges')
 if(b.open.length)line.append(pill('待核对 '+b.open.length,'amber'))
 if(b.done.length)line.append(pill('已完成 '+b.done.length,'green'))
 if(!b.done.length&&!b.open.length)line.append(pill(b.scope==='global'?'全局习惯':b.ids.every(i=>rowMap[i].kind==='会话摘要')?'进度记录':'已确认规则','indigo'))
 return line}
let archiveId='',archiveScope='',chapterTitle=''
function visitSession(tab,title=''){
 archiveId=tab.key;archiveScope=tab.scope;chapterTitle=title;go('sessions','',tab.key)}
function sessionPage(){
 let opts=[['','所有项目'],...new Map(data.sessions.map(t=>[t.scope,t.project])).entries()]
 if(!opts.some(([k])=>k===archiveScope))archiveScope=''
 let picker=opt(opts,k=>{archiveScope=k;chapterTitle='';archiveId='';sessionPage()})
 picker.value=archiveScope;picker.setAttribute('aria-label','按项目选择会话')
 let tabs=data.sessions.filter(t=>!archiveScope||t.scope===archiveScope)
 let list=wrap(''),right=el('section');list.id='list';right.id='details'
 workspace('项目与会话',tabs.length+' 份',list,right,[picker],[],null,listOnly&&!!tabs.length)
 if(!tabs.length){right.append(el('p','还没有可查看的会话。','empty'));return}
 for(const tab of tabs){
  let b=btn('',()=>{chapterTitle='';read(tab);changePane(false)})
  b.dataset.key=tab.key
  b.append(el('div',tab.project,'listMeta'),el('strong',tab.sections.length?tab.label:rowMap[tab.notes[0]].heading),
           el('span',tab.sections.length?tab.sections.length+' 个主题 · '+tab.span:tab.notes.length+' 条摘要 · 暂无原文索引','excerpt'))
  b.title=tab.project+' · '+tab.key.split('.')[1].slice(0,7)
  list.append(b)}
 function read(tab){
  archiveId=tab.key
  for(const node of list.children)node.classList.toggle('active',node.dataset.key===tab.key)
  let box=wrap('content reader article sessionReader')
  right.replaceChildren(box);right.scrollTop=0
  readerTitle(box,tab.sections.length?tab.label:rowMap[tab.notes[0]].heading,el('span',tab.project),'会话 '+tab.key.split('.')[1].slice(0,7))
  for(const other of data.sessions)if(other.scope!==tab.scope&&other.key.split('.')[1]===tab.key.split('.')[1])
   box.append(btn('同一会话 · '+other.project+' ›',()=>visitSession(other),'flat'))
  if(tab.sections.length){
   const pending=tab.sections.filter(x=>x.pending)
   if(pending.length)box.append(el('p',pending.length+' 个主题已保存在工作区，待同步到本机正式知识库。','info'))
   const days=Object.keys(tab.dates).sort()
   box.append(wrap('historyRange',el('span',tab.span),el('span',days.length+' 个日期'),el('span',tab.sections.length+' 个历史主题')))
   let toolbar=wrap('buttons'),select=opt([['','全部日期'],...days.map(d=>[d,d])],day=>{chapterTitle='';draw()})
   select.setAttribute('aria-label','按历史日期筛选')
   let q=el('input');q.type='search';q.placeholder='在本会话查找做法和更正';q.setAttribute('aria-label',q.placeholder)
   q.oninput=()=>{chapterTitle='';draw()}
   toolbar.className='sessionTools'
   const expand=btn('展开全部',()=>{
    const all=Array.from(body.querySelectorAll('details.chapter'))
    const open=all.some(d=>!d.open)
    all.forEach(d=>d.open=open)
    expand.textContent=open?'收起全部':'展开全部'
   })
   toolbar.append(q,select,expand)
   const body=wrap('chapters')
   box.append(toolbar,body)
   const choices=x=>x.title.endsWith('的选型依据')&&bookMap[x.book]?bookMap[x.book].ids.map(i=>rowMap[i]).filter(r=>r.active&&/^界面\d/.test(r.title)):[]
   function draw(){
    let day=select.value
    const filtered=tab.sections.filter(x=>(!day||x.dates.includes(day))&&q.value.trim().toLowerCase().split(/\s+/).every(t=>[x.title,...x.parts.flat(),...choices(x).map(r=>r.heading+' '+r.summary)].join(' ').toLowerCase().includes(t)))
    body.replaceChildren();expand.disabled=!filtered.length;expand.textContent=filtered.length===1?'收起全部':'展开全部'
    if(day){const counts=tab.dates[day];body.append(el('p',counts.提问+' 条输入 · '+counts.答复+' 条回复 · '+filtered.length+' 个匹配主题','info'))}
    if(!filtered.length)body.append(el('p','已整理的主题中没有符合条件的内容。可清空筛选，或按原会话的日期补查。','info'))
    for(let [index,x] of filtered.entries()){
     let part=el('details','','chapter')
     part.open=chapterTitle?x.title===chapterTitle:index===0
     const summary=el('summary')
     summary.append(el('span',x.title),el('small',firstDay(x)))
     part.append(summary)
     if(x.dates.length>1)part.append(el('p',x.dates.join('、'),'meta'))
     part.append(fieldSheet(x.parts.map(([k,v])=>[({当前做法:'当时做法',已有结果:eventType(x)?'当时结果':'验证结果',待核对:'当时待核对',更正:'后续更正',原要求:'原要求',例外:'适用例外',适用范围:'适用范围',依据:'当时依据'})[k]||k,v])))
     part.ontoggle=()=>{expand.textContent=body.querySelector('details.chapter:not([open])')?'展开全部':'收起全部'}
     let rules=choices(x)
     if(rules.length){
      const entries=disclosure('展开 '+rules.length+' 组具体要求',rules.map(r=>[r.heading,r.summary]))
      if(q.value.trim())entries.open=true
      part.append(entries)}
     if(eventType(x))part.append(btn('回到项目历程',()=>backToEvent(tab,x),'readFull'))
     if(bookMap[x.book])part.append(btn('关联知识 · '+bookMap[x.book].name,()=>enterBook(x.book),'readFull'))
     part.append(disclosure('来源位置',[['原会话记录行号',x.refs.join('、')]]))
     body.append(part)}
    if(chapterTitle){const active=body.querySelector('details[open]');if(active)right.scrollTop=Math.max(0,active.offsetTop-box.offsetTop-28)}}
   draw('')}
  if(tab.notes.length){
   box.append(el('h3','原有会话摘要','partTitle'))
   for(const id of [...tab.notes].sort((a,b)=>String(rowMap[a].stamp).localeCompare(String(rowMap[b].stamp)))){
    const r=rowMap[id]
    const d=el('details','','chapter')
    d.append(el('summary',r.heading),fieldSheet(r.parts))
    if(!tab.sections.length&&id===tab.notes[0])d.open=true
    if(r.book)d.append(btn('阅读关联主题',()=>enterBook(r.book)))
    box.append(d)}}}
 read(tabs.find(t=>t.key===archiveId)||tabs[0]);positionList(list)}
function sessionLinks(box,b){
 const links=[]
 for(const tab of data.sessions)for(const s of tab.sections)if(s.book===b.key){
  let isHit=scope==='search'&&filter.toLowerCase().split(/\s+/).some(t=>[s.title,...s.parts.flat()].join(' ').toLowerCase().includes(t))
  links.push([isHit,btn((s.pending?'本机补录 · ':'')+tab.label+' · '+s.title,()=>visitSession(tab,s.title),'readFull')])}
 if(links.length)box.append(wrap('sessionLinks',el('h3','原会话中的要求与更正','partTitle'),...links.sort((a,b)=>Number(b[0])-Number(a[0])).map(x=>x[1])))}


let projectSelected='',manualSection='auto',jumpView='',readingView='guide',returnKey=''
const partsOf=b=>b.ids.flatMap(id=>(rowMap[id].manual||[]).map(x=>({r:rowMap[id],x})))
const inProject=id=>data.books.filter(b=>b.scope===id)
const datedNotes=b=>ordered(b.ids.map(i=>rowMap[i]).filter(r=>r.kind==='会话摘要'))
// Dates from the source conversation take precedence over later imports.
let bookOrder='first'
const labelOf=(x,key)=>x.parts.find(pair=>pair[0]===key)?.[1]||''
const eventType=x=>labelOf(x,'适用范围').match(/^项目历程 · (.+)$/)?.[1]||x.archiveType||''
const firstDay=x=>x.dates[0]||''
const eventDay=x=>x.dates.at(-1)||''
const refNo=x=>x.refs?.[0]||0
const sourceOrder=(a,b)=>(firstDay(a)||'9999').localeCompare(firstDay(b)||'9999')||refNo(a)-refNo(b)
const historyText=s=>plain(s).replace(/(\d{4})[.年/-](\d{1,2})[.月/-](\d{1,2})日?/g,(_,y,m,d)=>y+'-'+m.padStart(2,'0')+'-'+d.padStart(2,'0'))
let returnEvent=null
function backToEvent(t,x){
 manualHome(t.scope,'chronicle')
 const node=Array.from($('details').querySelectorAll('.eventRail article')).find(el=>el.dataset.event===t.key+':'+refNo(x)+':'+x.title)
 if(node)focusEvent(node)
}
function focusEvent(node){
 node.tabIndex=-1
 node.focus({preventScroll:true})
 node.scrollIntoView({block:'start'})
}
const dateText=d=>d?d.replaceAll('-','.'):'日期未记录'
function indexHistory(){
 for(const t of data.sessions){
  if(t.scope==='global'||!t.sections.length)continue
  // Sessions can be the first (and only) records of a project.
  if(!byId[t.scope]){
   const p={id:t.scope,name:t.project,original:t.project,default:t.project,alias:'',desc:'会话档案',icon:'folder',
    bytes:0,canWrite:false,count:0,cards:0,notes:0,ui:0,review:0,items:0,latest:'',topics:0,finished:0}
   byId[t.scope]=p;projects.push(p);data.projects.push(p)
  }
  const curated=t.sections.some(x=>eventType(x))
  for(const x of t.sections){
   x.dates=[...new Set(x.dates)].sort()
   x.refs=[...new Set(x.refs)].sort((a,b)=>a-b)
   if(!curated&&firstDay(x))x.archiveType='历史主题'
  }
  t.sections.sort(sourceOrder)
  for(const x of t.sections){
   if(x.book||!eventType(x)||!byId[t.scope]||t.scope==='global'||!firstDay(x))continue
   // A historical entry without a current rule remains read-only.
   const key='archive-'+t.key+'-'+refNo(x)+'-'+t.sections.indexOf(x)
   const b={key,scope:t.scope,ids:[],links:[],open:[],done:[],name:x.title,question:x.title,steps:[],
    lead:labelOf(x,'已有结果'),latest:eventDay(x),historyOnly:true}
   x.book=key
   data.books.push(b);bookMap[key]=b;byId[t.scope].topics++
  }
 }
}
function dateBook(b){
 const first=b.arch.find(({x})=>firstDay(x))?.x
 const recorded=b.ids.map(id=>rowMap[id].stamp).filter(Boolean).sort()
 b.origin=first?'会话':recorded.length?'入库':''
 b.started=first?firstDay(first):recorded[0]?.slice(0,10)||''
 b.sequence=first?refNo(first):0
 b.recent=[...b.arch.map(a=>eventDay(a.x)),b.latest?.slice(0,10)].filter(Boolean).sort().at(-1)||''
}
function chronOrder(a,b){
 return (a.started||'9999').localeCompare(b.started||'9999')||a.sequence-b.sequence||
  (a.latest||'').localeCompare(b.latest||'')||a.name.localeCompare(b.name,'zh-CN')
}
function unit(b){return b.started?b.started.slice(0,7).replace('-',' 年 ')+' 月':'日期未记录'}
function sortedChapters(id){return inProject(id).sort(chronOrder)}
function projectEvents(id){
 return data.sessions.filter(t=>t.scope===id).flatMap(t=>t.sections.filter(x=>eventType(x)&&eventDay(x)).map(x=>({x,t})))
  .sort((a,b)=>eventDay(a.x).localeCompare(eventDay(b.x))||refNo(a.x)-refNo(b.x))
}
function eventCard({t,x},single=false){
 const b=bookMap[x.book]
 const node=el('article','','eventCard')
 node.dataset.event=t.key+':'+refNo(x)+':'+x.title
 const meta=wrap('eventMeta',el('time',dateText(eventDay(x))),el('span',eventType(x),'eventType'))
 if(firstDay(x)!==eventDay(x))meta.append(el('small','始于 '+dateText(firstDay(x))))
 if(!single)node.append(meta,el('h3',x.title))
 else node.append(meta)
 const intro=labelOf(x,'原要求')||(x.archiveType?labelOf(x,'适用范围'):''),result=labelOf(x,'已有结果'),file=labelOf(x,'相关文件')
 if(intro)node.append(readable('p',intro))
 if(result)node.append(wrap('eventOutcome',el('b','当时结果'),readable('p',result)))
 for(const [key,name] of [['当前做法','当时做法'],['更正','后续更正'],['待核对','待核对'],['下一步','当时计划']]){
  const value=labelOf(x,key)
  if(value&&value!==result&&value!==intro)node.append(wrap('eventFiles',el('b',name),readable('p',value)))
 }
 if(file)node.append(wrap('eventFiles',el('b','相关文件'),el('span',file)))
 if(labelOf(x,'例外'))node.append(wrap('eventLimit',el('b','核对时注意'),readable('p',labelOf(x,'例外'))))
 const links=wrap('eventLinks')
 if(b&&!b.historyOnly)links.append(btn('查看关联规则 · '+b.name,()=>{returnEvent={t,x};chapter(b)},'flat'))
 links.append(btn('查看原会话依据',()=>visitSession(t,x.title),'flat'))
 const source=disclosure('来源与定位',[['会话',t.label],['日期',x.dates.join('、')],['原记录行号',x.refs.join('、')],['依据',labelOf(x,'依据')],['保存位置',x.pending?'本机工作区补录':'本机会话档案']])
 links.append(source)
 node.append(links)
 return node
}
function chronology(box,events){
 const dates=[...new Set(events.map(({x})=>eventDay(x)))]
 const stats=wrap('eventStats',el('strong',dateText(dates[0])+' — '+dateText(dates.at(-1))),el('span',dates.length+' 天有记录 · '+events.length+' 个节点'))
 const query=el('input');query.type='search';query.placeholder='查找日期、文件名或功能';query.setAttribute('aria-label','在项目历程中查找')
 const jump=el('select');jump.setAttribute('aria-label','按日期跳转')
 const reverse=btn('最早在前',()=>{descending=!descending;reverse.textContent=descending?'最新在前':'最早在前';draw();box.parentElement.scrollTop=0},'flat')
 let descending=false
 const rail=wrap('eventRail'),hits=el('span','','eventHits')
 hits.setAttribute('role','status')
 const controls=wrap('eventTools',query,jump,reverse)
 box.append(stats,controls,hits,rail)
 const cards=events.map(e=>({date:eventDay(e.x),node:eventCard(e),text:historyText([e.x.title,...e.x.parts.flat(),...e.x.dates,...e.x.dates.flatMap(d=>[d.slice(5).replace('-','.'),Number(d.slice(5,7))+'月'+Number(d.slice(8))+'日']),bookMap[e.x.book]?.name].join(' '))}))
 const shortcuts=wrap('milestones')
 const milestones=['安装修复','界面预览','全局设计','项目交接','逐页选型','架构升级']
 for(const type of milestones){
  const i=events.findIndex(({x})=>eventType(x)===type)
  if(i<0)continue
  const shortcut=btn(type,()=>{
   if(query.value){query.value='';draw()}
   focusEvent(cards[i].node)
  },'flat')
  shortcut.title=dateText(cards[i].date)+' · '+events[i].x.title
  shortcuts.append(shortcut)
 }
 if(shortcuts.children.length>=2)stats.after(shortcuts)
 function draw(){
  const words=query.value.trim().split(/\s+/).map(historyText)
  const filtered=cards.filter(item=>words.every(w=>item.text.includes(w)))
  if(descending)filtered.reverse()
  const groups=new Map()
  jump.replaceChildren(el('option','跳到日期…'))
  for(const item of filtered){
   if(!groups.has(item.date)){
    const section=el('section','','eventDay')
    section.tabIndex=-1
    groups.set(item.date,section)
    const option=el('option',dateText(item.date));option.value=item.date;jump.append(option)
   }
   groups.get(item.date).append(item.node)
  }
  rail.replaceChildren(...groups.values())
  hits.textContent=query.value.trim()?(filtered.length?'找到 '+filtered.length+' 个节点':'未找到匹配项，请更换关键词。'):''
  hits.hidden=!hits.textContent
 }
 jump.onchange=()=>{
  const section=groupsByIndex()
  if(section)focusEvent(section)
  jump.selectedIndex=0
 }
 function groupsByIndex(){return rail.children[jump.selectedIndex-1]}
 query.oninput=()=>{draw();box.parentElement.scrollTop=0}
 draw()
}

const stepNo=n=>String(n+1).padStart(2,'0')
const designItems=b=>partsOf(b).filter(({x})=>x.id[0]==='d')
function chapter(b,view=''){
 returnKey=b.key;jumpView=view;projectSelected=b.scope;go(b.scope,'',b.key)
 if(matchMedia('(max-width:740px)').matches)$('details')?.scrollIntoView({block:'start'})
}
function manualHome(id,view='auto'){
 projectSelected=id;manualSection=view;go('manuals')
}
function desk(){
 returnEvent=null
 const available=projects.filter(p=>inProject(p.id).length)
 const p=available.find(p=>p.id===projectSelected)||available[0]
 if(!p){
  $('body').replaceChildren(top('manuals',''),wrap('blankReader',icon('folder',30),el('h2','暂时还没有项目手册'),
   el('p','在项目里保存第一条规则或摘要后，点击右上角的刷新。通用习惯可在全局记忆中单独管理。'),
   btn('查看全局记忆',()=>go('global'),'primary')))
  return
 }
 projectSelected=p.id
 const list=sortedChapters(p.id),notes=ordered(list.flatMap(datedNotes)).reverse(),designs=list.flatMap(designItems)
 const open=list.reduce((a,b)=>a+b.open.length,0),done=list.reduce((a,b)=>a+b.done.length,0)
 const events=projectEvents(p.id)
 if(manualSection==='auto'||(manualSection==='chronicle'&&!events.length))manualSection=events.length?'chronicle':''
 const hdr=top('manuals',''),tabs=wrap('buttons historyTabs')
 if(manualSection==='drawings'&&!designs.length)manualSection=''
 for(const [k,label] of [['chronicle','项目历程'],['','详细手册'],['catalog','章节目录'],['plan','进度与待办'],['story','会话与更正'],['drawings','设计图索引']]){
  if(k==='chronicle'&&!events.length||k==='drawings'&&!designs.length)continue
  const tab=btn(label,()=>{manualSection=k;returnKey='';desk()},k===manualSection?'active':'')
  tab.setAttribute('aria-pressed',String(k===manualSection))
  tabs.append(tab)}
 const left=wrap(''),right=el('section');left.id='list';right.id='details'
 $('body').classList.add('libraryView')
 $('body').replaceChildren(hdr,wrap('filters',tabs),wrap('split bookSplit readingDesk projectShelf',wrap('left',left),right))
 for(const item of available){
  const books=inProject(item.id)
  const a=btn('',()=>{projectSelected=item.id;manualSection='auto';returnKey='';desk()},item.id===p.id?'active':'')
  a.setAttribute('aria-current',String(item.id===p.id))
  const history=projectEvents(item.id)
  const name=wrap('projectName',el('strong',item.name))
  if(history.length)name.append(el('small',dateText(eventDay(history[0].x))+' 起'))
  if(history.length)name.lastChild.append('  ·  '+books.length+' 章')
  a.append(name)
  if(!history.length)a.append(el('small',books.length+' 章'))
  left.append(a)}
 const box=wrap('content reader article handbook')
 right.append(box)
 const head=wrap('shelfTitle',el('h2',p.name))
 if(open)head.append(btn('待核对 '+open,()=>{manualSection='plan';desk()},'pendingCount'))
 if(done)head.append(btn('已有结果 '+done,()=>{manualSection='plan';desk()},'doneCount'))
 box.append(head)
 if(manualSection==='chronicle'){chronology(box,events);return}
 if(manualSection==='drawings'&&events.length){
  const explain=wrap('line',el('small','图号按设计选型编号排列','meta'),btn('从项目起点阅读',()=>manualHome(p.id,'chronicle'),'flat'))
  box.append(explain)
 }
 if(manualSection==='plan'){
  for(const [field,title] of [['open','待核对的事项'],['done','已经有依据的结果']]){
   box.append(el('h3',title,'sectionTitle '+(field==='open'?'pendingTitle':'checkedTitle')))
   const hits=list.filter(b=>b[field].length)
   if(!hits.length)box.append(el('p','目前没有此类标记。','info'))
   for(const b of hits){
    const job=wrap('docJob '+(field==='open'?'needRow':'readyRow'),btn(b.name+'  ›',()=>chapter(b,'progress'),'flat'))
    for(const x of b[field])job.append(el('p',field==='open'?rowMap[x].why:x.text,'prose'))
    box.append(job)}}
  if(notes.length)box.append(el('h3','各次保存的进度','sectionTitle'))
  for(const r of notes)box.append(timelineRow(r))
  findOnPage(box,'查找事项或已核实结果')
  return}
 if(manualSection==='story'){
  const sources=data.sessions.filter(t=>t.scope===p.id)

  if(!sources.some(t=>t.sections.length)&&!notes.length)box.append(el('p','没有关联的会话摘要。请从章节目录查看已保存的规则及来源。','info'))
  for(const t of sources){
   box.append(wrap('line',el('h3',t.label,'sectionTitle'),btn('按会话查看',()=>visitSession(t),'flat')))
   for(const x of [...t.sections].sort(sourceOrder)){
    const item=wrap('docJob',el('small',x.dates.join('、')+(x.pending?'  ·  本机补录':''),'meta'),el('h3',x.title))
    item.append(fieldSheet(x.parts.map(([k,v])=>[({当前做法:'当时做法',待核对:'当时待核对'})[k]||k,v])))
    if(bookMap[x.book])item.append(btn('查看本章 · '+bookMap[x.book].name,()=>chapter(bookMap[x.book]),'flat'))
    box.append(item)}}
  if(notes.length)box.append(el('h3','按时间回看会话摘要','sectionTitle'))
  for(const r of notes)box.append(timelineRow(r))
  findOnPage(box,'查找主题、日期或更正内容')
  return}
 if(manualSection==='drawings'){
  box.append(el('p','图中含备选方案，以文字定稿为准。','info'))
  for(const {r,x} of designs.sort((a,b)=>+a.x.id.slice(1)-b.x.id.slice(1))){
   const b=bookMap[r.book]
   const a=wrap('indexLine imageRow',el('b',x.id.slice(1).padStart(3,'0')),
    wrap('',el('strong',x.title),el('span',x.body)),
    btn('查看规则 ›',()=>{chapter(b,'design');locate(x.id)},'flat'))
   if(x.picture)a.append(previewImage(r,x))
   else a.children[1].append(el('small',x.level||'无配图'))
   box.append(a)}
  findOnPage(box,'输入图稿编号、页面或控件名')
  return}
 const select=el('select','','chapterPicker')
 select.setAttribute('aria-label','跳到本项目的章节')
 select.append(el('option','跳到章节…'))
 for(const [i,b] of list.entries()){
   const opt=el('option',stepNo(i)+'  '+b.name);opt.value=b.key;select.append(opt)}
 select.onchange=()=>{if(select.selectedIndex)$('chapter-'+select.value)?.scrollIntoView({block:'start'})}
 if(list.length>1)box.append(select)
 let prev=''
 list.forEach((b,i)=>{
  if(prev!==unit(b)){prev=unit(b);box.append(el('h3',prev,'sectionTitle'))}
  const control=btn('',()=>chapter(b),'indexLine')
  control.id='chapter-'+b.key
  control.append(el('b',stepNo(i)),wrap('',el('strong',b.name),focusLine(b,'span','cue')))
  if(b.started)control.children[1].prepend(el('span',dateText(b.started)+' · '+b.origin,'chapterStamp'))
  if(b.open.length){
   const link=btn('待核对 '+b.open.length,()=>chapter(b,'progress'),'pendingCount')
   link.setAttribute('aria-label',b.name+' · 待核对 '+b.open.length)
   box.append(wrap('chapterRow',control,link))
  }else{
   control.append(el('small','›','nextMark'))
   box.append(control)}
  if(!manualSection){
   if(b.historyOnly)box.append(eventCard(b.arch[0],true))
   else inlineManual(b,box)
  }
 })
 if(returnKey&&list.some(b=>b.key===returnKey)){
  select.value=returnKey
  $('chapter-'+returnKey)?.scrollIntoView({block:'start'})
 }
 returnKey=''
 const active=left.querySelector('.active')
 if(active)left.scrollTop=Math.max(0,active.offsetTop-left.offsetTop-left.clientHeight/3)
}
function timelineRow(r){
 const p=wrap('docJob',el('small',when(r.stamp),'meta'),btn(bookMap[r.book].name+'  ›',()=>chapter(bookMap[r.book],'history'),'flat'))
 p.append(el('h3',r.heading),readingRows([['决定',noteValue(r,'决定')],['已核实',noteValue(r,'已验证')],['当时未核实',noteValue(r,'待核实')],['当时计划',noteValue(r,'下一步')],['相关文件',noteValue(r,'文件')]]))
 return p
}
function manualNumber(){
 return plain(filter).match(/^(?:第|界面|ui|设计|图稿|#)?(\d{1,3})(?:项|号|轮|图)?$/)?.[1]||''
}
function fieldText(x){return [x.title,x.body,x.keywords,x.issue,x.where,x.observed,x.sample].filter(Boolean).join(' ')}
function focusLine(b,tag='p',css='answer'){
 const node=el(tag,'',css)
 const value=b.focus||b.steps[0]||b.question||b.name
 if(!b.focus){node.textContent=b.lead||value;return node}
 for(const [i,s] of value.split(/【([^】]+)】/).entries())node.append(i%2?el('mark',s):s)
 return node
}
function accented(tag,value,css=''){
 const node=el(tag,'',css)
 let n=0
 for(const [i,s] of String(value).split(/(「[^「」\n]{1,16}」|\d+(?:\.\d+)?\s*(?:像素|px|%|％)|#[a-fA-F\d]{6}\b)/).entries())
  node.append(i%2&&++n<=3?el('strong',s,'accent'):s)
 return node
}
function fold(label,...items){
 const box=el('details','','extras')
 box.append(el('summary',label),...items)
 return box
}
function locate(id){
 const node=$('manual-'+id)
 if(!node)return
 for(let p=node.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true
 node.scrollIntoView({block:'start'})
}
function addCase(b,box){
 if(!b.steps.length)return
 const [,procedure,example,warning]=b.steps
 const card=wrap('how focusSteps')
 if(procedure){
  const steps=el('ol')
  for(const sentence of procedure.match(/[^。\n]+。?/g)||[]){
   const li=el('li')
   li.append(accented('span',sentence))
   steps.append(li)}
  card.append(el('h3','操作步骤'),steps)
 }
 if(warning)card.append(wrap('caution',el('b','注意'),accented('p',warning)))
 if(example)card.append(wrap('worked',el('b','举例'),accented('p',example)))
 box.append(card)
}

function endpoints(b,box){
 if(b.scope==='global')return
 const chapters=sortedChapters(b.scope),i=chapters.indexOf(b)
 const line=wrap('bookEnds')
 if(i>0)line.append(btn('上一章 · '+chapters[i-1].name,()=>chapter(chapters[i-1]),'flat'))
 line.append(btn('返回本项目目录',()=>{returnKey=b.key;manualHome(b.scope,'catalog')},'flat'))
 if(i>=0&&i<chapters.length-1)line.append(btn('下一章 · '+chapters[i+1].name,()=>chapter(chapters[i+1]),'flat'))
 box.append(line)
}
function linkBack(x,block){
 const links=wrap('manualLinks')
 const used=new Set()
 for(const ref of x.ref||[]){
  const target=manualIndex.get(ref)
  if(!target)continue
  const {r,x:item}=target,b=bookMap[r.book]
  if(!b||used.has(item.title))continue
  used.add(item.title)
  links.append(btn((item.id[0]==='d'?'设计 '+item.id.slice(1)+' · ':'')+item.title,()=>{chapter(b,item.id[0]==='d'?'design':'guide');locate(item.id)},'flat'))
  if(used.size>=3)break}
 if(links.childNodes.length)block.append(links)
}
// Share a bounded queue across the handbook, the index and record details.
const waitingImages=new Set()
let loadingImages=0
function fillImageSlots(){
 while(loadingImages<2&&waitingImages.size){
  const preview=waitingImages.values().next().value
  waitingImages.delete(preview)
  if(!preview.isConnected||!preview.near)continue
  loadingImages++
  preview.load().finally(()=>{loadingImages--;fillImageSlots()})
 }
}
const nearPage=new IntersectionObserver(entries=>{
 for(const {target,isIntersecting} of entries){
  if(isIntersecting&&target.isConnected)target.request()
  else target.release()
 }
},{rootMargin:'420px 0px'})

async function drawDiagram(data,label,screenWidth=0){
 let node

 const blob=new Blob([Uint8Array.from(atob(data.content),v=>v.charCodeAt(0))],{type:'image/png'})
 const bitmap=await createImageBitmap(blob)
 try{
  node=el('canvas')
  const limit=screenWidth?Math.min(1800,Math.ceil(screenWidth*Math.min(devicePixelRatio||1,2))):bitmap.width
  node.width=Math.min(bitmap.width,limit)
  node.height=Math.max(1,Math.round(bitmap.height*node.width/bitmap.width))
  const ctx=node.getContext('2d')
  ctx.imageSmoothingQuality='high'
  ctx.drawImage(bitmap,0,0,node.width,node.height)
 }finally{bitmap.close()}
 node.setAttribute('role','img')
 node.setAttribute('aria-label',label)
 return node
}

class DiagramPreview extends HTMLElement{
 setup(r,x){
  this.params={...refs(r),key:x.id}
  this.label='第 '+x.id.slice(1)+' 项 · '+x.title
  this.button=btn('',()=>this.failed?this.request():openOriginal(r,x),'imagePreview')
  this.button.style.aspectRatio=x.ratio||'1.78'
  this.button.setAttribute('aria-label','放大查看'+this.label)
  this.button.setAttribute('aria-haspopup','dialog')
  this.append(this.button)
  return this
 }
 connectedCallback(){nearPage.observe(this)}
 disconnectedCallback(){nearPage.unobserve(this);this.release()}
 request(){
  if(this.near&&!this.failed)return
  this.near=true
  this.failed=false
  this.button.disabled=true
  this.button.setAttribute('aria-busy','true')
  this.button.setAttribute('aria-label','放大查看'+this.label)
  this.button.replaceChildren(el('span','正在载入图稿…','previewStatus'))
  waitingImages.add(this)
  fillImageSlots()
 }
 release(){
  this.near=false
  this.ticket=null
  waitingImages.delete(this)
  this.button.replaceChildren()
 }
 async load(){
  const ticket=this.ticket={}
  const current=()=>this.ticket===ticket&&this.isConnected
  try{
   const data=await api('diagram',this.params)
   if(!current())return
   const node=await drawDiagram(data,this.label,Math.max(320,this.button.clientWidth))
   if(!current())return
   this.button.replaceChildren(node)
  }catch(e){
   if(!current())return
   this.failed=true
   const message=(e.message||'图片暂不可用')+' · 重试'
   this.button.setAttribute('aria-label',message)
   this.button.replaceChildren(el('span',message,'previewStatus'))
  }finally{
   if(current()){
    this.button.disabled=false
    this.button.removeAttribute('aria-busy')
   }
  }
 }
}
customElements.define('diagram-preview',DiagramPreview)
function previewImage(r,x){return el('diagram-preview').setup(r,x)}
function pictureGrid(items,box){
 const groups=new Map()
 for(const item of items){
  const {x}=item
  if(!x.picture)continue
  const key=x.imageGroup||x.id
  if(!groups.has(key))groups.set(key,[])
  groups.get(key).push(item)
 }
 if(!groups.size)return
 const grid=wrap('pictureGrid')
 for(const group of groups.values()){
  const {r,x}=group[0]
  const figure=el('figure'),caption=el('figcaption')
  for(const item of group){
   const id=item.x.id.slice(1).padStart(3,'0')
   caption.append(wrap('pictureLabel',el('b',id),el('span',item.x.title)))
  }
  figure.append(previewImage(r,x),caption)
  grid.append(figure)
 }
 box.append(grid)
}
let imageTicket
async function openOriginal(r,x){
 const viewer=$('photo'),ticket=imageTicket={}
 const current=()=>viewer.open&&imageTicket===ticket
 $('caption').textContent=x.title+(x.where?'  /  '+x.where:'')
 $('imageNote').textContent=x.body||''
 $('canvasArea').replaceChildren(el('p','正在读取本机原图…'))
 $('zoom').textContent='原始大小'
 $('zoom').disabled=true
 viewer.showModal()
 try{
  const data=await api('diagram',{...refs(r),key:x.id})
  if(!current())return
  const node=await drawDiagram(data,x.title)
  if(!current())return
  $('canvasArea').replaceChildren(node)
  $('zoom').disabled=false
 }catch(e){
  if(current())$('canvasArea').replaceChildren(el('p',e.message||'原图暂不可用。'))
 }
}
$('zoom').onclick=()=>{const c=$('canvasArea').querySelector('canvas,svg');if(c)$('zoom').textContent=c.classList.toggle('zoomed')?'适应窗口':'原始大小'}
$('dismiss').onclick=()=>$('photo').close()
$('photo').onclose=()=>{
 if($('photo').open)return
 imageTicket=null
 $('canvasArea').replaceChildren()
}

let manualIndex=new Map()
function pageDetails(r,x){
 const card=wrap('instruction handEntry')
 card.id='manual-'+x.id
 const design=x.id[0]==='d'
 const title=design?'第 '+x.id.slice(1)+' 项 · '+x.title:x.id[0]==='s'?x.title:r.heading
 card.append(el('h3',title))
 card.append(el('p',design?x.where:x.where?.endsWith('.md')?'规范文件 · '+x.where:x.where||'','where'))
 if(design&&x.picture)card.append(previewImage(r,x))
 const data=[[(design?(x.picture?'定稿要求':'当时决定'):'具体要求'),x.body],['例外与风险',x.issue],
  [design?'怎样检查':'操作示例',x.sample],['当时核对范围',x.observed]]
 if(x.level)card.append(el('small',x.level,'evidenceLevel'))
 card.append(fieldSheet(data))
 if(r.why)card.append(wrap('notice',el('b','待核实'),el('span',r.why)))
 if(r.personal.memo)card.append(el('p',r.personal.memo,'memo'))
 const info=disclosure('来源与记录时间',[['来源',x.source],['保存时间',when(r.stamp)],['范围',x.level],...r.terms])
 info.append(btn('查看原记录',()=>sourceOf(r),'flat'))
 linkBack(x,info)
 card.append(info)
 return card
}
function makeDesign(b,box){
 const all=designItems(b)
 box.append(el('p','图中含备选方案，以文字定稿为准。运行结果见「进度与核对」。','info'))
 const key=manualNumber()
 const rank=x=>key&&x.id==='d'+Number(key)?1000:textScore(fieldText(x))
 all.sort((a,b)=>rank(b.x)-rank(a.x)||Number(a.x.id.slice(1))-Number(b.x.id.slice(1)))
 for(const {r,x} of all)box.append(pageDetails(r,x))
}


function books(){
 let p=byId[scope],all=byBook(scope),actions=[]
 if(p&&data.sessions.some(t=>t.scope===scope))actions.push(btn('查看相关会话',()=>visitSession(data.sessions.find(t=>t.scope===scope))))
 if(p&&scope!=='global')actions.push(btn('修改显示名',()=>rename(p)),btn('存储位置',()=>locationInfo(p)))
 if(scope==='global')actions.push(btn('新增通用习惯',()=>edit('add'),'primary'))
 const chooseProject=!p?projectFilter(all,()=>{bookId='';mode='';listOnly=true;books()}):null
 if(chooseProject&&libraryScope)all=all.filter(b=>b.scope===libraryScope)
 let opts=scope==='review'||scope==='done'?[]:[['','所有主题'],['open','待核对'],['done','已完成'],['rules','已确认规则'],['history','含会话进度']]
 let list=all.filter(b=>mode==='open'?b.open.length:mode==='done'?b.done.length:mode==='rules'?b.ids.some(i=>rowMap[i].stage==='已确认'):mode==='history'?b.ids.some(i=>rowMap[i].kind==='会话摘要')||b.arch.length:true)
 if(scope==='search'){
  list.sort((a,b)=>weight(b)-weight(a))
  if(list.length&&weight(list[0])<100){
   const best=weight(list[0])
   list=list.filter(x=>weight(x)>=.6*best)
  }
 }
 else list.sort(bookOrder==='first'?chronOrder:(a,b)=>b.recent.localeCompare(a.recent)||chronOrder(a,b))
 const orderMenu=scope==='search'?null:paneFilter([['first','时间 · 从早到晚'],['last','时间 · 最近更新']],bookOrder,k=>{
  bookOrder=k;bookId='';listOnly=true;books()
 },'按时间排序')
 if(orderMenu)orderMenu.classList.add('bookOrder')
 const statusMenu=opts.length?paneFilter(opts,mode,k=>{bookId='';mode=k;listOnly=true;books()},'按状态筛选'):null
 const left=wrap(''),reader=el('section');left.id="list";reader.id="details"
 const current=list.find(b=>b.key===bookId)||list[0]
 const summaryField=scope==='review'||mode==='open'?'open':scope==='done'||mode==='done'?'done':''
 const count=(summaryField?list.reduce((n,b)=>n+b[summaryField].length,0)+' 项 · ':'')+list.length+' 篇'
 workspace(p&&scope!=='global'?'项目章节':title(scope),count,left,reader,[chooseProject,statusMenu,orderMenu],actions,null,
  !!current&&listOnly&&!(scope==='search'&&list.length===1))
 if(!current){
  const reset=btn(chooseProject&&libraryScope||mode?'清除筛选':'查看全部主题',()=>{
   if(libraryScope||mode){libraryScope='';mode='';listOnly=true;books()}else go('all')
  },'primary')
  emptyReader('没有匹配的主题','换个关键词，或检查项目与状态筛选。',reset);return}
 let groupName=''
 for(const b of list){
  if(p&&scope!=='global'&&bookOrder==='first'&&unit(b)!==groupName){groupName=unit(b);left.append(el('h2',groupName,'groupName'))}
  const pick=btn('',()=>{openBook(b);changePane(false)})
  pick.dataset.book=b.key
  let hint=scope==='review'||mode==='open'?rowMap[b.open[0]].why:scope==='done'||mode==='done'?b.done[0].text:b.lead
  const status=scope==='review'||mode==='open'||scope==='done'||mode==='done'
  const date=bookOrder==='last'&&scope!=='search'?b.recent:b.started
  const label=bookOrder==='last'&&scope!=='search'?'更新':b.origin
  const stamp=date?[dateText(date),label].join(' · '):'日期未记录'
  pick.append(el('span',(p?'':byId[b.scope].name+'  /  ')+stamp,'dateStamp'))
  pick.append(el('strong',b.name))
  if(status)pick.append(el('span',hint,'excerpt'))
  else if(scope==='search')pick.append(resultPreview(b))
  else{
   const desc=[b.focus,b.question,b.lead].find(v=>v&&plain(v)!==plain(b.name))
   if(desc)pick.append(el('span',desc.replace(/[【】]/g,''),'excerpt'))
  }
  if(b.open.length||b.done.length)pick.append(badges(b))
  left.append(pick)}
 openBook(current,jumpView);jumpView=''
 positionList(left)}
const stampDay=t=>t?new Date(t).toLocaleDateString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric'}):''
const ordered=(list)=>list.slice().sort((a,b)=>String(b.stamp).localeCompare(String(a.stamp)))
const plain=(s='')=>s.normalize('NFKC').toLowerCase().replace(/\s+/g,'').replace(/核验|验证|核实|比对/g,'核对')
const tokens=v=>[...new Set(plain(v).match(/[a-z]+|\d+|(?=([\u3400-\u9fff]{2}))/g)?.filter(Boolean)||[])].concat(Array.from(plain(v).matchAll(/(?=([\u3400-\u9fff]{2}))/g),x=>x[1]).filter(k=>!['怎么','什么','是否','可以','一下','已经','哪些','如何','哪个','这个','那个','需要','现在','之前'].includes(k)))
const chapterMap=b=>data.sessions.flatMap(t=>t.sections.filter(x=>x.book===b.key).map(x=>({t,x})))
function prepareIndex(){
 manualIndex=new Map()
 for(const b of data.books){
  const sources=chapterMap(b).sort((a,b)=>sourceOrder(a.x,b.x))
  b.arch=sources
  dateBook(b)
  const details=partsOf(b)
  for(const item of details)manualIndex.set(item.x.id,item)
  b.handtext=plain([b.walk?.title,...(b.walk?.rows||[]).flat(),(b.focus||'').replace(/[【】]/g,''),...b.steps,...details.map(({x})=>fieldText(x))].join(' / '))
  b.content=plain([b.handtext,b.question,b.name,b.lead,...b.ids.map(id=>rowMap[id].search),...sources.map(({x})=>[x.title,...x.parts.flat()].join(' '))].join(' / '))
  b.names=plain([...details.filter(({x})=>x.id[0]==='s').map(({x})=>x.title),b.name,b.question,...b.ids.map(i=>rowMap[i].heading),...sources.map(({x})=>x.title)].join(' / '))
 }}
function weight(b){
 if(!filter.trim())return 1
 const key=manualNumber()
 if(key&&/第|项|轮|界面|图稿|设计|#|^ui/i.test(filter))return designItems(b).some(({x})=>x.id==='d'+Number(key))?1000:0
 if(key&&designItems(b).some(({x})=>x.id==='d'+Number(key)))return 900
 const words=filter.trim().split(/\s+/).map(plain)
 const main=plain(b.name+' / '+b.question)
 const core=b.ids.map(id=>rowMap[id]).filter(r=>r.kind==='项目规则')
 const explicit=words.filter(w=>main.includes(w)).length*20+words.filter(w=>core.some(r=>plain(r.heading).includes(w))).length*14
 if(words.every(w=>b.content.includes(w)))return 100+explicit+words.filter(w=>b.names.includes(w)).length*5
 if(words.length>1 && !/[？?]|怎样|如何|怎么|什么/.test(filter))return 0
 const sig=[...new Set(tokens(filter))]
 if(!sig.length)return 0
 const match=sig.filter(w=>b.content.includes(w)),inTitle=match.filter(w=>b.names.includes(w))
 if(match.length<2||match.length/sig.length<.27)return 0
 return match.length*2+inTitle.length*3+match.length/sig.length+match.filter(w=>main.includes(w)).length*2
}
function textScore(text){
 if(!filter.trim())return 0
 text=plain(text)
 return (text.includes(plain(filter))?50:0)+tokens(filter).filter(t=>text.includes(t)).length
}
function readingRows(pairs,emphasis=false){
 const dl=el('dl','','meaning')
 for(const [k,v] of pairs)if(v)dl.append(el('dt',k,k==='例外与风险'?'risk':''),emphasis?accented('dd',v):el('dd',v))
 return dl
}
function noteValue(r,key){return r.facts?.find(x=>x[0]===key)?.[1]||''}
function where(r){
 const s=noteValue(r,'入口')
 return s.split('｜')[0].trim()
}
function rulePanel(r){
 const block=wrap('instruction')
 const place=where(r),checks=noteValue(r,'验收'),why=noteValue(r,'依据')||noteValue(r,'证据')
 const title=wrap('line',el('h3',r.heading),btn('依据与管理',()=>sourceOf(r),'flat'))
 block.append(title)
 if(place&&!/\.(?:js|ts|html|md|py|css|json)\b/i.test(place))block.append(el('p','操作位置 · '+place,'where'))
 const body=r.parts.filter(([k])=>!['怎么检查做对了没有','核对依据','为什么这样定','这条要求的来源','验证进度','在哪操作'].includes(k))
 if(!body.length&&!place&&!checks&&!why)body.push(...r.parts)
 for(const [k,v] of body){
  if(body.length>1)block.append(el('h4',k))
  const lines=v.split('\n').map(x=>x.trim()).filter(Boolean)
  if(lines.length>1){
   const ul=el('ul','','guideList')
   for(const line of lines)ul.append(el('li',line))
   block.append(ul)
  }else block.append(el('p',v,'prose'))}
 if(checks)block.append(readingRows([['如何检查',checks]]))
 if(r.why)block.append(wrap('notice',el('b','待确认'),el('span',r.why)))
 if(why||r.stamp||r.terms.length){
  const provenance=disclosure('查看出处和记录日期',[[r.stage==='已验证'?'验证依据':'记录依据',why],['记录日期',when(r.stamp)],['原始位置',noteValue(r,'入口')!==place?noteValue(r,'入口'):''],...r.terms])
  block.append(provenance)}
 if(r.personal.memo)block.append(el('p','我的备注 · '+r.personal.memo,'memo'))
 return block
}
function progressNote(r){
 const block=wrap('instruction')
 block.append(wrap('line',el('h3',r.heading),btn('依据与管理',()=>sourceOf(r),'flat')),el('div',when(r.stamp)+' 保存','meta'))
 const labels={决定:'当时决定',约束:'适用限制',已验证:'当时已核实',待核实:'尚未核实',下一步:'当时计划',文件:'相关文件'}
 const fields=Object.fromEntries(r.facts)
 block.append(fieldSheet(Object.entries(labels).map(([k,v])=>[v,fields[k]])))
 if(r.personal.memo)block.append(el('p',r.personal.memo,'memo'))
 return block
}
function historyBlock(b,box){
 if(!b.arch.length)return
 const current=[...b.arch].sort((a,b)=>textScore(b.x.title+b.x.parts.flat().join(''))-textScore(a.x.title+a.x.parts.flat().join(''))||sourceOrder(a.x,b.x))
 box.append(el('h3','当时为什么这样定','sectionTitle'),el('p','历史记录仅代表当时情况。','info'))
 for(const {x,t} of current){
  let details=el('details','','past')
  details.append(el('summary',x.title),el('p',t.label+'  /  '+x.dates.join('、'),'meta'))
  details.append(fieldSheet(x.parts.map(([k,v])=>[({当前做法:'当时做法',已有结果:'当时结果',依据:'当时依据',待核对:'当时待核对'})[k]||k,v])))
  details.append(btn('查看会话和出处',()=>visitSession(t,x.title),'flat'))
  details.open=x===current[0].x
  box.append(details)}
}
function readable(tag,text){
 const node=el(tag)
 const needle=filter.trim().replace(/[？?]$/,'')
 const terms=/(「[^「」\n]{1,22}」|#[\da-fA-F]{6}\b|[0-9][\d,.]*(?:\s*(?:px|秒|分钟|毫秒|%|元|笔|单|名|天|条|格|行|位|人|字节|个百分点))|[0-2]?\d:[0-5]\d)/g
 const runs=needle.length>1?text.split(needle):[text]
 let count=0
 runs.forEach((run,i)=>{
  if(i)node.append(el('mark',needle))
  for(const [j,v] of run.split(terms).entries())node.append(j%2&&++count<=5?el('strong',v,'accent'):v)
 })
 return node
}
function deepRows(pairs){
 const dl=el('dl','','deepRows')
 for(const [label,value] of pairs){
  if(!value)continue
  const dt=el('dt',label)
  if(/缺口|异常|不参与|边界|缺项|失败|冲突|待核|例外|缺少/.test(label))dt.className='edge'
  dl.append(dt,readable('dd',value))}
 return dl
}
function concrete(b){
 if(b.walk)return b.walk.rows
 const hits=[],seen=new Set()
 for(const r of ordered(b.ids.map(i=>rowMap[i]))){
  for(const [label,key] of [['入口','入口'],['具体规则','规则'],['约定','内容'],['决定','决定'],['范围限制','约束'],['当时核实','已验证'],['待核对','待核实'],['如何检查','验收'],['下一步','下一步']]){
   const val=noteValue(r,key)
   if(!val||seen.has(val))continue
   hits.push([label,val]);seen.add(val)
  }
  if(hits.length>=4)break
 }
 return hits
}
function inlineManual(b,box){
 const shelf=wrap('inlineManual')
 const pairs=concrete(b)
 if(pairs.length)shelf.append(deepRows(pairs))
 const nav=wrap('quickChapters')
 nav.append(btn('进入本章 ›',()=>chapter(b),'flat'))
 const drawings=designItems(b)
 pictureGrid(drawings,shelf)
 const ds=drawings.length
 if(ds)nav.append(btn('设计细节 '+ds,()=>chapter(b,'design'),'flat'))
 if(b.arch.length)nav.append(btn('会话更正 '+b.arch.length,()=>chapter(b,'history'),'flat'))
 if(datedNotes(b).length)nav.append(btn('核对记录',()=>chapter(b,'progress'),'flat'))
 shelf.append(nav)
 box.append(shelf)
}
function fullGuide(b,box,entries,ordinary,notes,designs){
 const sections=[]
 const group=(label,...nodes)=>{
  if(!nodes.length)return
  const section=wrap('guidePart',el('h3',label,'partTitle'),...nodes)
  sections.push({label,section})
 }
 const pairs=concrete(b)
 if(pairs.length)group(b.walk?.title||'按当前记录核对',deepRows(pairs))
 const rules=entries.map(({r,x})=>pageDetails(r,x))
 for(const r of ordinary){
  const card=rulePanel(r);card.id='manual-'+r.id;rules.push(card)
 }
 if(rules.length)group('运行与操作细则',...rules)
 if(designs.length){
  const list=[...designs].sort((a,b)=>textScore(fieldText(b.x))-textScore(fieldText(a.x))||Number(a.x.id.slice(1))-Number(b.x.id.slice(1)))
  group('页面与控件',...list.map(({r,x})=>{
   const title=x.id.slice(1).padStart(3,'0')+'  '+x.title
   const line=wrap('line',el('h4',title))
   if(!x.picture)line.append(el('b','无配图','edge'))
   const card=wrap('drawingDetail',line,readable('p',x.body))
   card.id='manual-'+x.id
   if(x.picture)card.append(previewImage(r,x))
   if(x.issue)card.append(readable('p',x.issue))
   if(r.personal.memo)card.append(el('p',r.personal.memo,'memo'))
   return card
  }))
 }
 if(notes.length){
  const records=[],seen=new Set()
  for(const r of notes){
   const facts=[]
   for(const [label,key] of [['本次决定','决定'],['已核实','已验证'],['当时待核对','待核实'],['适用限制','约束'],['后续安排','下一步'],['文件','文件']]){
    const val=noteValue(r,key)
    if(!val||seen.has(key+val))continue
    facts.push([label,val]);seen.add(key+val)
   }
   if(!facts.length&&!r.personal.memo)continue
   const card=wrap('logDetail',wrap('line',el('h4',when(r.stamp)+' · '+r.heading),btn('核对记录',()=>sourceOf(r),'flat')),deepRows(facts))
   if(r.personal.memo)card.append(el('p',r.personal.memo,'memo'))
   records.push(card)
  }
  group('历次核对结果',...records)
 }
 const history=[...b.arch].sort((a,b)=>sourceOrder(a.x,b.x))
 if(history.length)group('旧会话与更正',...history.map(({x,t})=>{
  const title=wrap('line',el('h4',x.title),btn('查看会话',()=>visitSession(t,x.title),'flat'))
  const pairs=x.parts.map(([k,v])=>[({当前做法:'当时做法',已有结果:'当时结果',下一步:'当时计划',待核对:'当时待核对'})[k]||k,v])
  return wrap('logDetail',title,el('small',x.dates.join('、')+(x.pending?' · 待合入':' · 历史记录'),'meta'),deepRows(pairs))
 }))
 if(filter.trim().length>1){
  const ranked=sections.slice(1).map(({section})=>[...section.children].slice(1)).flat().map(n=>({n,score:textScore(n.textContent)})).sort((a,b)=>b.score-a.score)
  const hit=ranked[0]
  if(hit?.score>=4&&hit.score>textScore(pairs.flat().join(' '))){
   const label=hit.n.querySelector('h3,h4')?.textContent||'匹配的记录'
   box.append(btn('找到相关细节 · '+label,()=>hit.n.scrollIntoView({block:'start'}),'matchJump'))
  }
 }
 if(sections.length)box.append(sections[0].section)
 if(b.steps.length){
  const extra=wrap('moreExamples')
  addCase(b,extra)
  box.append(fold('再看一个例子 · '+b.steps[0],extra))
 }
 for(const {section} of sections.slice(1))box.append(section)
}

function openBook(b,view=''){
 bookId=b.key
 const section=$('details'),rows=b.ids.map(i=>rowMap[i]),notes=ordered(rows.filter(r=>r.kind==='会话摘要'))
 const rules=rows.filter(r=>r.kind!=='会话摘要')
 const applying=scope==='review'||scope==='done'||mode==='open'||mode==='done'
 const designs=designItems(b)
 if(!view&&scope==='search'&&filter&&b.arch.some(({x})=>plain(x.title).includes(plain(filter)))&&!plain(b.name).includes(plain(filter)))view='history'
 if(!view)view=applying?'progress':(designs.length&&filter&&(manualNumber()||/看图|设计图|图稿|定稿/.test(filter))?'design':'guide')
 if(view==='design'&&!designs.length)view='guide'
 readingView=view
 for(const button of $('list').children){button.classList.toggle('active',button.dataset.book===bookId);button.setAttribute('aria-current',button.dataset.book===bookId?'true':'false')}
 const box=wrap('content reader article')
 section.replaceChildren(box);section.scrollTop=0
 const project=byId[b.scope].name
 const fromEvent=returnEvent?.x.book===b.key&&scope===b.scope?returnEvent:null
 if(!fromEvent)returnEvent=null
 const where=fromEvent?btn('‹ 回到项目历程',()=>backToEvent(fromEvent.t,fromEvent.x),'flat'):b.scope==='global'?el('span','跨项目通用'):btn(scope===b.scope?'‹ 返回手册目录':'‹ '+project+'  /  手册目录',()=>{returnKey=b.key;manualHome(b.scope,'catalog')},'flat')
 readerTitle(box,b.name,where,b.started?(b.origin==='会话'?'首次记录 ':'入库 ')+dateText(b.started):'')
 if(b.historyOnly){
  box.append(eventCard(b.arch[0],true),btn('回到项目历程',()=>backToEvent(b.arch[0].t,b.arch[0].x),'flat'))
  return
 }
 const tabs=wrap('readtabs')
 for(const [k,label] of [['guide','操作与规则'],['design','设计图稿 '+designs.length],['progress',b.open.length?'进度 · 待核对 '+b.open.length:'进度与核对'],['history','历史与更正'],['source','全部依据']]){
  if(k==='design'&&!designs.length)continue
  if(k==='history'&&!b.arch.length&&!notes.length)continue
  const t=btn(label,()=>openBook(b,k),view===k?'active':'');t.setAttribute('aria-pressed',String(k===view));tabs.append(t)}
 box.append(tabs)
 if(b.changed&&!b.steps.length)box.append(el('p','原记录已更新，旧讲解已收起。','notice'))
 if(view==='guide'&&b.focus)box.append(focusLine(b))
 else if(view==='guide'&&!b.changed&&b.lead)box.append(el('p',b.lead,'standfirst'))
 if(view==='design')makeDesign(b,box)
 else if(view==='guide'){
  const glossary=new Map(rows.flatMap(r=>r.terms))
  const entries=partsOf(b).filter(({x})=>x.id[0]!=='d')
  const priority=x=>({'s':0,'a':1,'b':2,'g':3})[x.id[0]]
  entries.sort((a,b)=>textScore(fieldText(b.x))-textScore(fieldText(a.x))||priority(a.x)-priority(b.x)||+a.x.id.slice(1)-(+b.x.id.slice(1)))
  const ordinary=rules.filter(r=>!r.manual.length)
  fullGuide(b,box,entries,ordinary,notes,designs)
  if(b.open.length)box.append(btn('查看 '+b.open.length+' 项待核对内容',()=>openBook(b,'progress'),'readFull'))
  if(glossary.size)box.append(disclosure('术语解释',[...glossary]))
  const related=b.links.map(k=>bookMap[k]).filter(Boolean)
  if(related.length){
   const line=wrap('more');line.append(el('h3','相关主题'))
   for(const other of related)line.append(btn((other.scope!==b.scope?byId[other.scope].name+' · ':'')+other.name,()=>enterBook(other.key),'flat'))
   box.append(line)}
 }else if(view==='progress'){
  const jobs=wrap('progressRows')
  const pending=()=>{
   if(!b.open.length)return
   jobs.append(el('h3','待核对 · '+b.open.length+' 项','sectionTitle pendingTitle'))
   for(const id of b.open){
    const r=rowMap[id]
    jobs.append(wrap('job todo',el('b',r.heading),el('p',r.why),wrap('buttons',btn('查看依据',()=>sourceOf(r),'flat'),btn('记录核对结果',()=>statusMark(r),'primary')))) }}
  const done=()=>{
   if(!b.done.length)return
   jobs.append(el('h3','已完成 · '+b.done.length+' 项','sectionTitle checkedTitle'))
   for(const x of b.done){
    const buttons=wrap('buttons')
    for(const [i,id] of x.refs.entries())buttons.append(btn(i?'补充依据':'查看依据',()=>sourceOf(rowMap[id]),'flat'))
    if(x.manual)buttons.append(btn('重新核对',()=>statusMark(rowMap[x.refs[0]])))
    jobs.append(wrap('job checked',el('b',rowMap[x.refs[0]].heading),el('p',x.text),buttons))}}
  if(scope==='done'||mode==='done'){done();pending()}else{pending();done()}
  if(!jobs.children.length)jobs.append(el('p','没有单独标记的完成或待核对事项。规则说明的是操作要求，执行结果需要另行核实。','info'))
  box.append(jobs)
  if(notes.length){box.append(el('h3','各次会话记录 · 由新到旧','sectionTitle'));for(const r of notes)box.append(progressNote(r))}
  if(rules.some(r=>noteValue(r,'验收'))){
   box.append(el('h3','怎么判断是否做对','sectionTitle'))
   box.append(readingRows(rules.map(r=>[r.heading,noteValue(r,'验收')])))}
 }else if(view==='history'){
  historyBlock(b,box)
  if(notes.length)box.append(el('h3','保存过的工作进度','sectionTitle'))
  for(const r of [...notes].reverse())box.append(progressNote(r))
 }else{
  if(!b.changed&&b.lead)box.append(el('p',b.lead,'standfirst'))
  for(const r of ordered(rows)){
   const block=wrap('sourceRow')
   block.append(wrap('line',el('h3',r.heading),btn('查看与管理',()=>sourceOf(r),'flat')),el('div',r.kind+'  /  '+when(r.stamp),'meta'),fieldSheet(r.facts))
   box.append(block)}
  sessionLinks(box,b)
 }
 directory(view,box)
 endpoints(b,box)
}

function collection(){
 let p=scope==='global'?null:byId[scope],source=subset(scope),acts=[]
 if(p)acts.push(btn('修改显示名',()=>rename(p)),btn('存储位置',()=>locationInfo(p)))
 if(scope==='global')acts.push(btn('新增通用习惯',()=>edit('add'),'primary'))
 if(scope==='sources')acts.push(btn('‹ 返回整篇说明',backBook,'flat'))
 const cats=[...new Set(source.map(category))]
 if(!cats.includes(kind)&&kind!=='待核对')kind=''
 const project=scope==='sources'?null:projectFilter(source,()=>{kind='';start=0;selected='';listOnly=true;collection()})
 if(project&&libraryScope)source=source.filter(r=>r.scope===libraryScope)
 const choices=[...new Set(source.map(category))]
 if(!choices.includes(kind))kind=''
 const type=choices.length>1?paneFilter([['','所有类别'],...choices.map(k=>[k,k])],kind,k=>{kind=k;start=0;selected='';listOnly=true;collection()},'按类别筛选'):null
 let rows=source.filter(r=>!kind||(kind==='待核对'?r.why:category(r)===kind))
 if(scope==='dupes')rows.sort((a,b)=>a.match.localeCompare(b.match))
 else rows.sort((a,b)=>Number(!!b.personal.star)-Number(!!a.personal.star)||b.stamp.localeCompare(a.stamp)||a.heading.localeCompare(b.heading,'zh-CN'))
 start=Math.min(start,Math.max(0,Math.floor((rows.length-1)/30)*30))
 if(selected&&rows.some(r=>r.id===selected))start=Math.floor(rows.findIndex(r=>r.id===selected)/30)*30
 let list=wrap('');list.id='list'
 let right=el('section');right.id='details'
 let sliced=rows.slice(start,start+30)
 for(const r of sliced){
  let b=btn('',()=>{detail(r).catch(error);changePane(false)});b.dataset.id=r.id
  b.append(el('div',(r.personal.star?'★  ':'')+r.project+(r.stamp?'  ·  '+stampDay(r.stamp):''),'listMeta'),el('strong',r.heading),el('span',r.personal.memo||r.summary,'excerpt'))
  if(r.why)b.append(pill('待核对','amber'))
  list.append(b)}
 let foot=el('footer','','line'),prev=btn('上一页',()=>{selected='';start-=30;collection()}),next=btn('下一页',()=>{selected='';start+=30;collection()})
 prev.disabled=start===0;next.disabled=start+30>=rows.length
 foot.append(el('span',(rows.length?start+1:0)+'–'+(start+sliced.length)+' / '+rows.length),wrap('buttons',prev,next))
 workspace(title(scope),rows.length+' 条',list,right,[project,type],acts,rows.length>30?foot:null,!!rows.length&&listOnly)
 if(!rows.length){
  const state=({dupes:['没有重复内容','同一知识库内暂时没有符合合并条件的记录。'],stars:['暂无收藏','在记录详情中点「收藏」，即可在这里快速找回。'],trash:['回收站为空','移除的记录可在这里恢复。'],expired:['暂无过期记录','停止日常读取的过期记录会显示在这里。']})[scope]||['没有可显示的记录','请切换筛选条件。']
  emptyReader(...state,btn('打开主题知识库',()=>go('all'),'flat'));return}
 detail(sliced.find(r=>r.id===selected)||sliced[0]).catch(error)}


function disclosure(name,parts){
 let box=el('details'),dl=el('dl')
 box.append(el('summary',name),dl)
 for(const [k,v] of parts)if(v)dl.append(el('dt',k),el('dd',v))
 return box}
async function detail(item){
 let serial=++seq
 selected=item.id
 for(const b of $('list').children)b.classList.toggle('active',b.dataset.id===selected)
 let section=$('details');positionList($('list'));section.replaceChildren(el('p','正在读取记录…','info'))
 let r=await api('details',refs(item))
 if(serial!==seq||!section.isConnected)return
 section.scrollTop=0
 let box=wrap('content reader article rawRecord'),isTrash=r.stage==='回收站',global=r.scope==='global',p=byId[r.scope]
 section.replaceChildren(box)
 let status=r.stage||(r.kind==='会话摘要'?'已保存':'通用')
 let title=wrap('line',el('div',category(r)+' · '+status,'meta'))
 if(r.active)title.append(btn(r.personal.star?'★ 已收藏':'☆ 收藏',()=>mark(r,'star'),'flat'))
 if(scope==='sources')box.append(btn('‹ 返回整篇说明',backBook,'mobileReturn flat'))
 title.classList.add('readerPath')
 box.append(title,el('h2',r.heading),el('p',(!r.active?'已停止日常读取':global?'全局通用':r.project)+(r.stamp?'　·　'+when(r.stamp):''),'scope'))
 if(r.book&&bookMap[r.book]){
  const b=bookMap[r.book]
  box.append(btn('阅读整篇 · '+b.name+' ›',()=>enterBook(b.key),'flat'))
  for(const x of b.done)if(x.refs.includes(r.id))box.append(el('p','已完成 · '+x.text,'slab green'))}
 if(r.why&&r.active)box.append(el('p','待核对 · '+r.why,'callout'))
 if(r.personal.memo)box.append(el('p','我的备注\n'+r.personal.memo,'memo'))
 box.append(fieldSheet(r.parts))
 pictureGrid((r.manual||[]).map(x=>({r,x})),box)
 if(r.terms.length)box.append(disclosure('看不懂的词（'+r.terms.length+'）',r.terms))
 box.append(disclosure('查看原文和出处',[['原始项目名',p.original],['标题',r.title],...Object.entries(r.fields)]))
 let actions=wrap('buttons actions')
 if(r.active){
  actions.append(btn(r.personal.memo?'编辑备注':'写备注',()=>memo(r)))
  if(r.kind!=='候选习惯')actions.append(btn(r.why?'标记这项已完成':'加入待核对',()=>statusMark(r)))}
 if(r.stage!=='需核对'&&r.kind!=='候选习惯'){
  if(isTrash)actions.append(btn('恢复',()=>edit('restore',r),'primary'))
  else{
   actions.append(btn('编辑原记录',()=>edit('edit',r)),btn('删除',()=>edit('delete',r),'negative'))
   if(scope==='dupes'){
    if(keeper&&keeper.id!==r.id&&keeper.match===r.match)actions.append(btn('合并到保留项',()=>edit('merge',keeper,r),'primary'))
    else actions.append(btn('保留此条',()=>{keeper=r;detail(r).catch(error)}))
    if(keeper)box.append(el('p','将保留「'+keeper.title+'」。请选择相同内容的另一条。','callout'))}}}
 box.append(actions)
 if(!p.canWrite)box.append(el('p','此窗口可以收藏和写备注。编辑或删除原记录，请检查本地资料库的写入权限。','info'))
}
function render(){
 $('body').classList.remove('libraryView','subView')
 seq++
 $('crumb').textContent=byId[scope]&&scope!=='global'?'项目手册  /  '+title(scope):scope==='home'?'我的电脑  /  空间概览':'记忆空间  /  '+title(scope)
 $('warning').textContent=data.warnings.join(' · ')
 nav()
 if(scope==='manuals')desk()
 else if(scope==='home'||scope==='storage')overview()
 else if(scope==='sessions')sessionPage()
 else if(['all','ui','done','review','search'].includes(scope)||byId[scope])books()
 else if(scope==='sources'&&!bookMap[bookId])go('all')
 else collection()
 window.scrollTo(0,0)}
async function refresh(msg=''){
 const request=++refreshId,newdata=await api('space')
 if(request!==refreshId)return
 data=newdata;bookMap=Object.fromEntries(data.books.map(b=>[b.key,b]));rowMap=Object.fromEntries(data.rows.map(r=>[r.id,r]));projects=data.projects.filter(x=>x.id!=='global');byId=Object.fromEntries(data.projects.map(x=>[x.id,x]))
 indexHistory()
 prepareIndex()
 if(!byId[scope]&&!sections[scope])scope='manuals'
 render();if(msg)say(msg)}
function popup(title,lines,confirm,fn){
 $('cancel').setAttribute('aria-label','关闭弹窗');$('modal').setAttribute('aria-labelledby','action');$('confirm').classList.toggle('removeConfirm',title==='移入回收站');$('action').textContent=title;$('info').replaceChildren(...lines.map(x=>el('p',x)))
 $('confirm').textContent=confirm||'知道了';$('back').hidden=!fn;$('inputs').replaceChildren();$('err').textContent=''
 saveFn=fn;$('modal').showModal()}
function field(k,label,v='',limit=200){
 let l=el('label',label),inp=el('textarea');inp.name=k;inp.rows=limit<=60?1:v.length>60?4:2;inp.maxLength=limit;inp.value=v
 const meter=el('small','','remaining')
 inp.setAttribute('aria-label',label);meter.setAttribute('aria-hidden','true')
 const update=()=>{meter.textContent=inp.value.length+' / '+limit}
 inp.addEventListener('input',update);update()
 l.append(meter,inp);$('inputs').append(l);return inp}
function help(){
 popup('怎样使用记忆空间',[
 '先打开项目手册，按章阅读。切换进度与待办可看整本项目，切到会话与更正能追溯每次决定。',
 '点左边的项目，再选一篇题目。先看开头的结论和「具体做法」。想查某个词，按 ⌘ K 或 Ctrl K，输入表名、字段或完整问题。',
 '「进度与核对」看哪些已做完、哪些还缺证据。「历史与更正」看过去怎样调整。「全部依据」逐条查看和管理。举例只用于解释算法。',
 '搜索结果优先列出相关段落。带「历史记录」的是过去某次的情况，请对照最近的核实日期。',
 '橙色标注还缺什么，绿色标注已经完成的部分。每个主题下面可以继续查看关联内容。',
 '同一项目内，标题与现有主题或条目完全对应的新记录会自动关联。没有明确归属的先作为新资料单列。',
 '全局记忆适合「报表用中文」之类的通用要求。项目中的规则只属于对应项目，浏览不会把它们用到别处。',
 '收藏便于快速找回，写备注可以把术语换成自己的话。核对完成时需要填写实际结果。完成状态仅保存在本地管理页，不改正式知识库。',
 '编辑原记录会改变后续读取的内容。删错可以从回收站恢复。去重仅列出同一个库中类型、状态和字段相同的候选项，不会自动删除。',
 '资料保留在本机。请用右上角的刷新按钮，勿转发私有地址。关闭后双击本地启动文件即可重新进入。'
 ])}
async function locationInfo(p){
 const info=await api('location',{scope:p.id})
 popup(p.name,['占用 '+bytes(p.bytes)+'。其中有 '+p.items+' 条知识或习惯、'+p.notes+' 份目标摘要。','请在文件管理器中打开以下位置。',info.folder,'可以直接在本页面查阅和整理。每个项目有独立文件，请勿手动编辑或删除文件。'])}
async function mark(r,type,value){
 await api('mark',{...refs(r),type,value,before:r.personal})
 await refresh(type==='memo'?'备注已保存':type==='star'?(r.personal.star?'已取消收藏':'已收藏'):(type==='finish'?'结果已保存到已完成':'已加入待核对'))}
function memo(r){
 popup('用自己的话做个备注',[r.heading,'只在这个管理页显示，不改变原文或自动读取。清空后保存可以移除。'],'保存备注',f=>mark(r,'memo',f.memo.trim()))
 field('memo','我的备注',r.personal.memo||'').focus()}
function rename(p){
 popup('修改项目显示名',['原名称为 '+p.original,'只改页面上显示的名字，不改文件夹和项目归属。清空后恢复默认显示名。'],'保存名称',async f=>{
  let alias=f.alias.trim()
  await api('mark',{type:'alias',scope:p.id,value:alias===p.default?'':alias,before:p.alias?{alias:p.alias}:{}})
  await refresh('显示名已更新')})
 field('alias','显示名',p.name,36).select()}
function edit(op,r,other){
 let s=r?.scope||'global',p=byId[s]
 if(!p?.canWrite){popup('怎样修改原记录',['当前预览窗口没有写入这个资料库的权限。','请检查本地资料库的写入权限。','收藏、备注和标记待核对仍可直接在本页使用。']);return}
 let title={add:'新增通用习惯',edit:'编辑原记录',delete:'移入回收站',restore:'恢复记录',merge:'合并重复项'}[op]
 let lines=[p.name+(r?' · '+r.title:'')]
 if(op==='add')lines.push('保存后，所有项目都可以参考这条习惯。')
 if(op==='edit')lines.push('保存会改变之后读取的内容。如果只是想写自己的理解，请改用「写备注」。')
 if(op==='delete')lines.push('移除后不再用于日常回读。误删可以在回收站恢复。')
 if(op==='restore')lines.push('恢复后会重新出现在原来的资料库。')
 if(op==='merge')lines.push('保留「'+r.title+'」\n'+r.summary,'把「'+other.title+'」移入回收站\n'+other.summary)
 if(r?.kind==='会话摘要')lines.push('如果属于当前摘要，对应的会话记忆也会一起更新。')
 popup(title,lines,op==='edit'?'确认保存':title,async values=>{
  let payload={scope:s,op,confirmed:true,rows:r?[refs(r)]:[]}
  if(op==='edit')payload.fields=values
  if(op==='add'){payload.title=values.title;payload.body=values.body}
  if(other){payload.fields=r.fields;payload.rows.push(refs(other))}
  await api('change',payload);keeper=null;await refresh('已完成，列表已刷新')})
 if(op==='add'){field('title','在哪些情况下用', '',60);field('body','以后怎么做')}
 if(op==='edit')for(let [k,v] of Object.entries(r.fields))field(k,fieldLabel(k,r),v,r.kind==='项目规则'?100:200)}
$('form').onsubmit=async e=>{e.preventDefault();if(busy)return
 if(!saveFn){$('modal').close();return}
 busy=true;$('confirm').disabled=true
 try{await saveFn(Object.fromEntries(new FormData(e.target)));$('modal').close()}
 catch(e){$('err').textContent=e.message}
 finally{busy=false;$('confirm').disabled=false}}
$('cancel').onclick=$('back').onclick=()=>{if(!busy)$('modal').close()}
$('help').onclick=help
$('menu').onclick=()=>$('frame').classList.toggle('open')
$('refresh').prepend(icon('refresh',16));$('refresh').onclick=()=>refresh('已重新读取本机资料').catch(error)
$('lens').append(icon('search',17));$('search').oninput=()=>{
 if(!data)return
 filter=$('search').value.trim()
 if(!filter){go(prevScope);return}
 if(scope!=='search')prevScope=scope
 scope='search';libraryScope='';listOnly=true;bookId='';mode='';kind='';selected='';start=0;keeper=null;render()}
document.addEventListener('keydown',e=>{if($('modal').open||$('photo').open)return
 if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();$('search').select()}
 if(e.key==='Escape'){
  if($('frame').classList.contains('open')){$('frame').classList.remove('open');return}
  if(scope==='search')go(prevScope)}})
$('close').onclick=async()=>{sessionStorage.removeItem('access');try{await api('close')}finally{document.body.replaceChildren(el('p','已关闭本地记忆空间。下次可双击「Reader」打开。','empty'));window.close()}}
refresh().catch(error)


})();
