// Run with node tests/test_chronology.cjs. This only loads pure reader helpers.
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const source = fs.readFileSync(process.argv[2] || path.join(__dirname, '../reader/app.js'), 'utf8')
const start = source.indexOf('const inProject='), end = source.indexOf('function eventCard(')
assert(start > 0 && end > start)
const event = (day,line,book='')=>({
  title:'Example',dates:[day],refs:[line],parts:[['适用范围','项目历程 · 示例']],book
})
const d='2025-01-02', first='2025-01-01'
const data={books:[],sessions:[
 {scope:'A', key:'one', sections:[event(d,20),event(first,13,'present'),event(first,4)]},
 {scope:'B', key:'two', sections:[event(d,26)]}
]}
const byId={A:{topics:1},B:{topics:0}},bookMap={}
const ctx={data,projects:[],byId,bookMap,rowMap:{a:{stamp:'2025-02-03T10:00:00Z'}},plain:s=>s}
vm.runInNewContext(source.slice(start,end),ctx)
ctx.indexHistory()
ctx.indexHistory()
assert.equal(data.books.length,3)
assert.equal(byId.A.topics,3)
assert(data.books.every(b=>b.historyOnly && !b.ids.length))
assert.deepEqual(Array.from(ctx.projectEvents('A'),a=>a.x.refs[0]),[4,13,20])
assert.equal(ctx.projectEvents('B').length,1)
const item={name:'Example',ids:['a'],arch:[{x:event(first,1)}]}
ctx.dateBook(item)
assert.equal(item.started,first)
assert.equal(item.origin,'会话')
item.arch=[]
ctx.dateBook(item)
assert.equal(item.started,'2025-02-03')
assert.equal(item.origin,'入库')
assert(ctx.chronOrder(item,{started:''})<0)
assert.equal(vm.runInNewContext("historyText('2025年1月2日')",ctx),d)
assert.equal(vm.runInNewContext("historyText('2025.01.02')",ctx),d)
console.log('PASS timeline, stable numbering, project isolation, dates, fallback and read-only history')

data.projects=[]
data.sessions.push({scope:'C',project:'Example',key:'three',sections:[
 {title:'Past decision',dates:[d,first],refs:[8,6],parts:[['当前做法','Test']],book:''}
]})
ctx.indexHistory()
assert.equal(ctx.projectEvents('C').length,1)
assert.equal(ctx.projectEvents('C')[0].x.dates[0],first)
assert.equal(byId.C.topics,1)
