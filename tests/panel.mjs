import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { dashboard, filterData, verifiedTarget, canAnswer, ideaProblem, referenceLabel, syncSummary, referenceLink } from '../herdr/mods/ork-codex/model.js'
const worker = {verified:true, terminal:"t4",project:"ui",task_id:"job"}
const decision = {id:"d", revision:1, status:"open",question:"Check?", task_id:"job",options:[{id:"1",label:"Ya"}]}
function panel(revision=2, status="open") {
  return JSON.stringify({revision, projects:[], workers:[worker], tasks:[{id:"job",title:"Check",attempt_id:"owner",project:"ui",state:"running"}],
   decisions:[{...decision,status}],ideas:[],history:[],items:[],coordinator:null})
}
test('stale snapshot',()=>assert.throws(()=>dashboard(panel(2),3)))
test('terminal replaced',()=>{
  const data = dashboard(panel())
  assert.equal(verifiedTarget(data,{...worker,attempt_id:"owner"}),true)
  assert.equal(verifiedTarget(data,{...worker,attempt_id:"old"}),false)
})
test('question already forwarded',()=>{
  const data=dashboard(panel(3,"forwarded"))
  assert.equal(canAnswer(data,decision,decision.options[0]),false)
  assert.equal(filterData(data,"ui","").answered.length,1)
  assert.equal(filterData(data,"api","").answered.length,0)
})
test('question changed',()=>{
  assert.equal(canAnswer(dashboard(panel()),{...decision,revision:3},decision.options[0]),false)
  assert.equal(canAnswer(dashboard(panel()),decision,decision.options[0]),true)
})
test('inactive ideas and untrusted input',()=>{
  assert.equal(ideaProblem('Cek alur simpan'),"")
  assert.ok(ideaProblem('token=example'))
  assert.ok(ideaProblem('Two\nlines'))
})

const item = {source:'gitlab', scope:'team/app', external_id:'!31', title:'$(example) && echo "test"',
  url:'https://example.invalid/31', updated_at:'2026-12-28T00:00:00Z'}
const counts = {open:3, changed:2, removed:1}
const summary = {...counts, sources:[{source:'gitlab', scope:'private-scope', ...counts}]}

test('source filter combines with search and leaves decisions and ideas alone', () => {
  const data = dashboard(panel())
  data.items = [item, {...item, source:'GitHub', external_id:'#41'}, {...item, source:'clickup', external_id:'cu-2'}]
  data.ideas = [{text:'Check'}]
  data.decisions.push({...decision, id:'d2', status:'answered'})
  assert.equal(referenceLabel(item), 'GitLab · team/app · !31')
  assert.equal(filterData(data, '', '').items.length, 3)
  for (const ref of data.items) {
    const f = filterData(data, '', '', ref.source.toLowerCase())
    assert.deepEqual(f.items, [ref])
    assert.equal(f.open.length, 1)
    assert.equal(f.answered.length, 1)
    assert.deepEqual(f.ideas, data.ideas)
  }
  assert.deepEqual(filterData(data, '', 'TEAM', 'gitlab').items, [item])
  assert.deepEqual(filterData(data, '', '!31', 'github').items, [])
  assert.deepEqual(filterData(data, 'ui', '', 'gitlab').items, [])
})

test('sync notice only includes validated totals', () => {
  assert.equal(syncSummary(JSON.stringify(summary)), 'Sinkronisasi selesai. 3 terbuka, 2 berubah, 1 dihapus.')
  for (const bad of [{}, {...summary, open:'secret'}, {...summary, removed:-1}, {...summary, sources:[{}]}]) {
    assert.throws(() => syncSummary(JSON.stringify(bad)))
  }
})

// Resolve only native imports to these in-memory doubles. Exercise the real button handlers offline.
export class View {}
export const checking = () => false, home = () => '/mock', theme = () => ({}), settings = () => ({})
export const watchFolder = assert.fail, window = assert.fail
export let run = assert.fail, layout = assert.fail, props = () => ({})
const overlays = []
export const openOverlay = spec => { overlays.push(spec); return "dialog" }
export const closeOverlay = id => overlays.push({closed:id})
export const InputState = {}, ScrollHandle = {}, Input = {new: element}
export const Textarea = {new: element}, TextareaState = {new: ({value=""}) => ({
  value: () => value, set_value(v) { value = v }, on() {}, focus() {}, blur() {}, release() {},
})}
export const div = element, svg = element, h_flex = element, v_flex = element
export let agents = () => [], focused = () => null
export let exec, pickFolder = assert.fail
const hostValues = new Map(), notifications = []
export const shared = key => hostValues.get(key)
export const setShared = (key, value) => hostValues.set(key, value)
export const notify = notification => notifications.push(notification)
const clicks = new Map(), texts = [], tooltips = [], labels = []
// GPUI consumes an element when it becomes a child. Late edits fail during native rendering.
const attached = new WeakSet()
function element() {
  let id
  const el = new Proxy({}, {get: (_, name) => (value, apply) => {
    if (name === 'child' || name === 'children') {
      assert.ok(!attached.has(el), 'Cannot append to an element already attached to its parent')
      for (const child of name === 'child' ? [value] : value) {
        if (child && typeof child === 'object') attached.add(child)
      }
    }
    if (name === 'id') id = value
    if (name === 'on_click') clicks.set(id, value)
    if (name === 'child' && typeof value === 'string') texts.push(value)
    if (name === 'tooltip') tooltips.push(value)
    if (name === 'accessibility_label') labels.push(value)
    if (name === 'when' && value) apply(el)
    return el
  }})
  return el
}

async function createPanel(tab, data = {}) {
  const hooks = registerHooks({resolve(name, context, next) {
    if (['herdr', 'gpui-kit', 'gpui-base'].includes(name)) return {url:import.meta.url, shortCircuit:true}
    return next(name, context)
  }})
  let view
  try {
    const {default: Panel} = await import('../herdr/mods/ork-codex/main.js')
    view = new Panel()
  } finally {
    hooks.deregister()
  }
  const field = {value: () => '', blur() {}}
  Object.assign(view, {tab, search:field, idea:field, projectAlias:{...TextareaState.new({}), set_selected_range(){}}, project:'', inboxSource:'', limit:40, width:402,
    data:dashboard(JSON.stringify({...JSON.parse(panel()), ...data}))})
  if (tab === "Inbox" || tab === "Kanban") {
    view.overlay = "dialog"
    view.width = 1080
  }
  function render() {
    clicks.clear()
    texts.length = 0
    tooltips.length = 0
    labels.length = 0
    view.render()
  }
  return {view, render}
}

test('Ork button lives outside the sidebar, follows native visibility and never loads a dashboard', async t => {
  const tree = JSON.parse(readFileSync(new URL('../herdr/layouts/ork-codex.json', import.meta.url)))
  const work = tree.children.find(node => node.id === 'work')
  const bar = work.children.find(node => node.id === 'work-header')
  const button = bar.children.find(node => node.id === 'ork-toggle')
  assert.equal(bar.children[0].content.mod, 'sheet-tabs')
  assert.equal(button.content.mod, 'ork-codex')
  const sheet = work.children.find(node => node.id === 'work-body').children.find(node => node.id === 'sheet')
  const sidebar = sheet.children.find(node => node.id === 'ork-codex')
  const old = {run, layout, props}
  t.after(() => { run = old.run; layout = old.layout; props = old.props })
  props = () => button.content.props
  layout = () => tree
  const calls = []
  run = (cmd, args) => {
    calls.push([cmd, args])
    assert.deepEqual(args, {id:'ork-codex'})
    sidebar.hidden = !sidebar.hidden
  }
  const {view,render} = await createPanel('Board')
  const reads = []
  const previousExec = exec
  t.after(() => { exec = previousExec })
  exec = async (_,args) => {reads.push(args); return {code:1}}
  let pending
  const cx = {spawn(fn){pending=fn(cx)},notify(){},timer:{every(ms){assert.equal(ms,10000)}}}
  view.init({}, cx)
  await pending
  assert.deepEqual(reads, [['monitor', '--reap-finished']])
  overlays.length = 0
  render()
  assert.deepEqual(texts, ['Inbox','Kanban','Ork'])
  for (const tab of ['Inbox','Kanban']) {
    clicks.get('open-'+tab)(null,cx)
    assert.deepEqual(overlays.at(-1), {mod:'ork-codex', kind:'dialog',width:0.89,height:0.87,props:{part:tab}})
  }
  for (const label of ['Tutup sidebar Ork', 'Buka sidebar Ork']) {
    render()
    assert.ok(texts.includes('Ork') && labels.includes(label) && tooltips.includes(label))
    assert.ok(!clicks.has('refresh'))
    clicks.get('ork-toggle')(null,{notify(){}})
  }
  assert.equal(sidebar.hidden, false)
  assert.deepEqual(calls.map(([cmd]) => cmd), ['layout.toggle','layout.toggle'])
})

test('Icon refresh only updates the local dashboard, and the close button works while busy', async t => {
  const {view, render} = await createPanel('Board')
  const old = run
  t.after(() => { run = old })
  const commands = []
  run = (...args) => commands.push(args)
  const cx = {notify(){}}
  const reads = []
  view.sync = (...args) => reads.push(args)
  render()
  assert.ok(!texts.includes('Segarkan'))
  assert.ok(labels.includes('Segarkan') && tooltips.includes('Segarkan'))
  clicks.get('refresh')(null,cx)
  assert.deepEqual(reads, [[cx]])
  view.busy = true
  render()
  assert.ok(!clicks.has('refresh'))
  clicks.get('ork-hide')(null,cx)
  assert.deepEqual(commands, [['layout.hide', {id:'ork-codex'}]])
})

const projects = [
  {alias:'ui', root:'/repos/antarmuka'},
  {alias:'api', root:'/repos/layanan'},
]
const addFolder = 'ork project add alias /path/folder --no-git'
const martina = 'Martina [FE]', bea = 'Bea González [QA]'
const named = {
  projects,
  coordinator:{display_name:'Claudia', terminal:'t1', verified:true},
  workers:[{...worker, display_name:martina}, {...worker, task_id:'tests', project:'api', terminal:'t5', display_name:bea}],
  tasks:[
    {id:'job', title:'Ubah menu', project:'ui', state:'running', terminal:'t4', attempt_id:'owner', display_name:martina, job:'FE'},
    {id:'tests', title:'Uji data', project:'api', state:'testing', terminal:'t5', display_name:'Bea González', job:'QA'},
  ],
  decisions:[decision, {...decision, id:'done', task_id:'tests', status:'answered', answer:'1'}],
  history:[
    {task_id:'job', kind:'running', summary:'Mulai'},
    {task_id:'tests', kind:'review', summary:'Hasil', display_name:'Peninjau'},
    {kind:'start', summary:'Siap', display_name:'Claudia'},
  ],
}

test('Names and roles stay searchable across tasks, workers, decisions and history with project filters', async () => {
  const {view} = await createPanel('Board', named)
  const data = view.data
  for (const query of ['mArTiNa', 'fe']) {
    const f = filterData(data, 'ui', query)
    assert.deepEqual(f.tasks.map(t => t.id), ['job'])
    assert.deepEqual(f.workers.map(w => w.terminal), ['t4'])
    assert.deepEqual(f.open, [decision])
    assert.deepEqual(f.history, [named.history[0]])
    assert.equal(filterData(data, 'api', query).tasks.length, 0)
  }
  for (const query of ['GONZÁLEZ', 'qa']) {
    const f = filterData(data, '', query)
    assert.deepEqual(f.tasks.map(t => t.id), ['tests'])
    assert.deepEqual(f.workers.map(w => w.terminal), ['t5'])
    assert.deepEqual(f.answered, [named.decisions[1]])
  }
  assert.deepEqual(filterData(data, '', 'peninjau').history, [named.history[1]])
  assert.deepEqual(filterData(data, '', 'claudia').history, [named.history[2]])
  assert.deepEqual(filterData(data, 'ui', 'claudia').history, [])
})

test('Board, agent detail and Kanban retain titles, aliases and terminal routing beneath names', async () => {
  const {view, render} = await createPanel('Board', named)
  const cx = {notify() {}}
  render()
  assert.ok(!clicks.has('tab-Inbox') && !clicks.has('tab-Kanban'))
  for (const value of ['Board', 'History', 'Koordinator global', 'Claudia', 't1', 'ui · t4', 'api · t5']) {
    assert.ok(texts.includes(value), value)
  }
  for (const value of [martina, bea, 'Ubah menu', 'Uji data']) {
    assert.equal(texts.filter(text => text === value).length, 2, value)
  }
  clicks.get('worker-0')(null, cx)
  render()
  assert.deepEqual(view.detail, {id:'job', terminal:'t4'})
  for (const value of ['‹  Board', martina, 'Ubah menu', 'ui', 't4']) assert.ok(texts.includes(value), value)
  assert.ok(clicks.has('peek-t4') && clicks.has('focus-t4') && !clicks.has('focus-t5'))
  clicks.get('back')(null, cx)
  view.overlay = 'dialog'
  view.select('Kanban')
  render()
  for (const value of [martina, bea, 'Ubah menu', 'Uji data', 'ui', 'api']) assert.ok(texts.includes(value), value)
  clicks.get('task-tests')(null, cx)
  render()
  assert.ok(texts.includes('‹  Kanban') && texts.includes(bea) && texts.includes('t5'))
})

test('Inbox attributes open and answered decisions, History prefers the recorded name', async () => {
  const {render} = await createPanel('Inbox', named)
  render()
  for (const value of [martina, 'Ubah menu']) assert.ok(texts.includes(value), value)
  assert.ok(!clicks.has('tab-History') && !clicks.has('ork-hide'))
  clicks.get('mail-answered')(null, {notify() {}})
  render()
  for (const value of [bea, 'Uji data', 'Jawaban · Ya']) assert.ok(texts.includes(value), value)
  clicks.get('close-dialog')(null, {notify(){}})
  assert.deepEqual(overlays.at(-1), {closed:'dialog'})
  const history = await createPanel('History', named)
  history.render()
  for (const value of [martina, 'Peninjau', 'Claudia', 'Mulai', 'Hasil', 'Siap']) assert.ok(texts.includes(value), value)
  assert.ok(!texts.includes(bea))
})

test('History keeps each local metric readable and independent of the project filter', async () => {
  const metrics = {tasks:{done:124,failed:12,blocked:21},avg_task_seconds:263.5,avg_decision_seconds:null,tokens:1500450,
    inbox:{total:45,open:2,by_category:{business:18,technical:7},avg_answer_seconds:null,timed_answers:0},
    code_review:{rounds:61,issues:23,passed:38}}
  const {view, render} = await createPanel('History', {...named, metrics})
  view.width = 320
  view.project = 'ui'
  view.sync = assert.fail
  render()
  for (const text of ['Tugas selesai', '124', 'Gagal', '12', 'Terhambat', '21', '263,5 dtk', '—', '1.500.450']) {
    assert.ok(texts.includes(text), text)
  }
  for (const text of ['Pertanyaan Inbox', '45', 'Teknis', '7', 'Bisnis atau produk', '18', 'Putaran review kode', '61']) {
    assert.ok(texts.includes(text), text)
  }
  assert.ok(texts.includes('Mulai') && !texts.includes('Siap'))
  view.usage = {total_tokens:2030405}
  view.width = 402
  render()
  assert.ok(texts.includes('2.030.405') && !texts.includes('1.500.450'))
  clicks.get('fold-history-summary')(null, {notify(){}})
  render()
  assert.ok(!texts.includes('Terhambat') && texts.includes('Mulai'))
})

test('Legacy and mixed rows keep available identifiers without fabricated names', async () => {
  const {view, render} = await createPanel('Board', {
    tasks:[{...named.tasks[0], display_name:null, job:null}, named.tasks[1]],
    workers:[named.workers[0], {...named.workers[1], display_name:' '}],
  })
  render()
  for (const value of [martina, bea]) assert.equal(texts.filter(text => text === value).length, 2)
  view.data = dashboard(panel())
  render()
  assert.ok(texts.includes('Check') && texts.includes('ui · t4'))
  assert.ok(!texts.some(text => /Claudia|Martina|undefined|null|\[\]/.test(text)))
})

test('An unchanged name and terminal cannot authorize a new attempt', async () => {
  const {view, render} = await createPanel('Board', named)
  let pending
  const cx = {notify() {}, spawn(fn) { pending = fn(cx) }}
  const calls = []
  exec = (path, args) => {
    calls.push([path, args])
    return {code:0, stdout:JSON.stringify({...JSON.parse(panel(3)), ...named, tasks:[{...named.tasks[0], attempt_id:'next'}]})}
  }
  render()
  clicks.get('worker-0')(null, cx)
  render()
  clicks.get('peek-t4')(null, cx)
  await pending
  assert.match(view.message, /Terminal berubah/)
  assert.deepEqual(calls, [['/mock/.local/bin/ork', ['dashboard', '--json']]])
})

test('Board explains manual global startup and one-time registration only when needed', async () => {
  const calls = []
  exec = (...args) => calls.push(args)
  const {view, render} = await createPanel('Board')
  render()
  const add = 'ork project add alias /path/repo'
  assert.ok(texts.includes('Koordinator global') && texts.includes('0 alias aktif'))
  assert.ok(texts.includes('ork start') && texts.some(s => s.includes('dari folder mana pun')))
  assert.ok(texts.includes(add) && texts.includes(addFolder) && texts.some(s => s.includes('sekali saja')))
  view.data.projects = projects
  render()
  assert.ok(texts.includes('ork start') && !texts.includes(add) && !texts.includes(addFolder))
  assert.ok(texts.includes('2 alias aktif') && !texts.includes(projects[0].root))
  view.data.coordinator = {terminal:'t1', verified:false}
  render()
  assert.ok(!texts.includes('ork start') && !texts.includes(add) && !texts.includes('undefined'))
  assert.ok(!clicks.has('focus-t1') && !clicks.has('peek-t1'))
  view.data.coordinator.root = '/home/koordinator'
  view.data.projects = []
  render()
  assert.ok(texts.includes('/home/koordinator') && texts.includes(add) && !texts.includes('ork start'))
  assert.deepEqual(calls, [])
})

test('Coordinator root is informational and cannot authorize a replaced terminal', async () => {
  const coordinator = {...named.coordinator, root:'/home/koordinator'}
  const {view, render} = await createPanel('Board', {projects, coordinator})
  let pending
  const cx = {notify() {}, spawn(fn) { pending = fn(cx) }}
  const calls = []
  exec = (path, args) => {
    calls.push([path, args])
    return {code:0, stdout:JSON.stringify({...JSON.parse(panel(3)), projects, coordinator:{...coordinator, terminal:'t2'}})}
  }
  render()
  assert.ok(texts.includes(coordinator.root) && clicks.has('peek-t1'))
  clicks.get('focus-t1')(null, cx)
  await pending
  assert.match(view.message, /Terminal berubah/)
  assert.deepEqual(calls, [['/mock/.local/bin/ork', ['dashboard', '--json']]])
})

test('Project picker shows only project kind and no registration modes', async () => {
  const folders = projects.map(p => ({...p, kind:'folder', alias:p.alias + '-data', root:p.root + '-data'}))
  const {view, render} = await createPanel('Board', {projects:[...projects, ...folders]})
  view.picking = true
  render()
  assert.ok(!texts.includes('Hanya baca') && !texts.includes('Baca dan tulis'))
  for (const value of ['Git', 'Folder']) {
    assert.equal(texts.filter(text => text === value).length, 2, value)
  }
  assert.ok(clicks.has("add-project") && !texts.includes(addFolder))
  for (const p of folders) assert.ok(texts.includes(p.alias) && texts.includes(p.root))
  clicks.get('project-3')(null, {notify() {}})
  assert.equal(view.project, 'api-data')
})

test('Project registration preserves filters and checks the chosen folder again on save', async t => {
  const old = {exec, pickFolder}
  t.after(() => {exec = old.exec; pickFolder = old.pickFolder})
  const {view,render} = await createPanel('Board',{projects})
  const calls = []
  const root = '/repos/Catatan QA $(test)'
  const saved = {alias:'notes',root,kind:'folder'}
  let pending, path = null, stored = false
  const cx = {notify(){},spawn(fn){pending=fn(cx)}}
  view.project = 'api'
  view.boardSection = 'agents'
  view.limit = 80
  view.search = TextareaState.new({value:'Gemma'})
  pickFolder = async opts => { assert.equal(opts.prompt,'Pilih folder'); return path }
  exec = async (_, args) => {
    calls.push(args)
    if (args[1] === 'inspect') return {code:0,stdout:JSON.stringify({...saved,alias:'Catatan-QA'})}
    if (args[1] === 'add') {stored=true; return {code:0,stdout:JSON.stringify(saved)}}
    return {code:0,stdout:JSON.stringify({...JSON.parse(panel(3)),projects:stored?[...projects,saved]:projects})}
  }
  async function press(id) {
    assert.ok(clicks.has(id),id)
    clicks.get(id)(null,cx)
    await pending
    render()
  }
  render()
  await press('projects')
  await press('add-project')
  await press('pick-folder')
  assert.deepEqual(calls,[])
  assert.ok(!clicks.has('save-project'))
  path = root
  await press('pick-folder')
  assert.equal(view.projectAlias.value(),'Catatan-QA')
  assert.ok(texts.includes('Folder biasa') && texts.some(x=>x.includes('file tersembunyi')))
  const stale = clicks.get('save-project')
  for (const invalid of ['','-alias','tes baru','a'.repeat(81),'api']) {
    view.projectAlias.set_value(invalid)
    render()
    assert.ok(!clicks.has('save-project'),invalid)
  }
  view.projectAlias.set_value('notes')
  stale(null,cx)
  assert.deepEqual(calls,[['project','inspect','--',root]])
  render()
  const save = clicks.get('save-project')
  save(null,cx)
  render()
  assert.ok(texts.includes('Menyimpan…') && !clicks.has('pick-folder') && !clicks.has('cancel-project'))
  save(null,cx)
  await pending
  render()
  assert.deepEqual(calls.slice(1),[['project','add','--no-git','--','notes',root],['dashboard','--json']])
  assert.equal(view.project,'api')
  assert.equal(view.search.value(),'Gemma')
  assert.equal(view.limit,80)
  assert.equal(view.boardSection,'agents')
  assert.ok(texts.includes('notes berhasil ditambahkan. Filter Board tetap api.'))
  assert.ok(texts.indexOf('notes') < texts.indexOf('ui'))
  await press('add-project')
  await press('pick-folder')
  assert.ok(texts.includes('Folder ini sudah terdaftar sebagai notes.') && !clicks.has('save-project'))
  await press('cancel-project')
  assert.equal(view.project,'api')
  assert.ok(view.picking)
})

test('Empty Board offers registration, subfolders need explicit root selection and failed saves remain editable', async t => {
  const old = {exec, pickFolder}
  t.after(() => {exec = old.exec; pickFolder = old.pickFolder})
  const {view,render} = await createPanel('Board')
  const calls = []
  let pending, reply = {parent:'/repo'}
  const cx = {notify(){},spawn(fn){pending=fn(cx)}}
  pickFolder = async () => '/repo/sub'
  exec = async (_,args) => {
    calls.push(args)
    if (args[1]==='inspect') return {code:0,stdout:JSON.stringify(reply)}
    if (args[1]==='add') return {code:1,stderr:'Alias sudah terdaftar dengan konfigurasi lain'}
    return {code:0,stdout:panel(3)}
  }
  async function press(id) {clicks.get(id)(null,cx); await pending; render()}
  render()
  await press('add-project')
  await press('pick-folder')
  assert.ok(!clicks.has('save-project') && texts.includes('/repo'))
  reply={kind:'git',alias:'app',root:'/repo',branch:'main'}
  await press('use-parent')
  assert.ok(texts.includes('Repo Git · main'))
  assert.equal(view.projectAlias.value(),'app')
  await press('save-project')
  assert.deepEqual(calls,[['project','inspect','--','/repo/sub'],['project','inspect','--','/repo'],
    ['project','add','--','app','/repo'],['dashboard','--json']])
  assert.ok(texts.includes('Alias sudah terdaftar dengan konfigurasi lain'))
  assert.ok(view.projectForm && !view.addedProject)
  await press('back-project')
  assert.ok(!view.projectForm && view.picking)
  await press('add-project')
  let resolve
  pickFolder = () => new Promise(r=>{resolve=r})
  clicks.get('pick-folder')(null,cx)
  render()
  clicks.get('cancel-project')(null,cx)
  resolve('/late')
  await pending
  assert.equal(calls.length,4)
  assert.equal(view.projectForm,null)
})

test('Task without a live agent retains name, terminal and full snapshot or Git identifier', async () => {
  const hash = '0123456789abcdef'.repeat(4)
  const report = {base_sha:'folder:' + hash, evidence:[], checks:[], gaps:[]}
  const {view, render} = await createPanel('Board', {
    tasks:[{...named.tasks[0], report}], workers:[], decisions:[],
  })
  view.detail = {id:'job'}
  render()
  assert.ok(texts.includes(martina) && texts.includes('t4 · Tidak ada agen terhubung.'))
  assert.ok(!clicks.has('peek-t4') && !clicks.has('focus-t4'))
  assert.ok(texts.includes('Snapshot · 0123456789ab') && tooltips.includes(report.base_sha))
  assert.ok(!texts.some(text => text.includes('SHA') || text.includes('folder:')))
  view.data.byId.get('job').report.base_sha = hash
  render()
  assert.ok(texts.includes('SHA · 0123456789ab') && tooltips.includes(hash))
  assert.ok(!texts.some(text => text.includes('Snapshot')))
})

test('Project picker shows roots, and drops a removed alias only on a valid refresh', async () => {
  const {view, render} = await createPanel('Board', {projects})
  const calls = []
  let pending, snapshot
  const cx = {notify() {}, spawn(fn) { pending = fn(cx) }}
  exec = (path, args) => {
    calls.push([path, args])
    return {code:0, stdout:JSON.stringify(snapshot)}
  }
  render()
  clicks.get('projects')(null, cx)
  render()
  for (const text of ['2 alias aktif', ...projects.flatMap(p => [p.alias, p.root])]) {
    assert.ok(texts.includes(text), text)
  }
  clicks.get('project-1')(null, cx)
  render()
  assert.equal(view.project, 'api')
  assert.ok(texts.includes('Tidak ada tugas yang cocok'))
  assert.deepEqual(calls, [])
  view.limit = 80
  for (const [revision, active, selected] of [[3, projects, 'api'], [2, [], 'api'], [4, [projects[0]], '']]) {
    snapshot = {...JSON.parse(panel(revision)), projects:active}
    clicks.get('refresh')(null, cx)
    await pending
    render()
    assert.equal(view.project, selected)
    assert.equal(view.limit, selected ? 80 : 40)
  }
  assert.ok(texts.includes('Semua proyek') && texts.includes('1 alias aktif') && texts.includes('Check'))
  assert.deepEqual(calls, Array(3).fill(['/mock/.local/bin/ork', ['dashboard', '--json']]))
})

test('Inbox sync requires a click, runs once while busy and always reloads locally', async () => {
  const {view, render} = await createPanel('Inbox')
  const calls = []
  let pending, result = {code:0, stdout:JSON.stringify(summary)}
  const cx = {notify() {}, spawn(fn) { pending = fn(cx) }}
  exec = (path, args) => {
    calls.push([path, args])
    if (args[0] === 'dashboard') return {code:0, stdout:JSON.stringify({...JSON.parse(panel(3)), items:[item]})}
    if (result instanceof Error) throw result
    return result
  }
  render()
  assert.ok(texts.includes('Sinkronkan') && texts.includes('Check?'))
  clicks.get('mail-items')(null, cx)
  render()
  assert.ok(texts.includes('Belum ada referensi'))
  for (const title of ['Semua', 'GitHub', 'GitLab', 'ClickUp']) assert.ok(texts.includes(title))
  assert.deepEqual(calls, [])
  const click = clicks.get('sync-mine')
  click(null, cx)
  click(null, cx)
  view.sync(cx) // A folder notification during sync.
  render()
  assert.ok(texts.includes('Menyinkronkan…') && !clicks.has('sync-mine'))
  await pending
  const sync = ['/mock/.local/bin/ork', ['sync', '--mine']]
  const read = ['/mock/.local/bin/ork', ['dashboard', '--json']]
  assert.deepEqual(calls, [sync, read])
  render()
  assert.ok(texts.includes(item.title) && texts.includes(syncSummary(result.stdout)))
  clicks.get('source-github')(null, cx)
  render()
  assert.ok(!texts.includes(item.title) && texts.includes('Tidak ada referensi yang cocok'))
  clicks.get('mail-open')(null,cx)
  render()
  assert.ok(texts.includes('Check?') && clicks.has('option-d-0'))
  clicks.get('mail-items')(null,cx)
  view.project = 'ui'
  render()
  assert.ok(clicks.has('show-global') && !texts.includes('Tidak ada referensi yang cocok'))
  clicks.get('show-global')(null, cx)
  view.sync(cx)
  await pending
  assert.deepEqual(calls, [sync, read, read])
  for (result of [{code:1, stderr:'secret'}, {code:0, stdout:'secret'}, new Error('secret')]) {
    calls.length = 0
    clicks.get('sync-mine')(null, cx)
    await pending
    render()
    assert.match(view.message, /gagal|tidak dapat dikonfirmasi/)
    assert.doesNotMatch(view.message, /secret/)
    assert.deepEqual(calls, [sync, read])
    assert.ok(clicks.has('sync-mine'))
  }
})

const migration = {
  ...decision, revision:4, question:'Bagaimana menangani akun tanpa email?',
  context:'Ada 15 akun tanpa email di data lama.',
  recommendation:'2', recommendation_reason:'Semua akun tetap tersedia.',
  impact:'Validasi formulir perlu disesuaikan.',
  options:[
    {id:'1',label:'Tunda impor',explanation:'Pisahkan akun yang belum lengkap.',example:'Akun Rani masuk daftar koreksi.'},
    {id:'2',label:'Izinkan email kosong',explanation:'Impor akun tanpa mengisi email.',example:'Dani bisa masuk dengan nama pengguna.'},
  ],
}

test('Inbox and task detail show every explanation and example before sending only decision and option IDs with revision', async t => {
  const {view,render} = await createPanel('Inbox',{decisions:[migration]})
  const calls = [], old = exec
  t.after(() => { exec = old })
  let pending
  const cx = {notify(){}, spawn(fn){pending=fn(cx)}}
  exec = (_,args) => {
    calls.push(args)
    return {code:0,stdout:JSON.stringify({...JSON.parse(panel(3)),decisions:[{...migration,status:'answered',answer:'1',revision:5}]})}
  }
  view.width = 300
  for (const detail of [false,true]) {
    if (detail) clicks.get('related-d')(null,cx)
    render()
    assert.equal(!!view.detail,detail)
    for (const text of [migration.question,'Konteks · '+migration.context,'Alasan rekomendasi · '+migration.recommendation_reason,
      'Dampak · '+migration.impact,...migration.options.flatMap(o=>[o.label,'Penjelasan · '+o.explanation,'Contoh · '+o.example])]) {
      assert.ok(texts.includes(text),text)
    }
    assert.equal(texts.filter(s=>s==='Saran').length,1)
    assert.equal(texts[texts.indexOf('Saran')-1],migration.options[1].label)
    assert.ok(!clicks.has('answer-d'))
  }
  clicks.get('option-d-0')(null,cx)
  render()
  assert.deepEqual(calls,[])
  const send = clicks.get('answer-d')
  send(null,cx)
  await pending
  send(null,cx)
  assert.deepEqual(calls,[['answer','d','4','1'],['dashboard','--json']])
  clicks.get('back')(null,cx)
  render()
  assert.ok(texts.includes('Sudah dijawab') && texts.includes('Jawaban · Tunda impor'))
  assert.ok(texts.includes('Saran · Izinkan email kosong'))
  assert.ok(texts.includes('Penjelasan · '+migration.options[0].explanation))
  assert.ok(texts.includes('Contoh · '+migration.options[0].example))
  assert.ok(!texts.includes('Contoh · '+migration.options[1].example))
  assert.ok(!clicks.has('option-d-0') && !clicks.has('answer-d'))
})

test('Decision search includes context, reasons, impact and visible examples, and stale descriptions invalidate selection', async () => {
  const answered = {...migration,id:'closed',status:'forwarded',answer:'1'}
  const {view} = await createPanel('Inbox',{decisions:[migration,answered]})
  for (const query of ['15 AKUN','semua akun','validasi','pisahkan','Rani','Izinkan email kosong']) {
    const f = filterData(view.data,'ui',query,'gitlab')
    assert.deepEqual(f.open,[migration])
    assert.deepEqual(f.answered,[answered])
    assert.deepEqual(filterData(view.data,'api',query).open,[])
  }
  assert.deepEqual(filterData(view.data,'','Dani').answered,[])
  assert.equal(canAnswer(view.data,migration,migration.options[0]),true)
  assert.equal(canAnswer(view.data,{...migration,impact:'Berubah'},migration.options[0]),false)
  assert.equal(canAnswer(view.data,migration,{...migration.options[0],example:'Berubah'}),false)
  assert.throws(()=>dashboard(JSON.stringify({...JSON.parse(panel()),decisions:[{...migration,impact:{}}]})),/Invalid dashboard/)
})

const leadQuestion = {...migration,id:'lead',task_id:null,owner_name:'Claudia',owner_role:'coordinator',
  project:null,phase:'waiting_user',messages:[]}
const asked = {...leadQuestion,revision:5,phase:'waiting_agent',
  messages:[{id:1,role:'user',body:'--Apa risikonya?',at:'2026-11-01T15:00:00Z'}]}
const explained = {...asked,revision:6,phase:'discussing',messages:[
  ...asked.messages,{id:2,role:'agent',body:'Pemulihan akun perlu verifikasi.',at:'2026-11-01T15:01:00Z'}]}

test('Claudia discussion preserves one thread, sends a question once and requires explicit final confirmation', async t => {
  const old = exec
  t.after(() => { exec = old })
  const {view,render} = await createPanel('Inbox',{decisions:[leadQuestion]})
  let pending, snapshot = asked
  const calls = []
  const cx = {notify(){}, spawn(fn){pending=fn(cx)}}
  exec = (_,args) => {
    calls.push(args)
    return {code:0,stdout:JSON.stringify(args[0] === 'dashboard'
      ? {...JSON.parse(panel(snapshot.revision)),decisions:[snapshot]} : {id:'lead',revision:snapshot.revision})}
  }
  view.project = 'ui'
  render()
  assert.ok(texts.includes('Claudia') && !clicks.has('related-lead'))
  clicks.get('ask-lead')(null,cx)
  render()
  assert.ok(!clicks.has('send-ask-lead') && !clicks.has('answer-lead'))
  view.choice.field.set_value(asked.messages[0].body)
  render()
  const send = clicks.get('send-ask-lead')
  send(null,cx)
  send(null,cx)
  await pending
  render()
  assert.deepEqual(calls,[['ask','lead','4','--',asked.messages[0].body],['dashboard','--json']])
  assert.ok(texts.includes('Menunggu agen') && texts.includes(asked.messages[0].body))
  assert.ok(!clicks.has('ask-lead') && clicks.has('custom-lead'))
  clicks.get('option-lead-0')(null,cx)
  render()
  const stale = clicks.get('answer-lead')
  snapshot = explained
  view.sync(cx)
  await pending
  stale(null,cx)
  render()
  assert.ok(clicks.has('ask-lead') && !clicks.has('answer-lead'))
  assert.ok(texts.lastIndexOf(explained.messages[1].body) > texts.lastIndexOf(asked.messages[0].body))
  assert.deepEqual(filterData(view.data,'api','verifikasi').open,[explained])
  clicks.get('custom-lead')(null,cx)
  const custom_answer = '--Pisahkan dulu.\nPeriksa alamat besok.'
  view.choice.field.set_value(custom_answer)
  render()
  assert.ok(!clicks.has('send-ask-lead') && texts.includes('Konfirmasi & lanjutkan'))
  assert.equal(calls.length,3)
  snapshot = {...explained,revision:7,status:'forwarded',phase:'resumed',answer:null,custom_answer}
  const confirm = clicks.get('answer-lead')
  confirm(null,cx)
  await pending
  confirm(null,cx)
  render()
  assert.deepEqual(calls.slice(3),[['answer','lead','6','--text='+custom_answer],['dashboard','--json']])
  assert.ok(texts.includes('Dilanjutkan') && texts.includes('Jawaban · '+custom_answer))
  assert.ok(!clicks.has('answer-lead') && !clicks.has('ask-lead'))
  assert.deepEqual(filterData(view.data,'','besok').answered,[snapshot])
  clicks.get('mail-open')(null,cx)
  render()
  assert.ok(!texts.includes(explained.messages[1].body))
})

test('Board decision alerts count only threads requiring a user response', async () => {
  const {view,render} = await createPanel('Board',{decisions:[asked]})
  render()
  assert.ok(!clicks.has('review'))
  view.data = dashboard(JSON.stringify({...JSON.parse(panel()),decisions:[explained]}))
  render()
  assert.ok(clicks.has('review') && texts.includes('1 keputusan menunggu jawaban'))
})

test('Worker drafts survive refresh and folding but stale, edited and cancelled actions never submit', async t => {
  const old = exec
  t.after(() => { exec = old })
  let q = {...explained,id:'worker',task_id:'job',owner_name:'Gemma Triay',owner_role:'worker',project:'ui'}
  const {view,render} = await createPanel('Inbox',{decisions:[q,leadQuestion]})
  let pending
  const calls = []
  const cx = {notify(){}, spawn(fn){pending=fn(cx)}}
  exec = (_,args) => {
    calls.push(args)
    if (args[0] !== 'dashboard') return {code:1,stderr:'Tunggu balasan agen.'}
    return {code:0,stdout:JSON.stringify({...JSON.parse(panel(8)),decisions:[q,leadQuestion]})}
  }
  const click = key => { clicks.get(key)(null,cx); render() }
  render()
  click('ask-worker')
  for (const invalid of ['  ','token=redacted','a'.repeat(2001)]) {
    view.choice.field.set_value(invalid)
    render()
    assert.ok(!clicks.has('send-ask-worker'))
  }
  view.choice.field.set_value('Ada cara lain?')
  render()
  const edited = clicks.get('send-ask-worker')
  view.choice.field.set_value('Contohnya?')
  edited(null,cx)
  render()
  const folded = clicks.get('send-ask-worker')
  click('mail-waiting')
  folded(null,cx)
  assert.ok(!clicks.has('ask-worker'))
  click('mail-open')
  click('mail-row-1')
  click('ask-lead')
  assert.equal(view.choice.field.value(),'')
  click('mail-row-0')
  click('custom-worker')
  assert.equal(view.choice.field.value(),'')
  click('cancel-decision-worker')
  click('ask-worker')
  assert.equal(view.choice.field.value(),'Contohnya?')
  assert.deepEqual(calls,[])
  click('send-ask-worker')
  await pending
  render()
  assert.deepEqual(calls,[['ask','worker','6','--','Contohnya?'],['dashboard','--json']])
  assert.equal(view.choice.field.value(),'Contohnya?')
  const cancelled = clicks.get('send-ask-worker')
  q = {...q,revision:7,status:'cancelled',phase:'cancelled'}
  view.sync(cx)
  await pending
  cancelled(null,cx)
  render()
  assert.ok(texts.includes('Dibatalkan') && texts.includes(explained.messages[1].body))
  assert.ok(!clicks.has('ask-worker') && !clicks.has('custom-worker') && !view.choice)
  assert.equal(view.threadDrafts.size,0)
  assert.equal(calls.length,3)
})

test('Legacy questions retain label and free-text suggestions without empty context fields', async () => {
  const {render} = await createPanel('Inbox',{decisions:[
    {...decision,recommendation:'Ya'}, {...decision,id:'d2',recommendation:'Tinjau dulu'},
  ]})
  render()
  assert.ok(texts.includes('Saran') && clicks.has('option-d-0'))
  clicks.get('mail-row-1')(null,{notify(){}})
  render()
  assert.ok(texts.includes('Saran · Tinjau dulu'))
  assert.ok(!texts.some(s=>/^(Konteks|Penjelasan|Contoh|Alasan rekomendasi|Dampak) ·/.test(s)))
  assert.ok(!clicks.has('option-d-0') && clicks.has('option-d2-0'))
})

test('Numeric recommendations keep the legacy first match but use option IDs for new decisions', async () => {
  const options = [{id:'1',label:'2'}, {id:'2',label:'4'}]
  const {render} = await createPanel('Inbox',{decisions:[
    {...decision,options,recommendation:'2',context:null},
    {...migration,id:'new',options:migration.options.map((o,i)=>({...o,...options[i]}))},
  ]})
  render()
  const choices = () => texts.flatMap((s,i)=>s==='Saran' ? [texts[i-1]] : [])
  assert.deepEqual(choices(), ['2'])
  clicks.get('mail-row-1')(null,{notify(){}})
  render()
  assert.deepEqual(choices(), ['4'])
})

test('open only provider links after validation', () => {
  for (const [source, url] of [['gitlab','https://gitlab.com/org/team/app/-/merge_requests/22'],
      ['github','https://github.com/dev/team/pull/31'],['clickup','https://app.clickup.com/t/abc']]) {
    assert.equal(referenceLink({source,url}),url)
    for (const bad of [url+'?go=1',url+'\n','file:///tmp/test','https://fake.test/t/ABC','https://gitlab.com/f/../-/merge_requests/1']) {
      assert.equal(referenceLink({source,url:bad}),null)
    }
  }
})

test('partial refresh is visibly different from a successful refresh', () => {
  const partial = { ...summary, complete:false, sources:[{...summary.sources[0], complete:false}, {...summary.sources[0], source:'clickup',complete:true}] }
  assert.match(syncSummary(JSON.stringify(partial)), /1 dari 2 sumber berhasil/)
})

test('disabled service is visible without starting a request', async () => {
  const calls = []
  exec = (...args) => calls.push(args)
  const {render} = await createPanel('Inbox', {syncs:[{source:'github',complete:false,status:'disabled'}]})
  render()
  clicks.get('mail-items')(null,{notify(){}})
  render()
  assert.ok(texts.some(text => text.includes('GitHub · Sinkronisasi nonaktif')))
  assert.deepEqual(calls, [])
})

test('watch the notification folder supplied by the active Ork home once', async () => {
  const {view} = await createPanel('Board')
  const watchers = [], calls = []
  view.watch = (_cx, dir) => {view.watchDir = dir; watchers.push(dir)}
  exec = (_path, args) => {
    calls.push(args)
    return {code:0, stdout:JSON.stringify({...JSON.parse(panel(3)),notify_dir:'/isolated/notify'})}
  }
  let pending
  const cx = {notify() {}, spawn(fn) { pending = fn(cx) }}
  view.sync(cx)
  await pending
  assert.deepEqual(watchers, ['/isolated/notify'])
  assert.deepEqual(calls, [['dashboard','--json'],['dashboard','--json']])
})

test('Write task shows automatic approval and exact files', async () => {
  const task = {...named.tasks[0], paths:['a.txt', 'b.txt'], approval:'automatic', checkout:'/tmp/checkout'}
  const {view, render} = await createPanel('Board', {...named,tasks:[task]})
  view.detail = {id:task.id}
  render()
  assert.ok(texts.includes('Izin tulis otomatis · 2 file'))
  assert.ok(texts.includes('a.txt\nb.txt'))
  assert.throws(() => dashboard(JSON.stringify({...JSON.parse(panel()), tasks:[{...task, paths:'*'}]})))
})

test('Board shows scheduled priority, capacity and dependency review without starting a worker', async t => {
  const previous = exec
  t.after(() => { exec = previous })
  exec = assert.fail
  const be = {id:'be1', project:'api', title:'Ubah API', state:'review', request_id:'both'}
  const fe = {id:'fe1', project:'ui', title:'Ubah UI', state:'queued', request_id:'both',
    depends:['be1','older'], auto_dispatch:true, priority:0, summary:'Smart Queue · Prioritas 0'}
  const {view,render} = await createPanel('Board',{limits, tasks:[be,fe], workers:[], decisions:[]})
  render()
  assert.equal(texts.filter(s=>s === fe.summary).length,1)
  view.detail = {id:fe.id}
  render()
  assert.equal(texts.filter(s=>s === fe.summary).length,1)
  assert.ok(texts.includes('Slot worker penuh.'))
  assert.ok(texts.includes('api · be1 · Ditinjau'))
  assert.ok(texts.includes('older · Status tidak tersedia'))
  view.data.byId.get(be.id).dependency_review = {report_id:'r1', verdict:'Kontrak API sesuai'}
  view.data.limits.available_workers = 1
  render()
  assert.ok(!texts.includes('Slot worker penuh.'))
  assert.ok(texts.includes('api · be1 · Review dependensi tercatat'))
  view.detail = {id:be.id}
  render()
  assert.ok(texts.includes('Review dependensi · r1'))
  assert.ok(texts.includes('Kontrak API sesuai'))
  assert.ok(texts.includes('Review akhir masih diperlukan.'))
  assert.ok(!clicks.has('confirm-integration'))
})

test('Queue errors are visible and manual jobs remain distinct from automatic write grants', async () => {
  const task = {id:'fe1', project:'ui', title:'Ubah UI', state:'queued',
    auto_dispatch:false, priority:null, approval:'automatic', paths:['menu.js']}
  const {view,render} = await createPanel('Board',{tasks:[task]})
  view.detail = {id:task.id}
  render()
  assert.ok(texts.includes('Antrean manual'))
  assert.ok(texts.includes('Izin tulis otomatis · 1 file'))
  const current = view.data.byId.get(task.id)
  Object.assign(current,{priority:100, queue_error:'Salinan berubah', summary:'Salinan berubah'})
  render()
  assert.ok(texts.includes('Smart Queue dijeda · Prioritas 100'))
  assert.equal(texts.filter(s=>s === current.queue_error).length,1)
  assert.ok(texts.some(s => s.includes('menjadwalkan ulang ID yang sama')))
})

test('Combined tests require a result and explicit operator click for this exact revision', async () => {
  const task = {...named.tasks[0], state:'review', request_id:'both', integration_group:[
    {project:'ui', checkout:'/demo/one'}, {project:'api', checkout:'/demo/two'}]}
  const {view,render} = await createPanel('Board', {...named,tasks:[task]})
  view.detail = {id:task.id}
  const calls = []
  view.sync = (_,action) => calls.push(action.args)
  let value = ''
  view.checks = {value:() => value}
  render()
  assert.ok(!clicks.has('confirm-integration'))
  value = 'test suite passed, output in logs/test.txt'
  render()
  const stale = clicks.get('confirm-integration')
  view.data.revision++
  stale(null,{notify(){}})
  assert.deepEqual(calls,[])
  render()
  clicks.get('confirm-integration')(null,{notify(){}})
  assert.deepEqual(calls,[['confirm-integration','--revision','3','--','both',value]])
  view.runEvidence={request_id:'both',id:'run1',state:'FAIL',tasks:[],checks:[{project:'api',argv:['test'],state:'FAIL',output:'gagal'}]}
  render()
  assert.ok(texts.includes('gagal') && !clicks.has('accept-run'))
  view.runEvidence.state='PASS'
  render()
  clicks.get('accept-run')(null,{notify(){}})
  assert.deepEqual(calls[1],['confirm-integration','both','--revision','3','--run-id','run1'])
})

test('Only confirm can refresh the specific idle legacy coordinator', async () => {
  const target = 'c0123456789abcdef/3'
  const coordinator = {...named.coordinator, runtime_current:false, refresh_target:target}
  const {view, render} = await createPanel('Board', {projects, coordinator})
  let pending
  const cx = {notify() {}, spawn(fn) { pending = fn(cx) }}
  const calls = []
  exec = (path, args) => {
    calls.push(args)
    return {code:0, stdout:JSON.stringify(args[0] === 'start' ? {action:'refreshed'} :
      {...JSON.parse(panel(3)), projects, coordinator:{...named.coordinator, runtime_current:true}})}
  }
  render()
  assert.ok(!clicks.has('upgrade-resume') && texts.some(s => s.includes('versi lama')))
  assert.ok(texts.some(s => s.includes('PStack')))
  assert.ok(texts.some(s => s.includes('verifikasi tugas')))
  clicks.get('upgrade')(null,cx)
  render()
  assert.ok(texts.some(s => s.includes('Simpan draf')))
  clicks.get('upgrade-cancel')(null,cx)
  render()
  assert.deepEqual(calls, [])
  clicks.get('upgrade')(null,cx)
  render()
  clicks.get('upgrade-resume')(null,cx)
  await pending
  render()
  assert.deepEqual(calls, [['start','--refresh','--refresh-target',target],['dashboard','--json']])
  assert.match(view.message, /sudah diperbarui/)
  assert.ok(!clicks.has('upgrade') && !clicks.has('upgrade-resume'))
})

const oldWorker = {...named.workers[0], session_id:'a0123456789abcdef', status:'idle',
  runtime_current:false, refresh_target:'opaque/identity/3'}
const workerBoard = {projects, workers:[oldWorker], decisions:[],
  tasks:[{...named.tasks[0], state:'review', attempt_id:oldWorker.session_id}],
  limits:{active_workers:1,available_workers:1,max_workers:2,version:0}}

test('A Claude or AGY session never exposes a Codex resume action, including a stale confirmation', async () => {
  const coordinator = {...named.coordinator, runtime_current:false, refresh_target:'c0123456789abcdef/3'}
  const {view,render} = await createPanel('Board',{...workerBoard,coordinator})
  const id = oldWorker.session_id, cx = {notify(){}}
  view.sync = assert.fail
  render()
  clicks.get('upgrade')(null,cx)
  clicks.get('upgrade-' + id)(null,cx)
  render()
  const lead = clicks.get('upgrade-resume'), worker = clicks.get('upgrade-resume-' + id)
  view.data.coordinator.provider='claude'
  view.data.workers[0].provider='agy'
  render()
  lead(null,cx)
  worker(null,cx)
  assert.ok(!clicks.has('upgrade-resume') && !clicks.has('upgrade-resume-' + id))
})

test('Board and worker details resume only the selected worker and show its new terminal', async t => {
  const {view, render} = await createPanel('Board', workerBoard)
  const id = oldWorker.session_id
  const calls = []
  let pending
  const cx = {notify() {}, spawn(fn) { pending = fn(cx) }}
  const click = key => { clicks.get(key)(null,cx); render() }
  const saved = exec
  t.after(() => { exec = saved })
  exec = (path,args,options) => {
    calls.push([path,args,options.timeout])
    if (args[0] === 'refresh-worker') return {code:0,stdout:JSON.stringify({action:'refreshed',terminal:'t9'})}
    return {code:0,stdout:JSON.stringify({...JSON.parse(panel(3)), ...workerBoard,
      workers:[{...oldWorker,terminal:'t9', runtime_current:true, refresh_target:null}],
      tasks:[{...workerBoard.tasks[0], terminal:'t9'}]})}
  }
  render()
  assert.ok(texts.includes('Perbarui worker') && !clicks.has('upgrade-resume-' + id))
  click('upgrade-' + id)
  assert.ok(texts.some(s => s.includes('Simpan draf') && s.includes(martina) && s.includes('percakapan')))
  click('upgrade-cancel-' + id)
  assert.deepEqual(calls,[])
  click('worker-0')
  click('upgrade-' + id)
  const confirm = clicks.get('upgrade-resume-' + id)
  confirm(null,cx)
  confirm(null,cx)
  await pending
  render()
  assert.deepEqual(calls,[
    ['/mock/.local/bin/ork',['refresh-worker',id,'--refresh-target',oldWorker.refresh_target],180000],
    ['/mock/.local/bin/ork',['dashboard','--json'],30000],
  ])
  assert.ok(!clicks.has('upgrade-' + id) && clicks.has('focus-t9') && !clicks.has('focus-t4'))
  assert.ok(texts.includes('Ditinjau') && view.message.includes(martina) && view.message.includes('sudah diperbarui'))
})

test('Worker refresh rejects busy, unverified, replaced and stale sessions even with a captured click', async () => {
  const {view,render} = await createPanel('Board',workerBoard)
  const id = oldWorker.session_id, cx = {notify() {}}
  view.sync = assert.fail
  const current = view.data.workers[0]
  for (const change of [{terminal:'t9'}, {session_id:'a123456789abcdef0'}, {task_id:'other'}, {project:'api'},
    {refresh_target:'next'}, {refresh_pending:true}, {status:'working'}, {status:'blocked'},
    {verified:false}, {runtime_current:true}, {refresh_target:null}, {refresh_target:123}]) {
    view.select('Board')
    view.data.workers[0] = {...current}
    render()
    clicks.get('upgrade-' + id)(null,cx)
    render()
    const confirm = clicks.get('upgrade-resume-' + id)
    Object.assign(view.data.workers[0],change)
    confirm(null,cx)
    render()
    assert.ok(!clicks.has('upgrade-resume-' + id))
    if (change.verified === false || change.status || change.runtime_current || 'refresh_target' in change && change.refresh_target !== 'next')
      assert.ok(!clicks.has('upgrade-' + id))
  }
  view.select('Board')
  view.data.workers[0] = current
  render()
  clicks.get('upgrade-' + id)(null,cx)
  render()
  const confirm = clicks.get('upgrade-resume-' + id)
  const task = view.data.byId.get(current.task_id)
  task.attempt_id = 'new'
  confirm(null,cx)
  task.attempt_id = id
  view.error = 'Snapshot lama'
  confirm(null,cx)
  view.error = ''
  view.select('Monitor')
  confirm(null,cx)
})

test('Monitor offers a guarded recovery for the pending worker and no release or false success', async () => {
  const id = oldWorker.session_id
  const recovering = {...oldWorker, refresh_pending:true, refresh_target:'recovery-token', runtime_current:null,
    verified:false, status:'unknown', terminal:null, release_turn:3}
  const {view,render} = await createPanel('Monitor',{...workerBoard,workers:[recovering]})
  const calls = []
  view.sync = (_,action) => calls.push(action)
  const click = key => { clicks.get(key)(null,{notify(){}});render() }
  render()
  assert.ok(texts.includes('Lanjutkan pembaruan') && !clicks.has('offer-' + id))
  view.data.workers[0].status = null
  render()
  assert.ok(clicks.has('upgrade-' + id) && !clicks.has('offer-' + id))
  click('upgrade-' + id)
  assert.equal(calls.length,0)
  click('upgrade-resume-' + id)
  assert.deepEqual(calls[0].args,['refresh-worker',id,'--refresh-target','recovery-token'])
  calls[0].result({action:'resumed',notice:'Menunggu konfirmasi worker.'})
  assert.equal(view.message,'Menunggu konfirmasi worker.')
  view.data.workers[0].refresh_target = null
  render()
  assert.ok(!clicks.has('upgrade-' + id) && texts.some(s => s.includes('belum selesai')))
  view.data.workers[0] = {...oldWorker,release_turn:3}
  render()
  assert.ok(clicks.has('offer-' + id) && texts.includes('Perbarui worker'))
  click('upgrade-' + id)
  const stale = clicks.get('upgrade-resume-' + id)
  click('offer-' + id)
  stale(null,{notify(){}})
  assert.equal(calls.length,1)
})

test('Worker waiting for MCP registration gets instructions without a second update or release', async () => {
  const w = {...oldWorker, awaiting_registration:true, runtime_current:true, refresh_target:null, release_turn:1}
  for (const tab of ['Board','Monitor']) {
    const {render} = await createPanel(tab,{...workerBoard, workers:[w]})
    render()
    assert.ok(texts.some(s => s.includes('Menunggu sambungan MCP')))
    assert.ok(!clicks.has('offer-' + w.session_id) && !clicks.has('upgrade-' + w.session_id))
  }
})

test('Old writes ask Claudia for file scope and busy sessions cannot refresh', async () => {
  const coordinator = {...named.coordinator, runtime_current:false, status:'working'}
  const tasks = [{id:'old', project:'ui', title:'Tugas lama', mode:'write', state:'queued', approval:'needs_scope'}]
  const {view, render} = await createPanel('Board', {projects, coordinator, tasks})
  render()
  assert.ok(!clicks.has('upgrade') && !clicks.has('upgrade-resume'))
  view.detail = {id:'old'}
  render()
  assert.ok(texts.some(s => s.includes('Claudia perlu menentukan file')))
  assert.ok(!texts.some(s => s.includes('approve-write')))
})

const leftSnapshot = {
  revision: 4,
  coordinator: {terminal:'t1', verified:true, session_id:'c1', display_name:'Claudia'},
  workers:[
    {terminal:'t2', verified:true, session_id:'a2', display_name:'Gemma Triay [DEV]', task_id:'tt2', project:'proyek', project_name:'academic'},
    {terminal:'t3', verified:true, session_id:'a3', display_name:'Martina', job:'FE', task_id:'tt3', project:'proyek', project_name:'academic'},
    {terminal:'t4', verified:true, session_id:'a4', display_name:'Bea González [QA]', task_id:'tt4', project:'api'},
  ],
  tasks:[
    {id:'tt2', project:'proyek', attempt_id:'a2', state:'running', title:'Tabel Academic', summary:'Memeriksa ponsel', phase:'verification'},
    {id:'tt3', project:'proyek', attempt_id:'a3', state:'needs_decision', title:'Perbarui filter'},
    {id:'tt4', project:'api', attempt_id:'a4', state:'done', title:'Jalankan pengujian'},
  ],
  decisions:[{task_id:'tt3',status:'open'}],
}

async function leftPanel(t) {
  const original = {run, exec, agents, focused, props}
  t.after(() => { ({run, exec, agents, focused, props} = original) })
  const {view,render} = await createPanel('Board')
  const {explorerSnapshot} = await import('../herdr/mods/ork-codex/explorer.js')
  const native = ['idle','working','idle','idle','working'].map((status,i) =>
    ({address:'t' + (i+1),status,app:'codex',since:Date.now()-121000}))
  agents = () => native
  focused = () => ({terminal:'t2'})
  props = () => ({part:'explorer'})
  const data = structuredClone(leftSnapshot)
  const calls = [], actions = []
  let pending
  const cx = {notify(){}, timer:{every(){}}, spawn(fn){pending=fn(cx)}}
  exec = (_,args) => {
    calls.push(args)
    return {code:0, stdout: JSON.stringify(data)}
  }
  run = (name,args) => actions.push([name,args])
  view.init({},cx)
  await pending
  async function press(id) {
    assert.ok(clicks.has(id), 'Missing action '+id)
    clicks.get(id)(null,cx)
    await pending
  }
  return {view,render,calls,actions,press,data,native,explorerSnapshot}
}

test('Left Explorer stays separate from Spaces and the right panel and only loads compact agent data', async t => {
  const layout = JSON.parse(readFileSync(new URL('../herdr/layouts/ork-codex.json',import.meta.url)))
  const sidebar=layout.children.find(child => child.id==='sidebar')
  const parts=sidebar.children.find(child => child.id==='sidebar-lists').children
  assert.equal(parts[0].content.mod,'sheet-side')
  assert.equal(parts[1].content.props.part,'explorer')
  const {render,calls,press,view,native}=await leftPanel(t)
  render()
  assert.deepEqual(calls,[['explorer','--json']])
  for (const v of ['Claudia','Explorer','proyek · academic','2','api','Gemma Triay [DEV]','Martina [FE]','Bea González [QA]','Tabel Academic','Memeriksa ponsel','Verifikasi','Kerja','Putusan 1','Dibuka','Selesai']) assert.ok(texts.includes(v), v)
  assert.equal(texts.filter(v => v==='Dibuka').length,1)
  assert.equal([...clicks.keys()].filter(k => k.startsWith('agent-')).length,4)
  native[1].status = 'blocked'
  render()
  assert.ok(texts.includes('Input 1') && texts.includes('Input'))
  await press('project-proyek')
  render()
  assert.ok(!texts.includes('Gemma Triay [DEV]') && texts.includes('Bea González [QA]'))
  view.width=76
  render()
  assert.ok(clicks.has('agent-a2') && !texts.includes('Explorer'))
  view.width=288
  render()
  await press('project-proyek')
  render()
  assert.ok(texts.includes('Gemma Triay [DEV]'))
  assert.equal(calls.length,1)
})

test('Explorer keeps agent identities and verification guards across rail and list widths', async t => {
  const {view, render, calls, actions} = await leftPanel(t)
  const name = 'Martina González de la Fuente [FE]'
  view.data.workers[1].display_name = name
  view.data.workers[2].verified = false
  for (const width of [288, 44, 160, 288]) {
    view.width = width
    render()
    assert.equal(clicks.has('fold-explorer'), width >= 160)
    for (const id of ['agent-c1', 'agent-a2', 'agent-a3']) assert.ok(clicks.has(id), id)
    assert.ok(!clicks.has('agent-a4'))
    assert.ok(tooltips.some(text => text.includes(name) && text.includes('Perbarui filter')))
    assert.ok(labels.some(text => text.startsWith(name + ', Putusan,')))
    assert.ok(labels.some(text => text.startsWith('Bea González [QA], Belum terverifikasi,')))
  }
  assert.deepEqual(calls, [['explorer', '--json']])
  assert.deepEqual(actions, [])
})

test('Explorer revalidates both agent identities before focus, including reused terminal addresses',async t=>{
  const {render,actions,press,data,view,calls}=await leftPanel(t)
  render()
  await press('agent-a2')
  render()
  await press('agent-c1')
  assert.deepEqual(actions,[['agent.focus',{terminal:'t2'}],['agent.focus',{terminal:'t1'}]])
  render()
  data.workers[0].session_id='replacement'
  data.tasks[0].attempt_id='replacement'
  await press('agent-a2')
  assert.match(view.message,/Terminal berubah/)
  render()
  data.coordinator.session_id='new'
  await press('agent-c1')
  assert.equal(actions.length,2)
  assert.equal(calls.length,5)
  assert.ok(calls.every(args=>args.join(' ')==='explorer --json'))
})

test('Explorer targets neither a shell nor an unverified worker and handles a stale response',async t=>{
  const {native,view,render,press,data,actions}=await leftPanel(t)
  native[1].app='zsh'
  view.data.workers[1].verified=false
  render()
  assert.ok(!clicks.has('agent-a2') && !clicks.has('agent-a3'))
  assert.ok(texts.includes('Belum terverifikasi'))
  data.revision=1
  await press('agent-a4')
  assert.match(view.error,/Data lama/)
  assert.equal(actions.length,0)
  delete data.workers
  data.revision=5
  render()
  await press('refresh-agents')
  assert.match(view.error,/format/)
})

test('Explorer shows fresh progress without repeating names and retains task identity through a background reload',async t=>{
  const {view,render,press,calls,data,actions} = await leftPanel(t)
  const task = data.tasks[0]
  task.summary = 'Gemma Triay [DEV] sedang menguji tampilan'
  task.title = 'Gunakan tabel untuk semua daftar. Baca peraturan di folder aplikasi.'
  let release
  const read = exec
  exec = (...args) => new Promise(resolve => {release=()=>resolve(read(...args))})
  render()
  const pending = press('refresh-agents')
  render()
  const focus = press('agent-a2')
  release()
  exec = read
  await Promise.all([pending,focus])
  render()
  assert.ok(texts.includes('Sedang menguji tampilan'))
  assert.ok(texts.includes('Gunakan tabel untuk semua daftar.'))
  assert.ok(tooltips.includes(task.title))
  assert.deepEqual(actions,[['agent.focus',{terminal:'t2'}]])
  assert.equal(calls.length,3)
  view.data.coordinator=null
  view.data.workers=[]
  render()
  assert.ok(texts.includes('Mulai Claudia dengan ork start'))
})

const limits = {version:4,active_workers:4,available_workers:0,max_workers:4,cpu_percent:90,disk_percent:90}
const system = () => ({limits,sampled_at:Math.floor(Date.now()/1000),alerts:['disk'],cpu_percent:40,
  disk:{free_bytes:12e9,total_bytes:200e9,used_percent:94}})
test('Monitor saves staged worker, CPU and disk limits against the original settings version', async () => {
  const {view,render}=await createPanel('Board',{limits})
  const cx={notify(){}}
  let action
  view.sync=(_,a)=>{action=a}
  function click(id){render(); assert.ok(clicks.has(id),id); clicks.get(id)(null,cx)}
  click('worker-slots')
  assert.equal(view.tab,'Monitor')
  click('edit-limits')
  assert.ok(texts.includes('Slot penuh. Tugas berikutnya menunggu.'))
  click('less-max_workers')
  click('more-cpu_percent')
  click('less-disk_percent')
  assert.equal(action,undefined)
  click('save-limits')
  assert.deepEqual(action.args,['limits','--expected-version','4','--max-workers','3','--disk-percent','89','--cpu-percent','91'])
  view.data.limits.version++
  render()
  assert.ok(!clicks.has('save-limits') && texts.some(text=>text.includes('Pengaturan berubah')))
  click('cancel-limits')
  assert.equal(view.limitDraft,null)
  Object.assign(view.data.limits,{max_workers:32,cpu_percent:1,disk_percent:100})
  click('edit-limits')
  render()
  for(const id of ['more-max_workers','less-cpu_percent','more-disk_percent']) assert.ok(!clicks.has(id))
})

test('Monitor stages automatic release and saves only changed choices with the settings version', async t => {
  const {render} = await createPanel('Monitor',{limits})
  const previous = exec, calls = []
  t.after(() => { exec = previous })
  let saved = limits, pending
  exec = async (_,args) => {
    if (args[0] === 'dashboard') return {code:0,stdout:JSON.stringify({...JSON.parse(panel()),limits:saved})}
    calls.push(args)
    return {code:0,stdout:JSON.stringify(saved)}
  }
  const cx = {notify(){},spawn(fn){pending=fn(cx)}}
  async function click(id) { assert.ok(clicks.has(id),id); clicks.get(id)(null,cx); await pending; render() }
  render()
  assert.ok(texts.includes('Lepas otomatis') && texts.includes('Nonaktif'))
  assert.ok(!clicks.has('toggle-auto-release'))
  await click('edit-limits')
  assert.ok(!clicks.has('save-limits'))
  await click('toggle-auto-release')
  assert.ok(texts.includes('Aktif') && texts.includes('Nonaktifkan'))
  const hint = texts.find(text => text.includes('sesi siaga'))
  for (const phrase of ['sudah ada','selesai','gagal','dibatalkan','review','manual','Smart Queue'])
    assert.ok(hint?.includes(phrase),phrase)
  assert.deepEqual(calls,[])
  saved = {...limits,version:5,auto_release:true}
  await click('save-limits')
  assert.ok(clicks.has('edit-limits') && texts.includes('Aktif'))
  await click('edit-limits')
  await click('toggle-auto-release')
  await click('toggle-auto-release')
  assert.ok(!clicks.has('save-limits'))
  await click('more-max_workers')
  saved = {...saved,version:6,max_workers:5}
  await click('save-limits')
  await click('edit-limits')
  await click('toggle-auto-release')
  await click('less-cpu_percent')
  saved = {...saved,version:7,auto_release:false,cpu_percent:89}
  await click('save-limits')
  assert.ok(clicks.has('edit-limits') && texts.includes('Nonaktif'))
  assert.deepEqual(calls,[
    ['limits','--expected-version','4','--max-workers','4','--disk-percent','90','--cpu-percent','90','--auto-release','on'],
    ['limits','--expected-version','5','--max-workers','5','--disk-percent','90','--cpu-percent','90'],
    ['limits','--expected-version','6','--max-workers','5','--disk-percent','90','--cpu-percent','89','--auto-release','off'],
  ])
})

test('Monitor explains when automatic release needs a coordinator or a refresh', async () => {
  const {view,render} = await createPanel('Monitor',{limits:{...limits,auto_release:true},coordinator:null})
  render()
  assert.ok(texts.some(text => text.includes('ork start')))
  view.data.coordinator = {...named.coordinator,runtime_current:false}
  render()
  assert.ok(texts.some(text => text.includes('Perbarui Claudia')))
  view.data.coordinator.runtime_current = true
  view.data.coordinator.registered = false
  render()
  assert.ok(!texts.some(text => text.includes('Perbarui Claudia')))
  assert.ok(texts.some(text => text.includes('membaca status lewat MCP Ork')))
  view.data.coordinator.registered = true
  render()
  assert.ok(!texts.some(text => text.includes('membaca status lewat MCP Ork')))
})

test('Monitor discards cancelled automatic release changes and rejects stale save callbacks', async () => {
  const {view,render} = await createPanel('Monitor',{limits:{...limits,auto_release:false}})
  const cx = {notify(){}}
  view.sync = assert.fail
  const click = id => { assert.ok(clicks.has(id),id); clicks.get(id)(null,cx); render() }
  render()
  click('edit-limits')
  click('toggle-auto-release')
  const cancelled = clicks.get('save-limits')
  click('fold-monitor-workers')
  cancelled(null,cx)
  click('fold-monitor-workers')
  assert.ok(clicks.has('save-limits') && texts.includes('Nonaktifkan'))
  click('cancel-limits')
  cancelled(null,cx)
  assert.ok(texts.includes('Nonaktif') && !clicks.has('save-limits'))
  click('edit-limits')
  assert.ok(texts.includes('Aktifkan') && !clicks.has('save-limits'))
  click('toggle-auto-release')
  const stale = clicks.get('save-limits')
  view.data.limits = {...limits,version:5,auto_release:false}
  stale(null,cx)
  render()
  assert.ok(texts.some(text => text.includes('Pengaturan berubah')))
  assert.ok(!clicks.has('toggle-auto-release') && !clicks.has('save-limits'))
  click('cancel-limits')
  assert.ok(clicks.has('edit-limits') && texts.includes('Nonaktif'))
})

test('Monitor distinguishes local quota, expired periods, missing counters and measured Ork tokens',async t=>{
  const {view,render}=await createPanel('Monitor',{limits})
  const previous=exec
  t.after(()=>{exec=previous; hostValues.clear()})
  setShared('ork-codex.system',system())
  const calls=[]
  exec=async (_,args)=>{
    calls.push(args)
    return {code:0,stdout:JSON.stringify({active:2,measured:1,total_tokens:15400,active_tokens:1000,
      quota:{timestamp:new Date().toISOString(),
        primary:{used_percent:30,window_minutes:300,resets_at:Math.ceil(Date.now()/1000)+1000},
        secondary:{used_percent:91,window_minutes:10080,resets_at:10}},
      sessions:[{display_name:'Claudia',total_tokens:1000,input_tokens:900,output_tokens:100,cached_input_tokens:800},
        {display_name:'Bea',task_id:'t9',task_count:1,duration_seconds:3602,cpu_percent:122.4,rss_bytes:4194304,total_tokens:null}]})}
  }
  let pending
  const cx={spawn(fn){pending=fn(cx)},notify(){}}
  render()
  clicks.get('tab-Monitor')(null,cx)
  await pending
  render()
  assert.deepEqual(calls,[['usage']])
  assert.ok(texts.includes('15.400') && texts.includes('1.000') && texts.includes('Belum terukur'))
  assert.ok(texts.includes('1/2 sesi aktif terukur') && texts.some(text=>text.startsWith('Sisa 70%')))
  assert.ok(texts.includes('Kuota 5 jam terpakai') && texts.some(text=>text.includes('Periode berakhir')))
  assert.ok(texts.includes('Durasi 1j 0m 2d · 1 tugas') && texts.includes('CPU 122,4% · RAM 4 MiB'))
  assert.ok(!texts.includes('91%') && texts.includes('Disk tersisa 12 GB'))
  assert.ok(texts.some(s=>s.includes('Sisa 12 GB dari 200 GB')))
  exec=async()=>({code:1})
  clicks.get('tab-Monitor')(null,cx)
  await pending
  render()
  assert.ok(texts.some(s=>s.includes('Gagal memperbarui')) && texts.includes('15.400'))
})

test('Title bar monitors even with a hidden sidebar and avoids repeated warning toasts',async t=>{
  const {view}=await createPanel('Board')
  const {pollHost,hostState}=await import('../herdr/mods/ork-codex/monitor.js')
  t.after(()=>{hostValues.clear();notifications.length=0})
  let pending, data=system(), count=0
  const cx={spawn(fn){pending=fn(cx)},notify(){}}
  const probe=async args=>{assert.deepEqual(args,['monitor','--reap-finished']);count++;return {code:0,stdout:JSON.stringify(data)}}
  const poll=async()=>{pollHost(view,cx,probe);pollHost(view,cx,probe);await pending}
  await poll()
  assert.equal(count,1)
  await poll()
  assert.equal(notifications.length,1)
  data.alerts=['cpu','disk'];data.cpu_percent=96
  await poll()
  assert.equal(notifications.length,2)
  assert.match(notifications[1].title,/CPU/)
  data.alerts=[]
  await poll()
  data.alerts=['cpu']
  await poll()
  assert.equal(notifications.length,2)
  setShared('ork-codex.system',{...data,sampled_at:1234})
  assert.equal(hostState(),null)
  view.closed=true
  await poll()
  assert.equal(count,5)
})

test('Diff Viewer binds the confirmed decision to one preview and highlights violations', async t=>{
  const task={id:'t1',checkout:'/tmp/edit',project:'ui',state:'done',title:'Ubah'}
  const data={...JSON.parse(panel()),tasks:[task],workers:[],decisions:[]}
  const {view,render}=await createPanel('Board',data)
  view.detail={id:'t1'}
  const previous=exec, calls=[]
  t.after(()=>{exec=previous})
  let pending
  const cx={spawn(fn){pending=fn(cx)},notify(){}}
  const preview={task_id:'t1',fingerprint:'hash1',files:[{path:'a.txt',status:'modified',diff:'-a\n+b'}],
    can_apply:false,can_reject:false,violations:['Di luar cakupan']}
  exec=async (_,args)=>{
    if(args[0]==='dashboard') return {code:0,stdout:JSON.stringify(data)}
    calls.push(args)
    return {code:0,stdout:JSON.stringify(args[2]==='--preview'?preview:{decision:'applied'})}
  }
  async function click(id) {clicks.get(id)(null,cx);await pending;render()}
  render()
  await click('preview-diff')
  assert.ok(texts.includes('+b') && texts.includes('Di luar cakupan') && !clicks.has('apply-diff'))
  Object.assign(preview,{can_apply:true,can_reject:true,violations:[]})
  await click('preview-diff')
  await click('reject-diff')
  await click('cancel-diff')
  await click('apply-diff')
  const old=clicks.get('confirm-diff')
  await click('preview-diff')
  old(null,cx)
  assert.equal(calls.length,3)
  await click('apply-diff')
  await click('confirm-diff')
  assert.deepEqual(calls[3],['diff','t1','--apply','hash1'])
  assert.ok(texts.includes('Perubahan diterapkan ke sumber.'))
})

test('Paused reviews only continue the displayed round', async () => {
  const code_review={round:2,review_task_id:'rev',state:'done',paused:'unchanged',review_report_id:'r2'}
  const task={id:'t1',checkout:'/tmp/edit',project:'ui',state:'review',mode:'write',revision:5,title:'Ubah',code_review}
  const {view,render}=await createPanel('Board',{...JSON.parse(panel()),tasks:[task],workers:[],decisions:[]})
  view.detail={id:'t1'}
  const calls=[]
  view.sync=(_,action)=>calls.push(action.args)
  render()
  assert.ok(texts.some(t=>t.includes('Isi salinan tidak berubah')))
  const resume=clicks.get('resume-review')
  resume(null,{notify(){}})
  assert.deepEqual(calls,[['code-review','resume','t1','r2']])
  view.data.byId.get('t1').code_review={...code_review,review_report_id:'r3'}
  resume(null,{notify(){}})
  assert.equal(calls.length,1)
})

test('Review activation and applying related tasks use the displayed revision and group',async ()=>{
  const task={id:'t1',checkout:'/tmp/edit',project:'ui',state:'queued',mode:'write',revision:3,title:'Ubah'}
  const {view,render}=await createPanel('Board',{...JSON.parse(panel()),tasks:[task],workers:[],decisions:[]})
  view.detail={id:'t1'}
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const click=id=>{clicks.get(id)(null,{notify(){}});render()}
  render()
  click('enable-review')
  assert.deepEqual(calls.shift().args,['code-review','enable','t1','3'])
  click('preview-diff')
  const preview={task_id:'t1',files:[],fingerprint:'one',can_apply:false,can_reject:true,related_ids:['t2']}
  calls.shift().result(preview)
  render()
  assert.ok(!clicks.has('apply-diff'))
  click('group-diff')
  const group=calls.shift()
  assert.deepEqual(group.args,['diff','t1','--preview','--group'])
  group.result({...preview,related_ids:null,task_ids:['t1','t2'],can_apply:true,can_reject:false,fingerprint:'both'})
  render()
  assert.ok(texts.some(t=>t.includes('t1, t2')) && !clicks.has('reject-diff'))
  click('apply-diff')
  click('confirm-diff')
  assert.deepEqual(calls.shift().args,['diff','t1','--apply','both','--group'])
})

test('Cleanup protects unavailable copies and confirms only selected IDs',async t=>{
  const {view,render}=await createPanel('Monitor',{limits})
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const click=id=>{clicks.get(id)(null,{notify(){}});render()}
  render()
  click('preview-cleanup')
  assert.deepEqual(calls[0].args,['cleanup','--preview'])
  calls[0].result({digest:'digest',sessions:[],reclaimable_bytes:16,checkouts:[
    {id:'a',project:'api',removable:false,reason:'Sesi aktif'},
    {id:'b',project:'ui',removable:true,size_bytes:16}]})
  render()
  assert.ok(texts.includes('Sesi aktif') && !clicks.has('pick-a'))
  click('pick-b')
  click('delete-selection')
  assert.equal(calls.length,1)
  click('confirm-cleanup')
  assert.deepEqual(calls[1].args,['cleanup','--apply','--confirm','digest','--id','b'])
})

test('Workflow template can be edited and previewed before queue and start', async ()=>{
  const {view,render}=await createPanel('Board',{projects:[{alias:"api"}]})
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const field=()=>{let value='';return {value:()=>value,set_value:v=>{value=v}}}
  view.flowFields=Object.fromEntries(['request','project','job','profile','brief','depends_on','paths','priority'].map(k=>[k,field()]))
  const click=id=>{assert.ok(clicks.has(id),id);clicks.get(id)(null,{notify(){}});render()}
  render()
  click('open-flow')
  assert.deepEqual(calls[0].args,['workflow','templates'])
  calls[0].result({templates:[{id:'feature',name:'Implementasi fitur'}],profiles:[{ref:'dba@2',instructions:'Periksa indeks',skills:['architect']}]})
  view.flowFields.request.set_value('R1')
  render()
  click('template-feature')
  assert.deepEqual(calls[1].args,['workflow','template','feature','R1','api'])
  calls[1].result({request_id:'R1',stages:[{id:'be',project:'api',job:'BE',brief:'Kerjakan',depends_on:[]}]})
  render()
  click('edit-be')
  click('pick-dba@2')
  assert.ok(texts.includes('Periksa indeks') && texts.includes('Skill · architect'))
  view.flowFields.job.set_value('DATA')
  view.flowFields.paths.set_value('a.txt, b.txt')
  render()
  click('save-stage')
  click('preview-flow')
  const args=calls[2].args
  assert.deepEqual(args.slice(0,3),['workflow','preview','--draft-json'])
  const draft=JSON.parse(args[3])
  assert.equal(draft.stages[0].job,'DATA')
  assert.equal(draft.stages[0].profile,'dba@2')
  assert.deepEqual(draft.stages[0].paths,['a.txt','b.txt'])
  const data={request_id:'R1',levels:[['be']],stages:[{...draft.stages[0],blocked_by:[],blockers:[],state:'draft'}]}
  calls[2].result({...data,conflicts:['Konflik file a.txt']})
  render()
  assert.ok(texts.includes('Konflik file a.txt') && !clicks.has('create-flow'))
  const verification={version:3,hash:'pinned',scenarios:[{id:'orders.get',kind:'command',reason:'Aturan BE',expected:'Status tersedia',required:true}]}
  calls[2].result({...data,stages:[{...data.stages[0],verification}]})
  render()
  assert.ok(texts.includes('orders.get · Wajib · Otomatis'))
  assert.ok(texts.includes('Harapan · Status tersedia'))
  click('create-flow')
  assert.deepEqual(calls[3].args.slice(0,3),['workflow','create','--draft-json'])
  assert.deepEqual(JSON.parse(calls[3].args[3]),{...draft,stages:[{...draft.stages[0],plan_hash:'pinned'}]})
  calls[3].result({...data,snapshot:'v',stages:[{...data.stages[0],revision:1,state:'queued',blockers:['Antrean manual']}]})
  render()
  assert.ok(texts.includes('Antrean manual'))
  click('start-flow')
  assert.deepEqual(calls[4].args,['workflow','start','R1','--expected','v'])
})

test('Project Memory uses the selected alias and requires approval again after editing', async ()=>{
  const {view,render}=await createPanel('Board',{projects:[{alias:'api'},{alias:'ui'}]})
  let value=''
  view.note={value:()=>value,set_value:v=>{value=v}}
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const click=id=>{assert.ok(clicks.has(id),id);clicks.get(id)(null,{notify(){}});render()}
  render()
  click('open-notes')
  click('notes-api')
  assert.deepEqual(calls[0].args,['memory','list','api'])
  const note={id:'n1',kind:'api',approved:1,text:'GET /a',revision:2}
  calls[0].result([note])
  render()
  click('edit-note-n1')
  value='GET /b'
  render()
  click('save-note')
  assert.deepEqual(calls[1].args,['memory','edit','--','api','n1','2','GET /b'])
  calls[1].result({...note,approved:0,text:value,revision:3})
  render()
  click('approve-note-n1')
  assert.deepEqual(calls[2].args,['memory','approve','--','api','n1','3'])
  calls[2].result({...note,approved:1,text:'GET /b',revision:4})
  render()
  click('remove-note-n1')
  assert.equal(calls.length,3)
  click('delete-note')
  assert.deepEqual(calls[3].args,['memory','delete','--','api','n1','4'])
})

test('Rollback checks the group preview before restoring', async ()=>{
  const task={id:'tx',checkout:'/tmp/work',project:'api',state:'done',title:'Uji'}
  const {view,render}=await createPanel('Board',{tasks:[task],workers:[],decisions:[]})
  view.detail={id:'tx'}
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const click=id=>{clicks.get(id)(null,{notify(){}});render()}
  render()
  click('preview-diff')
  const data={task_id:'tx',task_ids:['tx','ty'],files:[],fingerprint:'key'}
  calls[0].result({...data,decision:'applied',checkpoint:'a'})
  render()
  click('rollback-diff')
  assert.deepEqual(calls[1].args,['diff','tx','--rollback'])
  calls[1].result({...data,rollback:true,can_restore:false,violations:['File berubah']})
  render()
  assert.ok(!clicks.has('restore-diff') && texts.includes('File berubah'))
  calls[1].result({...data,rollback:true,can_restore:true})
  render()
  click('restore-diff')
  assert.deepEqual(calls[2].args,['diff','tx','--restore','key'])
})

test('Board opens a Claudia draft, edits its test plan and shows peak slots', async ()=>{
  const {view,render}=await createPanel('Board',{projects:[{alias:'api'}],plans:['R']})
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const click=id=>{clicks.get(id)(null,{notify(){}});render()}
  let text=''
  view.flowFields={request:{value:()=>'',set_value(){}},test_plan:{value:()=>text,set_value:v=>{text=v}}}
  render()
  click('open-flow')
  click('plan-R')
  assert.deepEqual(calls[1].args,['workflow','plan','R'])
  const draft={request_id:'R',test_plan:'tes awal',stages:[{id:'be',project:'api',job:'BE',brief:'Ubah',depends_on:[]}]}
  calls[1].result(draft)
  render()
  text='uji kontrak'
  click('preview-flow')
  assert.equal(JSON.parse(calls[2].args[3]).test_plan,text)
  calls[2].result({...draft,test_plan:text,levels:[['be']],stages:[{...draft.stages[0],blocked_by:[],blockers:[]}],
    slot_estimate:{peak:1,by_level:[1]}})
  render()
  assert.ok(texts.some(v=>v.includes('Puncak 1')) && texts.some(v=>v.includes(text)))
})

test('Monitor offers only verified idle sessions and confirms the selected turn',async ()=>{
  const limits={active_workers:1,available_workers:1,max_workers:2,version:0}
  const worker={session_id:'a1',task_id:'t1',verified:true,project:'ui',release_turn:3}
  const {view,render}=await createPanel('Monitor',{limits,workers:[worker,{...worker,session_id:'a2',verified:false}],
    queue_plan:{reserved_for_review:1,ready:1,next_tasks:[]}})
  const calls=[]
  view.sync=(_,action)=>calls.push(action.args)
  const click=id=>{clicks.get(id)(null,{notify(){}});render()}
  render()
  assert.ok(!clicks.has('offer-a2') && texts.some(t=>t.includes('Slot untuk reviewer 1')))
  click('offer-a1')
  assert.equal(calls.length,0)
  const stale=clicks.get('confirm-release')
  view.data.workers[0].release_turn=4
  stale(null,{notify(){}})
  assert.equal(calls.length,0)
  render()
  click('offer-a1')
  click('confirm-release')
  assert.deepEqual(calls,[['release','a1','--expected-turn','4']])
})

test('Monitor offers separate guarded QA retry and handoff for blocked reports', async () => {
  const worker = {...oldWorker, runtime_current:true, job:'QA', blocked_report:'qa1',
    release_target:'target/blocked/7/qa1', release_turn:3, brief_revision:1}
  const {view,render} = await createPanel('Monitor',{...workerBoard,workers:[worker]})
  const id = worker.session_id, calls = [], cx = {notify() {}}
  view.sync = (_,action) => calls.push(action.args)
  const click = key => {clicks.get(key)(null,cx);render()}
  render()
  click('offer-' + id)
  assert.ok(texts.some(t => t.includes('Serah terima')))
  const oldClose = clicks.get('confirm-release')
  click('cancel-release')
  click('resume-' + id)
  oldClose(null,cx)
  assert.equal(calls.length,0)
  const stale = clicks.get('confirm-release')
  const current = view.data.workers[0]
  current.blocked_report = 'qa2'
  current.release_target = 'target/blocked/8/qa2'
  stale(null,cx)
  render()
  assert.equal(calls.length,0)
  assert.ok(!clicks.has('confirm-release'))
  click('resume-' + id)
  click('confirm-release')
  assert.deepEqual(calls[0].slice(0,4),['resume-qa',worker.task_id,'qa2','monitor-' + id + '-1'])
  assert.deepEqual(calls[0].slice(-4),['--expected-turn','3','--expected-target',current.release_target])
  current.job = 'DEV'
  render()
  assert.ok(!clicks.has('resume-' + id))
  click('offer-' + id)
  click('confirm-release')
  assert.deepEqual(calls[1],['release',id,'--expected-turn','3','--expected-target',current.release_target])
})

test('Monitor release pins the exact terminal across same-turn resumes and legacy snapshots',async ()=>{
  const worker = {...oldWorker, runtime_current:true, release_turn:3}
  const {view,render} = await createPanel('Monitor',{...workerBoard,workers:[worker]})
  const id = worker.session_id, calls = [], cx = {notify() {}}
  view.sync = (_,action) => calls.push(action.args)
  const offer = () => {
    render()
    clicks.get('offer-' + id)(null,cx)
    render()
    return clicks.get('confirm-release')
  }
  const current = view.data.workers[0]
  for (const change of [{terminal:'t9'}, {release_target:'first'}, {release_target:'next'}, {release_target:undefined}]) {
    const stale = offer()
    Object.assign(current,change)
    stale(null,cx)
    render()
    assert.deepEqual(calls,[])
    assert.ok(!clicks.has('confirm-release'))
  }
  const staleOffer = clicks.get('offer-' + id)
  current.release_target = 'new/terminal/3'
  staleOffer(null,cx)
  render()
  assert.ok(!clicks.has('confirm-release'))
  offer()(null,cx)
  assert.deepEqual(calls,[['release',id,'--expected-turn','3','--expected-target','new/terminal/3']])
})

test('Editing a planned stage keeps an exact filename containing a comma',async ()=>{
  const {view,render}=await createPanel('Board',{projects:[{alias:'api'}],plans:['R']})
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const field=()=>{let value='';return {value:()=>value,set_value:v=>{value=v}}}
  view.flowFields=Object.fromEntries(['request','project','job','profile','brief','depends_on','paths','priority','test_plan','scenarios','qa_for'].map(k=>[k,field()]))
  const click=id=>{clicks.get(id)(null,{notify(){}});render()}
  render()
  click('open-flow')
  click('plan-R')
  calls[1].result({request_id:'R',test_plan:'cek',stages:[
    {id:'be',project:'api',job:'BE',brief:'Isi',profile:'go@1',depends_on:[],paths:['a,b.txt'],scenarios:[]},
    {id:'check',project:'api',job:'QA',brief:'Uji',depends_on:['be'],qa_for:'be'}]})
  render()
  click('edit-be')
  view.flowFields.brief.set_value('Ubah')
  click('save-stage')
  click('edit-check')
  click('save-stage')
  click('preview-flow')
  assert.deepEqual(JSON.parse(calls[2].args[3]).stages[0].paths,['a,b.txt'])
  assert.equal(JSON.parse(calls[2].args[3]).stages[0].profile,'go@1')
  assert.deepEqual(JSON.parse(calls[2].args[3]).stages[0].scenarios,[])
  assert.equal(JSON.parse(calls[2].args[3]).stages[1].qa_for,'be')
})

test('Task timeline follows the request across projects, refreshes and closes', async t => {
  const task = {...named.tasks[0], request_id:'R1', profile:'go@1'}
  const data = {...JSON.parse(panel()),...named, tasks:[task]}
  const {view,render} = await createPanel('Board',data)
  const previous = exec
  t.after(()=>{exec=previous})
  const calls=[]
  const evt={id:7,attempt_id:'previous',request_id:'R1',worker:'Bea [QA]',task_id:'other',project:'ui',at:new Date().toISOString(),
    summary:'Uji kirim',kind:'running',files:['form.vue'],checks:['form · PASS']}
  exec=async (_,args)=>{
    calls.push(args)
    return {code:0,stdout:JSON.stringify({...data,timeline:[{...evt,summary:'Terbaru '+calls.length}, {...evt,id:8,request_id:'R2',summary:'Tidak terkait'}]})}
  }
  let pending
  const cx={spawn(fn){pending=fn(cx)},notify(){}}
  view.detail = {id:task.id}
  render()
  assert.ok(texts.includes('Profil · go@1'))
  clicks.get('timeline')(null,cx)
  await pending
  render()
  assert.deepEqual(calls[0],['dashboard','--json','--timeline','R1','--timeline-limit','40'])
  assert.ok(texts.includes('Sesi · previous'))
  assert.ok(texts.includes('Terbaru 1') && texts.includes('File · form.vue') && texts.includes('Tes · form · PASS'))
  assert.ok(texts.some(x=>x.includes('Bea [QA]')) && !texts.includes('Tidak terkait'))
  view.sync(cx)
  await pending
  render()
  assert.ok(texts.includes('Terbaru 2'))
  clicks.get('timeline')(null,cx)
  render()
  assert.ok(!texts.includes('Terbaru 2'))
})

test('Monitor warns at the token threshold and distinguishes partial counts',async ()=>{
  const {view,render}=await createPanel('Monitor',{limits})
  view.usage={sessions:[],measured:0,active:0,budgets:[
    {scope:'project',key:'api',limit:1000,tokens:800,unmeasured:1,sessions:2,state:'warning'},
    {scope:'request',key:'R1',limit:300,tokens:410,unmeasured:0,sessions:1,state:'reached'},
    {scope:'worker',key:'a1',display_name:'Bea',limit:900,tokens:null,unmeasured:1,sessions:1,state:'unknown'}]}
  render()
  assert.ok(texts.includes('Mendekati batas · 800 dari 1.000 token · 1/2 sesi belum terukur'))
  assert.ok(texts.includes('Batas tercapai · 410 dari 300 token'))
  assert.ok(texts.includes('Worker · Bea · a1') && texts.some(x=>x.startsWith('Belum terukur dari 900')))
})

function testAutomationFields(values) {
  return Object.fromEntries(Object.keys(values).map(key => [key, {
    value:()=> values[key], set_value:value => {values[key]=value}, blur(){}
  }]))
}

test('Handoff preview pins attempt, instructions and reviewed checkout before launching',async ()=>{
  const task={id:'job',project:'api',attempt_id:'old',state:'blocked',revision:7,mode:'write',title:'Periksa JSON'}
  const {view,render}=await createPanel('Board',{workers:[],tasks:[task],decisions:[]})
  const calls=[], values={next:'Uji ulang'}
  view.sync=(_,action)=>calls.push(action)
  view.automation=testAutomationFields(values)
  view.detail={id:'job'}
  const cx={notify(){}}
  render()
  assert.ok(!clicks.has('handoff-confirm'))
  clicks.get('handoff-preview')(null,cx)
  assert.deepEqual(calls[0].args,['handoff','job','--next=Uji ulang'])
  const preview={task_id:'job',previous_id:'old',revision:7,brief:'Periksa',base_sha:'SHA',
    paths:['states.json'],changed_files:['states.json'],next_steps:values.next,fingerprint:'pin',
    progress:[{phase:'Cek',summary:'Parsial'}],decisions:[{question:'Pilih',answer:'A'}],
    findings:[{path:'states.json',line:1,finding:'Tidak valid'}]}
  calls[0].result(preview)
  render()
  for(const text of ['Pilih · A','Cek · Parsial','Sudah berubah · states.json','states.json:1 · Tidak valid']) assert.ok(texts.includes(text))
  const confirm=clicks.get('handoff-confirm')
  values.next='Berubah'
  confirm(null,cx)
  values.next='Uji ulang'
  view.data.byId.get('job').attempt_id='new'
  confirm(null,cx)
  assert.equal(calls.length,1)
  view.data.byId.get('job').attempt_id='old'
  confirm(null,cx)
  confirm(null,cx)
  assert.equal(calls.length,2)
  assert.deepEqual(calls[1].args,['handoff','job','--next=Uji ulang','--confirm','pin'])
  calls[1].result({task_id:'job'})
  assert.equal(values.next,'')
  view.data.workers=[{task_id:'job'}]
  render()
  assert.ok(!clicks.has('handoff-preview'))
})

test('A notification navigates to one task only after an exact ack, keeps old detail, never focuses a terminal',async t=>{
  const token='c0123456789abcdef'
  const data={...JSON.parse(panel()),notification_target:{task_id:'job',token}}
  const {view}=await createPanel('Inbox',data)
  const before=exec
  t.after(()=>{exec=before})
  const calls=[]
  let accepted=false, pending
  exec=async (_,args)=>{
    calls.push(args)
    return {code:0,stdout:JSON.stringify(args[0]==='dashboard'?data:{acknowledged:accepted})}
  }
  const cx={notify(){},spawn(fn){pending=fn(cx)}}
  view.sync(cx)
  await pending
  assert.equal(view.tab,'Inbox')
  assert.deepEqual(calls.splice(0),[['dashboard','--json']])
  view.overlay = null
  view.select('History')
  view.sync(cx)
  await pending
  assert.equal(view.tab,'History')
  accepted=true
  view.sync(cx)
  await pending
  assert.equal(view.tab,'Board')
  assert.deepEqual(view.detail,{id:'job'})
  assert.deepEqual(calls[3],['notifications','ack',token])
  data.notification_target=null
  view.sync(cx)
  await pending
  assert.deepEqual(calls.at(-1),['dashboard','--json','--detail','job'])
  assert.equal(calls.length,5)
  assert.throws(()=>dashboard(JSON.stringify({...data,notification_target:{task_id:'job',token:'--bad'}})))
})

test('Notification waits for navigation while editing and Monitor changes alerts only on click',async t=>{
  const alerts={enabled:false}
  const data={...JSON.parse(panel()),notification_target:{task_id:'job',token:'c0123456789abcdef'},
    notifications:alerts,limits}
  const {view,render}=await createPanel('Monitor',data)
  const before=exec
  t.after(()=>{exec=before})
  const calls=[]
  let pending
  const cx={notify(){},spawn(fn){pending=fn(cx)}}
  exec=async (_,args)=>{
    calls.push(args)
    return {code:0,stdout:JSON.stringify(args[0]==='dashboard'?data:{acknowledged:true})}
  }
  view.checks=testAutomationFields({text:'Draf saya'}).text
  view.sync(cx)
  await pending
  render()
  assert.equal(view.tab,'Monitor')
  assert.equal(view.checks.value(),'Draf saya')
  assert.equal(calls.length,2)
  view.sync=(_,action)=>calls.push(action?.args)
  clicks.get('desktop-alerts')(null,cx)
  assert.deepEqual(calls.at(-1),['notifications','enable'])
  clicks.get('open-notification')(null,cx)
  assert.deepEqual(view.detail,{id:'job'})
})

test('Monitor shows the empty schedule alongside notification and cleanup settings', async () => {
  const {view, render} = await createPanel('Monitor', {limits, notifications:{enabled:false}, recurring:[]})
  view.sync = assert.fail
  render()
  assert.ok(texts.some(text => text.startsWith('Belum ada jadwal.')))
  for (const id of ['desktop-alerts', 'new-schedule', 'preview-cleanup']) assert.ok(clicks.has(id), id)
})

test('Monitor creates a read schedule explicitly, pauses and reads history without a tick',async ()=>{
  const entry={name:'audit',project:'api',every_minutes:1440,brief:'Periksa',next_at:'2027-01-01T08:00:00+07:00',paused:false}
  const {view,render}=await createPanel('Monitor',{limits,projects:[{alias:'api'}],recurring:[entry]})
  const values={next:'',name:'laporan',project:'api',minutes:'10080',brief:'Laporan lokal',start:''}
  view.automation=testAutomationFields(values)
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const click=id=>{clicks.get(id)(null,{notify(){}});render()}
  render()
  click('new-schedule')
  assert.equal(calls.length,0)
  click('create-schedule')
  assert.deepEqual(calls[0].args,['recurring','add','--every-minutes','10080','--','laporan','api','Laporan lokal'])
  calls[0].result({...entry,name:'laporan'})
  click('pause-audit')
  assert.deepEqual(calls[1].args,['recurring','pause','audit'])
  view.data.recurring[0].paused=true
  render()
  click('pause-audit')
  assert.deepEqual(calls[2].args,['recurring','resume','audit'])
  click('history-audit')
  assert.deepEqual(calls[3].args,['recurring','history','audit'])
  calls[3].result([{scheduled_at:entry.next_at,task_id:'old',state:'done',report:{summary:'Laporan tersedia'}}])
  render()
  assert.ok(texts.includes('Laporan tersedia'))
  assert.equal(calls.length,4)
  click('run-task-old')
  assert.deepEqual(view.detail,{id:'old'})
  assert.equal(view.pinnedTask,'old')
})

function providerSettings(task) {
  const effective = {provider:'codex',model:'alpha',effort:'ultra'}
  const setting = {override:null,effective,source:'provider_default',token:'current'}
  const providers = {
    codex:{installed:true,models:[{id:'alpha',efforts:['high','ultra']},{id:'beta',efforts:['low']}]},
    claude:{installed:true,models:[{id:'opus',efforts:['high','max']}]},
    agy:{installed:true,connected:true,models:[]}
  }
  const settings = {planner:{...setting,override:effective,source:'planner'},worker:setting,reviewer:setting,qa:setting}
  return {providers,settings,task:task && {...setting,...task,role:'qa',token:'task-choice'}}
}

async function modelPanel(tab, options) {
  const {view,render} = await createPanel(tab,{limits,workers:[],...options})
  const calls = [], cx = {notify(){}}
  view.sync = (_,action) => calls.push(action)
  function click(id) {
    assert.ok(clicks.has(id), id)
    clicks.get(id)(null,cx)
    render()
  }
  function result(data) { calls.at(-1).result(data); render() }
  render()
  return {view,render,calls,click,result,cx}
}

test('Monitor stages model and reasoning independently of launch history, guards stale choices and resets', async ()=>{
  const coordinator = {provider:'claude',requested:'opus',effort:'max',terminal:'t1'}
  const tasks = [{id:'job',title:'Tes',project:'ui',state:'done',
    models:[{session_id:'a1',role:'qa',provider:'codex',requested:'alpha',effort:'ultra',actual:'beta'},
      {session_id:'c1',role:'planner',provider:'claude',requested:'opus',effort:'max',actual:null}]}]
  const {view,render,calls,click,result,cx} = await modelPanel('Monitor',{tasks,coordinator})
  click('edit-models')
  assert.deepEqual(calls[0].args,['models'])
  const data=providerSettings()
  result(data)
  assert.ok(texts.includes('Claudia · Saat diluncurkan · Claude Code · opus · max'))
  assert.equal(texts.filter(s=>s==='Bawaan provider').length,3)
  assert.ok(!clicks.has('model-alpha'))
  click('role-qa')
  assert.ok(!clicks.has('save-model'))
  assert.ok(!clicks.has('model-beta'))
  click('provider-codex')
  click('model-beta')
  assert.ok(!clicks.has('effort-ultra'))
  click('effort-low')
  const stale = clicks.get('save-model')
  click('provider-claude')
  assert.ok(!clicks.has('model-beta') && !clicks.has('effort-low'))
  click('model-opus')
  click('effort-high')
  stale(null,cx)
  assert.equal(calls.length,1)
  click('save-model')
  assert.deepEqual(calls[1].args,['models','set','qa','opus','--provider','claude','--effort','high','--token','current'])
  const chosen = {provider:'claude',model:'opus',effort:'high'}
  data.settings.qa={override:chosen,effective:chosen,source:'qa',token:'new'}
  result(data)
  click('role-qa')
  click('reset-model')
  assert.equal(calls.length,2)
  click('save-model')
  assert.deepEqual(calls[2].args,['models','reset','qa','--token','new'])
  view.select('Board',{id:'job'})
  result(data)
  render()
  assert.ok(!view.modelEditor && !clicks.has('edit-models'))
  assert.ok(texts.includes('QA · beta'))
  assert.ok(texts.includes('Claudia · Belum terverifikasi'))
  assert.ok(texts.includes('Saat diluncurkan · Codex · alpha · ultra'))
  assert.ok(texts.includes('Saat diluncurkan · Claude Code · opus · max'))
})

test('Following Claudia is explicit and can be reset even without a custom model', async ()=>{
  const {calls,click,result} = await modelPanel('Monitor')
  const data = providerSettings()
  data.providers.codex.models[1].efforts.push('medium')
  for (const role of ['worker','reviewer','qa']) {
    data.settings[role]={...data.settings[role],effective:{provider:'codex',model:'beta',effort:'medium'}}
  }
  click('edit-models')
  result(data)
  assert.ok(texts.some(t=>t.includes('[agents]')))
  assert.equal(texts.filter(s=>s==='Codex · beta · medium').length,3)
  assert.equal(texts.filter(s=>s==='Codex · alpha · ultra').length,1)
  click('role-planner')
  assert.ok(!clicks.has('follow-model'))
  click('cancel-model')
  click('role-worker')
  click('reset-model')
  assert.ok(!clicks.has('save-model'))
  click('follow-model')
  assert.equal(calls.length,1)
  click('save-model')
  assert.deepEqual(calls.at(-1).args,['models','follow','worker','--token','current'])
  data.settings.worker={override:null,source:'planner',effective:data.settings.planner.effective,token:'following'}
  result(data)
  assert.equal(texts.filter(s=>s==='Ikuti Claudia').length,1)
  assert.equal(texts.filter(s=>s==='Bawaan provider').length,2)
  click('role-worker')
  click('follow-model')
  assert.ok(!clicks.has('save-model'))
  click('reset-model')
  click('save-model')
  assert.deepEqual(calls.at(-1).args,['models','reset','worker','--token','following'])
})

test('Model catalog is loaded explicitly and folding discards the previous draft', async ()=>{
  const {calls,click,result,cx} = await modelPanel('Monitor')
  const data=providerSettings()
  data.providers.claude.installed=false
  click('edit-models')
  result(data)
  click('role-planner')
  click('provider-claude')
  assert.ok(!clicks.has('save-model') && texts.some(t => t.includes('tidak ditemukan')))
  click('provider-agy')
  assert.equal(calls.length,1)
  click('discover-agy')
  assert.deepEqual(calls.at(-1).args,['models','discover','agy'])
  data.providers.agy.models = [{id:'neon-high',efforts:['high']}]
  result(data)
  click('model-neon-high')
  click('effort-high')
  const stale = clicks.get('save-model')
  click('fold-monitor-settings')
  click('fold-monitor-settings')
  stale(null,cx)
  assert.equal(calls.length,2)
  click('edit-models')
  result(data)
  click('role-planner')
  click('provider-agy')
  click('save-model')
  assert.deepEqual(calls.at(-1).args,['models','set','planner','default','--provider','agy','--effort','default','--token','current'])
})

test('AGY global MCP registration is explicit and preserves the model draft without saving it',async ()=>{
  const {calls,click,result,cx}=await modelPanel('Monitor')
  const data=providerSettings()
  data.providers.agy.connected=false
  data.providers.agy.models=[{id:'neon-high',efforts:['high']}]
  click('edit-models')
  result(data)
  click('role-qa')
  assert.ok(!clicks.has('connect-agy'))
  click('provider-agy')
  assert.ok(texts.includes('~/.gemini/config/mcp_config.json'))
  assert.ok(texts.some(text=>text.includes('hanya melayani sesi Ork')))
  const stale = clicks.get('connect-agy')
  click('provider-claude')
  stale(null,cx)
  assert.ok(!clicks.has('connect-agy') && clicks.has('save-model'))
  click('provider-agy')
  click('model-neon-high')
  click('effort-high')
  assert.ok(!clicks.has('save-model'))
  assert.equal(calls.length,1)
  click('connect-agy')
  assert.deepEqual(calls[1].args,['models','connect','agy'])
  const connected=structuredClone(data)
  connected.providers.agy.connected=true
  result(connected)
  assert.ok(texts.includes('MCP AGY terhubung') && !clicks.has('connect-agy'))
  assert.equal(calls.length,2)
  click('save-model')
  assert.deepEqual(calls[2].args,['models','set','qa','neon-high','--provider','agy','--effort','high','--token','current'])
})

test('AGY connection on a task guards changed settings and reset remains available while disconnected',async ()=>{
  const task={id:'job',title:'Tes',project:'ui',job:'QA',state:'queued',revision:4}
  const {view,calls,click,result}=await modelPanel('Board',{tasks:[task]})
  const data=providerSettings(task)
  data.providers.agy.connected=false
  click('task-job')
  click('edit-models')
  result(data)
  click('provider-agy')
  click('connect-agy')
  assert.deepEqual(calls[1].args,['models','connect','agy','--task','job'])
  const updated=structuredClone(data)
  updated.task.token='different'
  updated.task.override=updated.task.effective={provider:'agy',model:null,effort:null}
  result(updated)
  assert.ok(view.message.includes('berubah') && !clicks.has('save-model'))
  click('reset-model')
  assert.ok(!clicks.has('connect-agy'))
  click('save-model')
  assert.deepEqual(calls[2].args,['models','reset','qa','--token','different','--task','job','--revision','4'])
})

test('A queued task config uses its own token, role and revision, including discovery and reset', async ()=>{
  const task={id:'job',title:'Tes',project:'ui',job:'QA',state:'queued',revision:4,attempt_id:'old'}
  const {view,render,calls,click,result,cx} = await modelPanel('Board',{tasks:[task]})
  click('task-job')
  click('edit-models')
  assert.deepEqual(calls[0].args,['models','list','--task','job'])
  const data=providerSettings(task)
  result(data)
  assert.ok(texts.includes('Ikuti peran QA'))
  assert.ok(!clicks.has('follow-model'))
  click('provider-agy')
  click('discover-agy')
  assert.deepEqual(calls[1].args,['models','discover','agy','--task','job'])
  data.providers.agy.models = [{id:'neon-high',efforts:['high']}]
  result(data)
  click('model-neon-high')
  click('effort-high')
  click('save-model')
  assert.deepEqual(calls[2].args,['models','set','qa','neon-high','--provider','agy','--effort','high',
    '--token','task-choice','--task','job','--revision','4'])
  const choice={provider:'agy',model:'neon-high',effort:'high'}
  result({...data,task:{...data.task,override:choice,effective:choice,token:'next'}})
  click('reset-model')
  const stale = clicks.get('save-model')
  click('save-model')
  assert.deepEqual(calls[3].args,['models','reset','qa','--token','next','--task','job','--revision','4'])
  result(data)
  stale(null,cx)
  click('model-beta')
  const outdated = clicks.get('save-model')
  view.data.byId.get('job').revision++
  outdated(null,cx)
  render()
  assert.ok(!clicks.has('save-model'))
  view.data.byId.get('job').state='running'
  render()
  assert.ok(!clicks.has('edit-models'))
  assert.equal(calls.length,4)
})

test('Paging the AGY catalog keeps the selected model and never applies a choice by itself',async ()=>{
  const {calls,click,result} = await modelPanel('Monitor')
  const data=providerSettings()
  data.providers.agy.models=Array.from({length:25},(_,i)=>({id:'gemini-'+i,efforts:['high']}))
  const chosen={provider:'agy',model:'gemini-23',effort:'high'}
  data.settings.reviewer={override:chosen,effective:chosen,token:'review'}
  click('edit-models')
  result(data)
  click('role-reviewer')
  assert.ok(clicks.has('model-gemini-23') && !clicks.has('models-next'))
  click('models-prev')
  assert.ok(!clicks.has('save-model') && !clicks.has('model-gemini-23'))
  click('model-gemini-11')
  click('effort-high')
  click('models-next')
  assert.ok(texts.includes('Pilihan baru · AGY · gemini-11 · high'))
  assert.equal(calls.length,1)
  click('save-model')
  assert.deepEqual(calls.at(-1).args,['models','set','reviewer','gemini-11','--provider','agy','--effort','high','--token','review'])
})

test('A task model editor ignores mismatched responses, late dispatch, and obsolete discovery tokens',async ()=>{
  const task={id:'job',title:'Tes',project:'ui',job:'QA',state:'queued',revision:4}
  const {view,render,calls,click,result,cx} = await modelPanel('Board',{tasks:[task]})
  click('task-job')
  click('edit-models')
  result(providerSettings({...task,id:'other'}))
  assert.ok(!view.modelEditor && !clicks.has('save-model'))
  click('edit-models')
  result(providerSettings(task))
  click('provider-agy')
  click('discover-agy')
  const changed=providerSettings(task)
  changed.task.token='changed'
  result(changed)
  assert.ok(!clicks.has('save-model') && view.message.includes('berubah'))
  click('provider-claude')
  const stale=clicks.get('save-model')
  view.data.workers.push({...worker})
  render()
  stale(null,cx)
  assert.ok(!clicks.has('edit-models'))
  assert.equal(calls.length,3)
})

test('Explorer follows verified provider identities and rejects app or provider changes',async t=>{
  const {render,actions,press,data,view,native}=await leftPanel(t)
  data.coordinator.provider = 'claude'
  data.workers[0].provider = 'agy'
  native[0].app = 'claude-code'
  native[1].app = 'antigravity'
  render()
  assert.ok(!clicks.has('agent-a2') && !clicks.has('agent-c1'))
  await press('refresh-agents')
  render()
  await press('agent-c1')
  render()
  await press('agent-a2')
  assert.deepEqual(actions,[['agent.focus',{terminal:'t1'}],['agent.focus',{terminal:'t2'}]])
  render()
  data.workers[0].provider='codex'
  await press('agent-a2')
  assert.match(view.message,/Terminal berubah/)
  assert.equal(actions.length,2)
  native[0].app='agy'
  render()
  assert.ok(!clicks.has('agent-c1') && !clicks.has('agent-a2'))
})

test('Task detail opens verification history on demand and compares two runs', async () => {
  const {view,render}=await createPanel('Board')
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  view.detail={id:'job'}
  render()
  assert.deepEqual(calls,[])
  clicks.get('verify-history')(null,{notify(){}})
  assert.deepEqual(calls[0].args,['verify','status','job'])
  const item={id:'form.save',expected:'Tersimpan',reason:'Formulir',required:true,kind:'qa'}
  const current={scenario_id:item.id,run_id:'new',expected:item.expected,actual:'Tersimpan',mode:'direct',
    state:'PASS',counts:{PASS:1,FAIL:0,SKIP:0},screenshots:['/private/hasil.png']}
  const old={...current,run_id:'old',state:'STALE',actual:'Belum tersimpan'}
  calls[0].result({task_id:'job',plan:{version:2,hash:'abc',scenarios:[item]},
    criteria:[{id:item.id,state:'PASS',automatic:current}],runs:[current,old]})
  render()
  assert.ok(texts.includes('form.save · Wajib · Otomatis'))
  assert.ok(texts.includes('Lulus 1 · Gagal 0 · Dilewati 0'))
  assert.ok(texts.includes('/private/hasil.png'))
  clicks.get('verify-old')(null,{notify(){}})
  render()
  for (const text of ['Aktual · Tersimpan','Aktual · Belum tersimpan','old · STALE']) assert.ok(texts.includes(text),text)
  assert.equal(calls.length,1)
})

test('Explorer folds preserve project choices through refresh and rail mode, and count only user turns', async t => {
  const {view, data, calls, actions, render, press} = await leftPanel(t)
  const toggle = async id => { await press(id); render() }
  render()
  await toggle('project-proyek')
  await toggle('fold-explorer-projects')
  assert.ok(clicks.has('agent-c1') && !clicks.has('project-proyek'))
  assert.ok(labels.includes('Buka Proyek, 2'))
  await toggle('fold-explorer-lead')
  assert.ok(!clicks.has('agent-c1'))
  await toggle('fold-explorer')
  assert.ok(!clicks.has('fold-explorer-lead'))
  assert.equal(calls.length, 1)
  data.revision++
  data.decisions[0].phase = 'waiting_agent'
  data.decisions.push({task_id:null, status:'open', phase:'waiting_user'})
  await toggle('refresh-agents')
  assert.ok(texts.includes('Putusan 1') && !clicks.has('fold-explorer-projects'))
  view.width = 90
  render()
  assert.ok(clicks.has('agent-a2') && clicks.has('agent-c1'))
  view.width = 288
  render()
  await toggle('fold-explorer')
  assert.ok(!clicks.has('agent-c1') && !clicks.has('project-proyek'))
  await toggle('fold-explorer-projects')
  assert.ok(clicks.has('agent-a4') && !clicks.has('agent-a2'))
  await toggle('project-proyek')
  assert.ok(texts.includes('Diskusi') && !texts.includes('Putusan'))
  await toggle('fold-explorer-lead')
  assert.ok(texts.includes('Putusan'))
  assert.equal(calls.length, 2)
  assert.deepEqual(actions, [])
})

test('Board keeps all four filters available while resizing and clears the selected lane locally', async () => {
  const tasks = [...named.tasks, {id:'next', title:'Antre', project:'ui', state:'queued'},
    {id:'done', title:'Selesai', project:'ui', state:'done'}]
  const {view, render} = await createPanel('Board', {...named, tasks})
  view.sync = assert.fail
  const list = (width, visible) => {
    view.width = width
    render()
    for (const lane of ['queue', 'attention', 'active', 'done']) assert.ok(clicks.has('stage-' + lane), lane)
    for (const {id} of tasks) assert.equal(clicks.has('task-' + id), visible.includes(id), id)
  }
  const all = tasks.map(task => task.id)
  list(320, all)
  clicks.get('stage-attention')(null, {notify(){}})
  list(320, ['job'])
  list(402, ['job'])
  list(600, ['job'])
  clicks.get('stage-attention')(null, {notify(){}})
  list(320, all)
})

test('Board, Kanban, task details and history keep separate folds without syncing or changing filters', async () => {
  const {view, render} = await createPanel('Board', named)
  view.sync = assert.fail
  const click = id => { assert.ok(clicks.has(id), id); clicks.get(id)(null, {notify(){}}); render() }
  render()
  click('fold-board-lead')
  assert.ok(!clicks.has('open-flow') && clicks.has('worker-0'))
  click('fold-board-agents')
  assert.ok(!clicks.has('worker-0') && clicks.has('task-job'))
  click('fold-board-tasks')
  assert.ok(!clicks.has('task-job') && labels.includes('Buka Tugas, 2'))
  view.select('Kanban')
  render()
  click('fold-lane-attention')
  assert.ok(!clicks.has('task-job') && clicks.has('task-tests'))
  click('task-tests')
  click('fold-detail-agents')
  click('fold-detail-history')
  assert.ok(!texts.includes('Hasil'))
  view.select('History')
  render()
  assert.ok(texts.includes('Hasil'))
  click('fold-history-events')
  assert.ok(!texts.includes('Hasil'))
  view.select('Board')
  render()
  assert.ok(!clicks.has('worker-0') && !clicks.has('task-job'))
  click('fold-board-tasks')
  assert.ok(clicks.has('task-job') && clicks.has('task-tests'))
  assert.equal(view.project, '')
})

test('Folding workers cancels pending update and release buttons including stale callbacks', async () => {
  const id = oldWorker.session_id
  const {view, render} = await createPanel('Board', {...workerBoard, workers:[{...oldWorker,release_turn:2}]})
  const cx = {notify(){}}
  view.sync = assert.fail
  const click = key => { assert.ok(clicks.has(key), key); clicks.get(key)(null, cx); render() }
  render()
  click('upgrade-' + id)
  const upgrade = clicks.get('upgrade-resume-' + id)
  click('fold-board-agents')
  assert.ok(!clicks.has('upgrade-resume-' + id))
  upgrade(null,cx)
  click('fold-board-agents')
  assert.ok(clicks.has('upgrade-' + id))
  view.select('Monitor')
  render()
  click('offer-' + id)
  const release = clicks.get('confirm-release')
  click('fold-monitor-workers')
  assert.ok(!clicks.has('confirm-release') && !clicks.has('edit-limits'))
  assert.ok(labels.includes('Buka Worker aktif, 1 / 2'))
  release(null,cx)
  click('fold-monitor-workers')
  assert.ok(clicks.has('offer-' + id))
  click('fold-monitor-settings')
  assert.ok(!clicks.has('preview-cleanup'))
  click('fold-monitor-system')
  assert.ok(!texts.includes('CPU keseluruhan'))
  click('fold-monitor-usage')
  assert.ok(!texts.includes('Belum ada data Codex.'))
})

test('Explorer counts only open user turns while a final answer awaits worker acknowledgement', async t => {
  const {data, press, render} = await leftPanel(t)
  async function refresh(decisions, count) {
    data.decisions = decisions
    data.revision++
    await press('refresh-agents')
    render()
    assert.ok(texts.includes('Putusan ' + count))
  }
  render()
  assert.ok(labels.some(s => s.startsWith('Martina [FE], Putusan,')))
  assert.equal(data.tasks.find(task => task.id === 'tt3').state, 'needs_decision')
  await refresh([], 0)
  assert.ok(!texts.includes('Putusan'))
  const global = {task_id:null, status:'open'}
  const agentTurn = {...global, id:'a', phase:'waiting_agent'}
  const userTurn = {...global, id:'b', phase:'waiting_user'}
  const followUp = {...global, id:'c', phase:'discussing'}
  await refresh([agentTurn, userTurn, followUp], 2)
  assert.ok(labels.some(s => s.startsWith('Claudia, Putusan,')))
  assert.ok(!labels.some(s => s.startsWith('Martina [FE], Putusan,')))
  await press('fold-explorer-lead')
  render()
  await refresh([agentTurn, userTurn], 1)
  assert.ok(!clicks.has('agent-c1') && !texts.includes('Putusan'))
  await press('fold-explorer-lead')
  render()
  await refresh([agentTurn], 0)
  assert.ok(labels.some(s => s.startsWith('Claudia, Diskusi,')))
  await refresh([agentTurn, {...userTurn, id:'new', task_id:'tt3'}], 1)
  assert.ok(labels.some(s => s.startsWith('Martina [FE], Putusan,')))
})

test('Kanban always renders four ordered lanes, respects queue order and separates user turns from agent work', async () => {
  const task = (id,state) => ({id,title:'Judul '+id,project:'ui',state,attempt_id:'run'})
  const {view,render} = await createPanel('Kanban',{
    tasks:[task('later','queued'),task('next','queued'),task('job','needs_decision'),
      task('done','done'),task('failed','failed'),task('stuck','blocked'),task('closed','cancelled'),
      task('new','needs_decision'),task('replied','needs_decision'),task('running','running')],
    queue_plan:{next_tasks:['next']},
    decisions:[decision,leadQuestion,{...asked,id:'wait',task_id:'new'}, {...decision,id:'old',attempt_id:'old',task_id:'running'},
      {...decision,id:'replied',task_id:'replied',status:'answered'}],
  })
  render()
  assert.deepEqual(labels.filter(s=>s.startsWith('Lipat ')),[
    'Lipat Antrean, 2','Lipat Perlu dijawab, 2','Lipat Dikerjakan, 4','Lipat Selesai, 3'])
  assert.ok(texts.indexOf('Judul next') < texts.indexOf('Judul later'))
  assert.equal(view.data.byId.get('job').lane.key,'attention')
  for (const id of ['stuck','new','replied','running']) assert.equal(view.data.byId.get(id).lane.key,'active')
  for (const id of ['done','failed','closed']) assert.equal(view.data.byId.get(id).lane.key,'done')
  clicks.get('question-lead')(null,{notify(){}})
  assert.deepEqual(overlays.at(-1).props,{part:'Inbox',question:'lead'})
  view.search.value=()=> 'missing'
  render()
  assert.deepEqual(labels.filter(s=>s.startsWith('Lipat ')),[
    'Lipat Antrean, 0','Lipat Perlu dijawab, 0','Lipat Dikerjakan, 0','Lipat Selesai, 0'])
})

test('Inbox opens a single reader, preserves drafts and ignores actions from hidden messages',async () => {
  const {view,render} = await createPanel('Inbox',{decisions:[leadQuestion,decision, {...asked,id:'wait'}]})
  const cx = {notify(){}}
  const click = id => {assert.ok(clicks.has(id),id);clicks.get(id)(null,cx);render()}
  view.sync=assert.fail
  render()
  assert.ok(clicks.has('ask-lead') && !clicks.has('ask-d'))
  const stale=clicks.get('option-lead-0')
  click('custom-lead')
  view.choice.field.set_value('Draf jawaban')
  render()
  const confirm=clicks.get('answer-lead')
  click('mail-row-1')
  stale(null,cx)
  confirm(null,cx)
  assert.ok(!view.choice && clicks.has('ask-d'))
  click('mail-row-0')
  click('custom-lead')
  assert.equal(view.choice.field.value(),'Draf jawaban')
  view.width=410
  render()
  click('mail-back')
  assert.ok(!clicks.has('custom-lead') && clicks.has('mail-row-0'))
  click('mail-waiting')
  click('mail-row-0')
  assert.ok(clicks.has('custom-wait') && !clicks.has('ask-wait'))
})

test('Unanswered questions open a separate dialog from Board and preserve sidebar selection',async () => {
  const {view,render} = await createPanel('Board',named)
  view.project='ui'
  render()
  clicks.get('review')(null,{notify(){}})
  assert.deepEqual(overlays.at(-1).props,{part:'Inbox',project:'ui',question:'d'})
  assert.equal(view.tab,'Board')
  assert.equal(view.project,'ui')
})

test('Inbox identifies the recipient and opens only validated discussion links',async () => {
  const url = 'https://github.com/ork/sample/pull/18'
  const q = {...explained,context:url+' '+url+' https://fake.test/t/ABC file:///tmp/test '+url+'?redirect=1'}
  const {view,render} = await createPanel('Inbox',{decisions:[q]})
  view.sync=assert.fail
  const opened=[]
  view.openReference=(_cx, link)=>opened.push(link)
  render()
  assert.ok(texts.includes('Konteks · '+q.context) && texts.includes(q.question))
  assert.ok(texts.includes('Balas ke Claudia') && texts.includes('Pilih jawaban'))
  assert.ok(!clicks.has('decision-link-1'))
  clicks.get('decision-link-0')(null,{notify(){}})
  assert.deepEqual(opened,[{source:'github',url}])
})

test('The Ideas folder does not sync or send on open, and Inbox chooses a useful starting message',async () => {
  const {view,render} = await createPanel('Inbox',{decisions:[],ideas:[],items:[]})
  view.sync=assert.fail
  view.search=TextareaState.new({})
  view.idea=TextareaState.new({})
  render()
  assert.ok(texts.includes('Belum ada percakapan'))
  view.project='ui'
  clicks.get('mail-ideas')(null,{notify(){}})
  render()
  assert.ok(!clicks.has('send-idea'))
  clicks.get('show-global')(null,{notify(){}})
  render()
  assert.equal(view.mail.folder,'ideas')
  assert.equal(view.project,'')
  assert.ok(!clicks.has('send-idea'))
  view.idea.set_value('Perbaiki laporan')
  render()
  assert.ok(clicks.has('send-idea'))
  const waiting=await createPanel('Inbox',{decisions:[{...decision,status:'answered'},asked]})
  waiting.render()
  assert.ok(clicks.has('custom-lead') && !clicks.has('ask-lead'))
})

test('A refreshed Inbox cannot submit an option from a question that no longer occupies the reader',async () => {
  const {view,render} = await createPanel('Inbox',{decisions:[decision]})
  view.sync=assert.fail
  render()
  const stale = clicks.get('option-d-0')
  view.data = dashboard(JSON.stringify({...JSON.parse(panel()),decisions:[leadQuestion,decision]}))
  render()
  stale(null,{notify(){}})
  assert.ok(!view.choice && !clicks.has('option-d-0'))
})

test('Global QA questions identify the target in Inbox and Kanban, even with identical wording', async () => {
  const decisions = ['talpha','tbeta'].map((qa_recheck_task_id,i) =>
    ({...leadQuestion,id:'q'+i,qa_recheck_task_id}))
  const {view,render} = await createPanel('Inbox',{decisions})
  view.project = 'ui'
  view.sync = assert.fail
  const cx = {notify(){}}
  render()
  for (const [i,q] of decisions.entries()) {
    clicks.get('mail-row-'+i)(null,cx)
    render()
    const target = 'Cek ulang QA · '+q.qa_recheck_task_id
    assert.equal(texts.filter(s=>s===target).length,2)
    assert.ok(labels.some(s=>s.includes(target)))
    assert.ok(texts.includes('Koordinator global') && !clicks.has('related-'+q.id))
    assert.deepEqual(filterData(view.data,'ui',q.qa_recheck_task_id).open,[q])
  }
  clicks.get('option-q1-0')(null,cx)
  render()
  const stale = clicks.get('answer-q1')
  const changed = {...decisions[1],qa_recheck_task_id:'tother'}
  view.data = dashboard(JSON.stringify({...JSON.parse(panel()),decisions:[changed]}))
  stale(null,cx)
  assert.equal(canAnswer(view.data,decisions[1],decisions[1].options[0]),false)
  assert.throws(()=>dashboard(JSON.stringify({...JSON.parse(panel()),
    decisions:[{...changed,qa_recheck_task_id:{}}]})),/Invalid dashboard/)
  const board = await createPanel('Kanban',{decisions})
  board.render()
  for (const q of decisions) assert.ok(texts.includes('Cek ulang QA · '+q.qa_recheck_task_id))
  board.view.search.value = ()=>'TBETA'
  board.render()
  assert.ok(clicks.has('question-q1') && !clicks.has('question-q0'))
})

test('Inbox follows the visible conversation after a search or project change and an external answer', async t => {
  const old = exec
  t.after(()=>{exec=old})
  for (const filter of ['search','project']) {
    const second = {...decision,id:'other',task_id:'tests',question:'Ulangi tes?'}
    const data = {...JSON.parse(panel()),...named,decisions:[decision,second]}
    const {view,render} = await createPanel('Inbox',data)
    let pending
    const cx = {notify(){},spawn(fn){pending=fn(cx)}}
    const calls = []
    exec = (_,args) => {
      calls.push(args)
      return {code:0,stdout:JSON.stringify(data)}
    }
    const refresh = async () => { view.sync(cx); await pending; render() }
    await refresh()
    assert.equal(view.mail.id,decision.id)
    const stale = clicks.get('option-d-0')
    if (filter === 'search') {
      view.search.value = ()=>'Ulangi tes'
      view.filterChanged()
    } else {
      clicks.get('projects')(null,cx)
      render()
      clicks.get('project-1')(null,cx)
    }
    render()
    stale(null,cx)
    assert.ok(!view.choice && clicks.has('ask-other'))
    data.decisions[0] = {...decision,status:'answered',answer:'1'}
    await refresh()
    assert.deepEqual(view.mail,{folder:'open',id:'other'})
    assert.ok(clicks.has('ask-other') && !texts.includes('Tidak ada hasil'))
    data.decisions[1] = {...second,status:'answered',answer:'1'}
    await refresh()
    assert.deepEqual(view.mail,{folder:'answered',id:'other'})
    assert.ok(texts.includes('Jawaban · Ya'))
    assert.deepEqual(calls,Array(3).fill(['dashboard','--json']))
  }
})

test('Monitor explains why a queued QA pair needs two slots',async ()=>{
  const limits={active_workers:0,available_workers:1,max_workers:1,version:1}
  const {render}=await createPanel('Monitor',{limits,workers:[],
    queue_plan:{reserved_for_review:0,ready:1,waiting_for_pair:true,waiting_for_qa:true,next_tasks:[]}})
  render()
  assert.ok(texts.some(t=>t.includes('dua slot') && t.includes('QA') && !t.includes('reviewer')))
})

test('Board distinguishes interrupted publication from cleanup after a decision', async ()=>{
  const task={id:'tx',checkout:'/tmp/work',project:'api',state:'done',title:'Uji'}
  const {view,render}=await createPanel('Board',{tasks:[task],workers:[],decisions:[]})
  view.detail={id:'tx'}
  const calls=[]
  view.sync=(_,action)=>calls.push(action)
  const click=id=>{clicks.get(id)(null,{notify(){}});render()}
  render()
  click('preview-diff')
  const data={task_id:'tx',task_ids:['tx'],files:[],fingerprint:'plan',interrupted:'apply'}
  calls[0].result(data)
  render()
  assert.ok(!clicks.has('apply-diff') && !clicks.has('reject-diff'))
  click('rollback-diff')
  assert.deepEqual(calls[1].args,['diff','tx','--rollback'])
  calls[1].result({...data,rollback:true,can_restore:true,committed:false,fingerprint:'undo',
    unverified_directories:['nested']})
  render()
  assert.ok(texts.includes('Direktori tanpa catatan identitas tetap disimpan. Periksa nested.'))
  assert.ok(texts.includes('Batalkan perubahan parsial'))
  const stale=clicks.get('restore-diff')
  calls[1].result({...data,rollback:true,can_restore:true,committed:true,fingerprint:'clean'})
  render()
  assert.ok(texts.includes('Bersihkan sisa cadangan'))
  stale(null,{notify(){}})
  assert.equal(calls.length,2)
  click('restore-diff')
  assert.deepEqual(calls[2].args,['diff','tx','--restore','clean'])
  calls[2].result({decision:'recovered',committed:true})
  assert.equal(view.message,'Sisa cadangan dibersihkan.')
})

test('Blocked recovery shows the actual worker receipt and rejects stale choices', async () => {
  const q = {...leadQuestion, blocked_report_id:'a13', resume_options:['1']}
  const open = await createPanel('Inbox',{decisions:[q]})
  assert.equal(canAnswer(open.view.data, {...q,blocked_report_id:'old'}, q.options[0]),false)
  assert.equal(canAnswer(open.view.data, {...q,resume_options:['2']}, q.options[0]),false)
  for (const [recovery_state,expected] of [
    ['held','Tetap terhambat'], ['queued','Menunggu konfirmasi worker'], ['acked','Worker menerima arahan']
  ]) {
    const closed = {...q, status:'forwarded',phase:'resumed',answer:'1',recovery_state}
    const {view,render} = await createPanel('Inbox',{decisions:[closed]})
    view.sync=assert.fail
    render()
    assert.ok(texts.includes(expected),expected)
  }
})

test('Monitor init folds task settings with a summary and schedule form keeps permanent field labels', async t => {
  const previous = {props, exec, InputState:InputState.new, ScrollHandle:ScrollHandle.new}
  t.after(() => {
    props = previous.props
    exec = previous.exec
    InputState.new = previous.InputState
    ScrollHandle.new = previous.ScrollHandle
  })
  const makeField = () => {
    let val = ''
    return {value:() => val, set_value:v => {val = v}, on() {}, blur() {}}
  }
  InputState.new = makeField
  ScrollHandle.new = () => ({scroll_to_item() {}})
  props = () => ({})
  exec = async () => ({code:1, stdout:''})
  const {view, render} = await createPanel('Monitor', {limits, notifications:{enabled:false}, recurring:[]})
  let pending
  const cx = {notify() {}, spawn(fn) { pending = fn(cx) }, timer:{every() {}}}
  exec = async (_, args) => args[0] === 'dashboard'
    ? {code:0, stdout:JSON.stringify({...JSON.parse(panel()), limits, notifications:{enabled:false}, recurring:[]})}
    : {code:1, stdout:''}
  view.init({}, cx)
  await pending
  view.tab = 'Monitor'
  render()
  assert.ok(view.folded.has('monitor-settings'))
  assert.ok(texts.includes('Model · Notifikasi · Jadwal · Salinan'))
  assert.ok(!clicks.has('new-schedule'))
  clicks.get('fold-monitor-settings')(null, cx)
  render()
  assert.ok(!texts.includes('Model · Notifikasi · Jadwal · Salinan'))
  assert.ok(clicks.has('new-schedule'))
  clicks.get('new-schedule')(null, cx)
  render()
  for (const heading of ['Nama jadwal', 'Alias proyek', 'Interval (menit)', 'Mulai pertama (opsional)', 'Instruksi worker baca']) {
    assert.ok(texts.includes(heading), heading)
  }
})

test('Diff viewer annotates hunk line numbers without counting no-newline markers', async () => {
  const task = {id:'t1', checkout:'/tmp/edit', project:'ui', state:'done', title:'Ubah'}
  const {view, render} = await createPanel('Board', {tasks:[task], workers:[], decisions:[]})
  view.detail = {id:'t1'}
  const diff = [
    '--- a/states.json',
    '+++ b/states.json',
    '@@ -1,3 +1,4 @@',
    ' [',
    '-  "done"',
    '\\ No newline at end of file',
    '+  "done",',
    '+  "cancelled"',
    ' ]',
  ].join('\n')
  view.diff = {id:'t1', index:0, page:0, data:{task_id:'t1', fingerprint:'fp', can_apply:true, can_reject:true,
    files:[{path:'states.json', status:'modified', diff}]}}
  render()
  for (const token of ['@@ -1,3 +1,4 @@', '-  "done"', '+  "cancelled"', '1', '2', '3', '4']) {
    assert.ok(texts.includes(token), token)
  }
  assert.ok(clicks.has('reject-diff') && clicks.has('apply-diff'))
})

test('Board sub-menu switches between Semua, Koordinator, Agen and Tugas with project details', async () => {
  const richProjects = [
    {alias:'ui', root:'/repos/antarmuka', kind:'git'},
    {alias:'docs', root:'/repos/panduan-app', kind:'folder'},
  ]
  const richWorkers = [
    {...worker, display_name:martina, provider:'codex', requested:'gpt-5.5', status:'working'},
    {...worker, task_id:'doc1', project:'docs', terminal:'t6', display_name:'Delfi Brea [DOCS]', provider:'claude', requested:'sonnet', status:'idle'},
  ]
  const richTasks = [
    {id:'job', title:'Ubah menu', project:'ui', state:'running', phase:'implementation', mode:'write',
      paths:['a.js','b.js'], checkout:'/tmp/checkouts/job-wt', summary:'Memeriksa menu', terminal:'t4', attempt_id:'owner', display_name:martina, job:'FE'},
    {id:'doc1', title:'Perbarui panduan', project:'docs', state:'review', phase:'report', mode:'read',
      summary:'Laporan siap', terminal:'t6', attempt_id:'owner', display_name:'Delfi Brea', job:'DOCS'},
  ]
  const {view, render} = await createPanel('Board', {
    projects:richProjects, coordinator:named.coordinator, workers:richWorkers, tasks:richTasks, decisions:[], limits,
  })
  const calls = [], cx = {notify(){}}
  view.sync = (_, action) => calls.push(action.args)
  const click = id => { assert.ok(clicks.has(id), id); clicks.get(id)(null, cx); render() }
  render()
  for (const id of ['board-section-all', 'board-section-lead', 'board-section-agents', 'board-section-tasks']) {
    assert.ok(clicks.has(id), id)
  }
  // Default "all" shows project-grouped agents with basename (not full root) and work tags.
  for (const token of ['Git', 'Folder', 'antarmuka', 'panduan-app', 'Implementasi', 'Tulis · 2 file', 'Codex · gpt-5.5', 'Salinan · job-wt', 'Baca', 'Claude Code · sonnet']) {
    assert.ok(texts.includes(token), token)
  }
  assert.ok(!texts.includes('/repos/antarmuka') && tooltips.includes('/repos/antarmuka'))
  assert.ok(tooltips.includes('/tmp/checkouts/job-wt'))
  // Focus on Agen: shows full project paths, progress summary, and project memory shortcut.
  click('board-section-agents')
  assert.ok(!clicks.has('open-flow') && !clicks.has('task-job'))
  assert.ok(texts.includes('/repos/antarmuka') && texts.includes('/repos/panduan-app'))
  assert.ok(texts.includes('Memeriksa menu') && clicks.has('agent-notes-ui'))
  // Opening an agent shows Detail agen and full project root inside detail-agents.
  click('worker-0')
  assert.ok(texts.includes('Detail agen') && texts.includes('/repos/antarmuka') && texts.includes('Folder kerja · job-wt'))
  click('back')
  // Focus on Koordinator: shows registered projects list and click-to-filter.
  click('board-section-lead')
  assert.ok(texts.includes('Proyek terdaftar') && texts.includes('/repos/antarmuka') && !clicks.has('worker-0'))
  click('board-project-0')
  assert.equal(view.project, 'ui')
  click('board-project-0')
  assert.equal(view.project, '')
  // Focus on Tugas: hides coordinator and agents, keeps stage filters and task cards.
  click('board-section-tasks')
  assert.ok(!clicks.has('open-flow') && !clicks.has('worker-0') && clicks.has('task-job'))
  // Clicking the active sub-menu again toggles back to Semua.
  click('board-section-tasks')
  assert.equal(view.boardSection, 'all')
  assert.ok(clicks.has('open-flow') && clicks.has('worker-0') && clicks.has('task-job'))
  assert.deepEqual(calls, [])
})

test('Switching Board sub-menu cancels pending coordinator and worker refresh confirmations', async () => {
  const id = oldWorker.session_id
  const coordinator = {...named.coordinator, runtime_current:false, refresh_target:'c0123456789abcdef/3'}
  const {view, render} = await createPanel('Board', {...workerBoard, coordinator})
  const cx = {notify(){}}
  view.sync = assert.fail
  const click = key => { assert.ok(clicks.has(key), key); clicks.get(key)(null, cx); render() }
  render()
  click('upgrade')
  const staleLead = clicks.get('upgrade-resume')
  click('board-section-tasks')
  assert.ok(!clicks.has('upgrade-resume'))
  staleLead(null, cx)
  click('board-section-all')
  click('upgrade-' + id)
  const staleWorker = clicks.get('upgrade-resume-' + id)
  click('board-section-lead')
  assert.ok(!clicks.has('upgrade-resume-' + id))
  staleWorker(null, cx)
  click('board-section-agents')
  assert.ok(clicks.has('upgrade-' + id))
})

test('Board integration banner jumps straight to Tes gabungan with peer checkouts and structured sections', async () => {
  const longTitle = 'Instruksi panjang '.repeat(20).trim()
  const paths = Array.from({length:8}, (_, i) => 'src/file' + (i + 1) + '.ts')
  const group = [
    {project:'proyek', state:'review', checkout:'/tmp/checkouts/t1'},
    {project:'proyek', state:'review', checkout:'/tmp/checkouts/t2'},
  ]
  const t1 = {
    id:'t1', request_id:'req-gabungan', project:'proyek', title:longTitle, mode:'write',
    state:'review', approval:'automatic', paths, checkout:'/tmp/checkouts/t1',
    display_name:'Gemma Triay', job:'FULLSTACK', integration_group:group,
    report:{summary:'Ringkas t1', base_sha:'abcdef1234567890', changed_files:['src/file1.ts'],
      evidence:[{path:'src/file1.ts', line:10, finding:'Sesuai'}],
      checks:[{name:'unit', result:'PASS'}], gaps:['Cek gabungan']},
  }
  const t2 = {
    id:'t2', request_id:'req-gabungan', project:'proyek', title:'Uji QA', mode:'write',
    state:'review', approval:'automatic', paths:['tests/qa.mjs'], checkout:'/tmp/checkouts/t2',
    display_name:'Bea González', job:'QA', integration_group:group,
  }
  const {view, render} = await createPanel('Board', {projects:[{alias:'proyek', root:'/repos/proyek'}], tasks:[t1, t2], workers:[], decisions:[]})
  const cx = {notify() {}}
  view.checks = {value:() => '', blur() {}, set_value() {}}
  view.sync = assert.fail
  const click = id => { assert.ok(clicks.has(id), id); clicks.get(id)(null, cx); render() }
  render()
  // Board banner links straight into Detail tugas -> Tes gabungan.
  assert.ok(clicks.has('board-integration') && texts.includes('Tes gabungan · 2 salinan'))
  click('board-integration')
  assert.equal(view.detail.id, 't1')
  assert.equal(view.detailSection, 'integration')
  // Long title is collapsed with toggle; Tes gabungan shows agent names, Tugas ini, and clickable peer.
  assert.ok(clicks.has('toggle-detail-title') && texts.includes('Lihat instruksi lengkap'))
  assert.ok(texts.includes('Tes gabungan · req-gabungan') && texts.includes('Tugas ini'))
  assert.ok(texts.includes('Gemma Triay [FULLSTACK]') && texts.includes('Bea González [QA]'))
  assert.ok(clicks.has('integration-peer-t2') && !clicks.has('integration-peer-t1'))
  assert.ok(!clicks.has('preview-diff') && !clicks.has('verify-history'))
  // Clicking the active submenu returns to Semua, where Tes gabungan appears before report and long paths are collapsed.
  click('detail-section-integration')
  assert.equal(view.detailSection, 'all')
  assert.ok(texts.indexOf('Tes gabungan · req-gabungan') < texts.indexOf('Ringkas t1'))
  assert.ok(clicks.has('toggle-detail-paths') && texts.includes('+ 3 file lainnya disembunyikan'))
  click('toggle-detail-paths')
  assert.ok(texts.includes('Ringkas daftar') && !texts.includes('+ 3 file lainnya disembunyikan'))
  click('toggle-detail-title')
  assert.ok(texts.includes('Ringkas instruksi') && texts.includes(longTitle))
  // Report sections fold cleanly.
  click('fold-report-evidence')
  assert.ok(!texts.includes('Sesuai'))
  // Clicking a sibling checkout opens that sibling task detail cleanly.
  click('integration-peer-t2')
  assert.equal(view.detail.id, 't2')
  assert.equal(view.detailSection, 'all')
  assert.ok(clicks.has('integration-peer-t1'))
})

test('Switching Detail tugas sub-menu cancels pending worker refresh confirmations', async () => {
  const id = oldWorker.session_id
  const {view, render} = await createPanel('Board', workerBoard)
  const cx = {notify() {}}
  view.sync = assert.fail
  const click = key => { assert.ok(clicks.has(key), key); clicks.get(key)(null, cx); render() }
  view.select('Board', {id:workerBoard.tasks[0].id})
  render()
  click('upgrade-' + id)
  const stale = clicks.get('upgrade-resume-' + id)
  click('detail-section-report')
  assert.ok(!clicks.has('upgrade-resume-' + id))
  stale(null, cx)
  click('detail-section-activity')
  assert.ok(clicks.has('upgrade-' + id))
})

test('Board follows automatic tests and only offers the latest PASS once', async () => {
  const group = ['a','b'].map(task_id => ({task_id,project:'ui',checkout:'/tmp/' + task_id}))
  const task = {...named.tasks[0], state:'review', request_id:'both', integration_group:group}
  const {view,render} = await createPanel('Board', {...named,tasks:[task],integrations:{}})
  view.checks = {value:() => '', blur() {}, set_value() {}}
  const calls = [], cx = {notify() {}}
  view.sync = (_,action) => calls.push(action?.args)
  const show = state => {
    view.data.integrations.both = {state,run:{id:'r1',state,request_id:'both',automatic:{},
      checks:[{project:'ui',state,argv:['test'],output:'hasil terkini'}],tasks:[],repairs_left:1,
      ...(state === 'REPAIRING' && {repair:{diagnosis:'Perbaiki tabel'}})}}
    render()
  }
  view.data.integrations.both = {state:'WAITING'}
  render()
  assert.ok(texts.includes('Menunggu Claudia memulai tes · 2 salinan'))
  clicks.get('board-integration')(null,cx)
  render()
  assert.ok(!texts.some(s => s.includes('tes.json') || s === 'Catat tes lulus'))
  for (const state of ['RUNNING','FAIL','REPAIRING','ERROR','STALE']) {
    show(state)
    assert.ok(!clicks.has('accept-run') && !texts.includes('Catat tes lulus'))
  }
  for (const state of ['RUNNER','RUNNER_BLOCKED']) {
    view.data.integrations.both = {state,runner:{task_id:'runner-1',task_state:'queued'}}
    render()
    assert.ok(texts.some(s => s.includes('INTEGRATION · runner-1')))
    assert.ok(!clicks.has('accept-run') && !texts.includes('Catat tes lulus'))
  }
  show('REPAIRING')
  delete view.data.integrations.both.run.repair
  render()
  assert.ok(texts.some(t => t.includes('tugas tulis tambahan')))
  show('PASS')
  const stale = clicks.get('accept-run')
  view.data.integrations.both.state = 'REVIEWING'
  view.data.integrations.both.reviewers = [{project:'ui',task_id:'review1',state:'running'}]
  render()
  assert.ok(texts.some(s => s.includes('Reviewer ui · review1')))
  assert.ok(!clicks.has('accept-run') && !texts.includes('Catat tes lulus'))
  view.data.integrations.both.state = 'REVIEW_BLOCKED'
  render()
  assert.ok(texts.some(s => s.includes('Periksa tugas reviewer')))
  assert.ok(!clicks.has('accept-run'))
  show('RUNNING')
  stale(null,cx)
  assert.deepEqual(calls,[])
  view.select('Board')
  show('PASS')
  assert.ok(texts.includes('Tes gabungan siap dikonfirmasi · 2 salinan'))
  clicks.get('board-integration')(null,cx)
  render()
  assert.ok(texts.includes('hasil terkini'))
  clicks.get('accept-run')(null,cx)
  assert.deepEqual(calls,[['confirm-integration','both','--revision','2','--run-id','r1']])
  view.data.integrations.both = {state:'CONFIRMED'}
  render()
  assert.ok(!clicks.has('accept-run') && !texts.includes('Catat tes lulus'))
  view.select('Board')
  render()
  assert.ok(!clicks.has('board-integration'))
})

test('Board allows a single extra repair only for the current exhausted automatic failure', async () => {
  const group = ['a','b'].map(task_id => ({task_id,project:'ui',checkout:'/tmp/' + task_id}))
  const task = {...named.tasks[0], state:'review', request_id:'both', integration_group:group}
  const {view,render} = await createPanel('Board', {...named,tasks:[task],integrations:{}})
  view.checks = {value:() => '', blur() {}, set_value() {}}
  const calls = [], cx = {notify() {}}
  view.sync = (_,action) => calls.push(action?.args)
  const show = overrides => {
    const run = {id:'r1',state:'FAIL',request_id:'both',automatic:{ui:{}},repairs_left:0,...overrides}
    view.data.integrations.both = {state:run.state,run}
    render()
  }
  show({})
  clicks.get('board-integration')(null,cx)
  render()
  const stale = clicks.get('allow-repair')
  assert.ok(stale)
  for (const change of [{repairs_left:1},{automatic:null},{state:'STALE'},{state:'PASS'}]) {
    show(change)
    assert.ok(!clicks.has('allow-repair'))
  }
  show({id:'r2'})
  stale(null,cx)
  assert.deepEqual(calls,[])
  clicks.get('allow-repair')(null,cx)
  assert.deepEqual(calls,[['integration','allow','both','r2']])
})

test('Removing a project requires explicit confirmation and keeps unrelated filters and searches', async t => {
  const before = exec
  t.after(() => { exec = before })
  const git = {alias:'api',root:'/repos/layanan',kind:'git'}
  const folder = {alias:'notes',root:'/docs/My Notes',kind:'folder'}
  for (const [tab, selected] of [['Board',true],['History',false]]) {
    const target = selected ? git : folder
    const remaining = selected ? [folder] : [git]
    const {view,render} = await createPanel(tab,{projects:[git,folder],workers:[],tasks:[]})
    view.search = TextareaState.new({value:'Gemma'})
    view.project = git.alias
    view.limit = 80
    const calls = []
    let pending
    const cx = {notify(){},spawn(fn){pending=fn(cx)}}
    exec = async (_,args) => {
      calls.push(args)
      return {code:0,stdout:JSON.stringify(args[0]==='dashboard'
        ? {...JSON.parse(panel(3)),projects:remaining,workers:[],tasks:[]} : target)}
    }
    function click(id) {assert.ok(clicks.has(id),id); clicks.get(id)(null,cx); render()}
    render()
    click('projects')
    assert.ok(labels.includes('Hapus proyek '+target.alias))
    click('remove-project-'+target.alias)
    assert.ok(texts.includes(target.alias) && texts.includes(target.root))
    assert.ok(texts.some(s=>s.includes('riwayat tugas tetap ada')))
    assert.equal(texts.includes('Filter akan kembali ke Semua proyek.'),selected)
    const stale = clicks.get('confirm-remove-project')
    click('cancel-remove-project')
    assert.equal(view.project,git.alias)
    assert.ok(view.picking)
    click('remove-project-'+target.alias)
    stale(null,cx)
    assert.deepEqual(calls,[])
    const confirm = clicks.get('confirm-remove-project')
    click('confirm-remove-project')
    assert.ok(texts.includes('Menghapus…') && !clicks.has('cancel-remove-project'))
    confirm(null,cx)
    await pending
    render()
    assert.deepEqual(calls,[['project','remove','--expected-root',target.root,'--',target.alias],['dashboard','--json']])
    assert.ok(view.picking && !view.projectForm && !clicks.has('remove-project-'+target.alias))
    assert.ok(texts.some(s=>s.includes(target.alias+' dihapus dari daftar proyek')))
    assert.equal(view.project,selected?'':'api')
    assert.equal(view.limit,selected?40:80)
    assert.equal(view.search.value(),'Gemma')
    assert.equal(view.tab,tab)
  }
})

test('Removal cannot target an open task, active session, replaced folder or stale confirmation', async t => {
  const before = exec
  t.after(() => { exec = before })
  const project = {alias:'api',root:'/repos/layanan',kind:'git'}
  const {view,render} = await createPanel('Board',{projects:[project],tasks:[],workers:[]})
  const cx = {notify(){},spawn:assert.fail}
  exec = assert.fail
  view.picking = true
  render()
  clicks.get('remove-project-api')(null,cx)
  render()
  const confirm = clicks.get('confirm-remove-project')
  assert.ok(confirm)
  for (const change of [{tasks:[{project:'api',state:'review'}]},
    {workers:[{project:'api'}]},{coordinator:{root:project.root}},
    {projects:[{...project,root:'/other'}]},{projects:[]}]) {
    Object.assign(view.data,{projects:[project],tasks:[],workers:[],coordinator:null},change)
    render()
    assert.ok(!clicks.has('confirm-remove-project'))
    confirm(null,cx)
  }
  Object.assign(view.data,{projects:[project],tasks:[{project:'api',state:'done'}]})
  render()
  assert.ok(clicks.has('confirm-remove-project'))
  view.select('History')
  confirm(null,cx)
  assert.ok(!view.projectForm)
  for (const tab of ['Inbox','Kanban']) {
    const overlay = await createPanel(tab,{projects:[project]})
    overlay.view.picking = true
    overlay.render()
    assert.ok(clicks.has('project-0') && !clicks.has('remove-project-api') && !clicks.has('edit-project-api'))
  }
})

test('A refused remove stays visible and external removal invalidates confirmation without retry', async t => {
  const before = exec
  t.after(() => { exec = before })
  const project = {alias:'api',root:'/repos/layanan',kind:'git'}
  const {view,render} = await createPanel('Board',{projects:[project]})
  view.project = project.alias
  view.picking = true
  const calls = []
  let pending, active = [project]
  const cx = {notify(){},spawn(fn){pending=fn(cx)}}
  exec = async (_,args) => {
    calls.push(args)
    if (args[0]==='project') return {code:1,stderr:'Masih ada sesi proyek yang aktif'}
    return {code:0,stdout:JSON.stringify({...JSON.parse(panel(3)),projects:active})}
  }
  render()
  clicks.get('remove-project-api')(null,cx)
  render()
  const confirm = clicks.get('confirm-remove-project')
  confirm(null,cx)
  await pending
  render()
  assert.equal(view.project,'api')
  assert.ok(texts.includes('Masih ada sesi proyek yang aktif') && view.projectForm)
  active = []
  clicks.get('refresh')(null,cx)
  await pending
  render()
  confirm(null,cx)
  assert.equal(view.project,'')
  assert.ok(!view.projectForm && clicks.has('add-project'))
  assert.ok(!texts.some(s=>s.includes('dihapus dari daftar')))
  assert.deepEqual(calls,[['project','remove','--expected-root',project.root,'--','api'],['dashboard','--json'],['dashboard','--json']])
})

test('Edit alias preselects the current name, saves once and keeps the same project filter', async t => {
  const before = exec
  t.after(() => { exec = before })
  const api = {alias:'api',root:'/repos/layanan',kind:'git'}
  const notes = {alias:'notes',root:'/docs/My Notes',kind:'folder'}
  for (const [tab, target, filter] of [['Board',api,'api'], ['History',notes,'api'], ['Board',notes,'']]) {
    const projects = [api,notes]
    const renamed = {...target,alias:'new.name-2'}
    const {view,render} = await createPanel(tab,{projects,workers:[],tasks:[]})
    view.search = TextareaState.new({value:'Gemma'})
    view.project = filter
    view.limit = 80
    let pending, range
    view.projectAlias.set_selected_range = value => {range=value}
    const calls = []
    const cx = {notify(){},spawn(fn){pending=fn(cx)}}
    exec = async (_,args) => {
      calls.push(args)
      const updated = projects.map(p=>p===target?renamed:p)
      return {code:0,stdout:JSON.stringify(args[0]==='dashboard'
        ? {...JSON.parse(panel(3)),projects:updated,workers:[],tasks:[]} : renamed)}
    }
    function click(id) {assert.ok(clicks.has(id),id); clicks.get(id)(null,cx); render()}
    function type(value) {view.projectAlias.set_value(value); render()}
    render()
    click('projects')
    assert.ok(labels.includes('Edit alias proyek '+target.alias))
    click('edit-project-'+target.alias)
    assert.equal(view.projectAlias.value(),target.alias)
    assert.deepEqual(range,{start:0,end:target.alias.length})
    assert.ok(texts.includes(target.root) && labels.includes('Alias baru'))
    assert.ok(!clicks.has('save-alias') && !texts.some(s=>s.includes('sudah dipakai')))
    for (const invalid of ['', 'a b', 'a'.repeat(81), 'api', 'notes']) {
      type(invalid)
      assert.ok(!clicks.has('save-alias'))
    }
    type(renamed.alias)
    const stale = clicks.get('save-alias')
    click('cancel-edit-project')
    click('edit-project-'+target.alias)
    assert.equal(view.projectAlias.value(),target.alias)
    type(renamed.alias)
    stale(null,cx)
    assert.deepEqual(calls,[])
    const save = clicks.get('save-alias')
    click('save-alias')
    assert.ok(texts.includes('Menyimpan…') && !clicks.has('cancel-edit-project'))
    save(null,cx)
    await pending
    render()
    assert.deepEqual(calls,[['project','rename','--expected-root',target.root,'--',target.alias,renamed.alias],['dashboard','--json']])
    assert.ok(view.picking && !view.projectForm && clicks.has('edit-project-'+renamed.alias))
    assert.ok(texts.includes('Alias '+target.alias+' diubah menjadi '+renamed.alias+'.'))
    assert.equal(view.project,filter===target.alias?renamed.alias:filter)
    assert.equal(view.limit,80)
    assert.equal(view.search.value(),'Gemma')
    assert.equal(view.tab,tab)
  }
})

test('Edit alias rechecks tasks, sessions, folder, input and collisions before sending', async () => {
  const project = {alias:'api',root:'/repos/api',kind:'git'}
  const {view,render} = await createPanel('Board',{projects:[project],tasks:[],workers:[]})
  view.picking = true
  const cx = {notify(){},spawn:assert.fail}
  render()
  clicks.get('edit-project-api')(null,cx)
  view.projectAlias.set_value('svc')
  render()
  const save = clicks.get('save-alias')
  view.projectAlias.set_value('other')
  save(null,cx)
  view.projectAlias.set_value('svc')
  for (const change of [{tasks:[{project:'api',state:'review'}]},
    {workers:[{project:'api'}]},{coordinator:{root:project.root}},
    {projects:[{...project,root:'/other'}]},{projects:[project,{alias:'svc',root:'/svc',kind:'git'}]}]) {
    Object.assign(view.data,{projects:[project],tasks:[],workers:[],coordinator:null},change)
    render()
    assert.ok(!clicks.has('save-alias'))
    save(null,cx)
  }
})

test('A failed alias edit keeps the input and a conflicting refresh never claims success', async t => {
  const before = exec
  t.after(() => { exec = before })
  const project = {alias:'api',root:'/repos/api',kind:'git'}
  const {view,render} = await createPanel('Board',{projects:[project]})
  view.picking = true
  view.project = 'api'
  let pending, refused = true
  const cx = {notify(){},spawn(fn){pending=fn(cx)}}
  exec = async (_,args) => {
    const renamed = {...project,alias:'svc'}
    if (args[0]==='project') return refused ? {code:1,stderr:'Alias sudah dipakai'} : {code:0,stdout:JSON.stringify(renamed)}
    const projects = refused ? [project] : [{...renamed,root:'/other'}]
    return {code:0,stdout:JSON.stringify({...JSON.parse(panel(refused?3:4)),projects})}
  }
  render()
  clicks.get('edit-project-api')(null,cx)
  view.projectAlias.set_value('svc')
  render()
  clicks.get('save-alias')(null,cx)
  await pending
  render()
  assert.equal(view.project,'api')
  assert.equal(view.projectAlias.value(),'svc')
  assert.ok(texts.includes('Alias sudah dipakai') && view.projectForm)
  refused = false
  clicks.get('save-alias')(null,cx)
  await pending
  render()
  assert.equal(view.project,'')
  assert.ok(!view.projectForm && texts.some(s=>s.includes('Daftar proyek berubah')))
  assert.ok(!texts.some(s=>s.includes('diubah menjadi')))
})
