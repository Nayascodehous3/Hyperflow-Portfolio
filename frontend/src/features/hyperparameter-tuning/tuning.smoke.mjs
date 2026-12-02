import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import { test } from 'node:test'
import { JSDOM } from 'jsdom'

test('built tuning page measures, ranks, restores and deletes runs', {timeout:30000}, async t => {
  const live = process.env.HYPERFLOW_TEST_ORIGIN
  const {window} = new JSDOM('<div id="root"></div>', {url:'http://localhost:5173/hyperparameter-tuning'})
  const doc = window.document
  t.after(() => window.close())
  window.matchMedia = () => ({matches:false, addListener(){}, removeListener(){}})
  // Vite lazy routes wait for stylesheet links. jsdom does not load those assets
  // from the browser origin, so signal only CSS load events.
  const styles = new window.MutationObserver(records => {
    for (const record of records) for (const node of record.addedNodes) {
      if (node.rel === 'stylesheet') node.dispatchEvent(new window.Event('load'))
    }
  })
  styles.observe(doc.head, {childList:true})
  t.after(() => styles.disconnect())
  const assets = new URL('../../../dist/assets/',import.meta.url)
  const source = (await readFile(new URL('../../../../demo_fixtures/gradient_boosting/good_gradient_boosting.py',import.meta.url),'utf8')).replace(/\r\n/g,'\n')
  const otherSource = "import pandas as pd\ndf = pd.read_csv('uploaded.csv')"
  const calls = []
  const model = {label:'GradientBoostingClassifier',id:'fit-0',mode:'automatic',metrics:{accuracy:'max',f1_score:'max'},
    params:{max_depth:2,enabled:false,zero:0,unset:null,obsolete:'deprecated'}}
  const base = {run_id:'a',run_code:'run_a',source:'BASELINE',primary_metric:'accuracy',source_digest:'digest',
    model_name:model.label,validation_entry:model,validation_metrics:{accuracy:.8,f1_score:.89},test_metrics:{accuracy:.7},
    ai_validation_metrics:null,benchmarks:{},duration_seconds:.5,hyperparameters:model.params,
    dataset_id:'wine-id',dataset:{name:'Wine',source:'sklearn',id:'wine-id'},scope:'wine',timestamp:'2025-01-01T00:00:00Z'}
  const child = {...base,run_id:'b',run_code:'run_b',source:'AI_RERUN',primary_metric:'f1_score',script_source:source,
    hyperparameters:{max_depth:3},validation_metrics:{accuracy:.9,f1_score:.88},timestamp:'2025-01-02T00:00:00Z'}
  const other = {...base,run_id:'c',run_code:'run_c',source:'MANUAL',source_digest:'other',script_source:otherSource,
    model_name:'RandomForestClassifier',dataset_id:'csv-id',scope:'csv',dataset:{name:'tiny.csv',source:'upload',id:'csv-id'},
    timestamp:'2025-01-03T00:00:00Z'}
  const saved = [base,child]
  const diff = {classification:'Improved',metrics:{accuracy:{before:.8,after:.9,delta:.1,outcome:'Improved'}}}
  const summary = {run_id:'b',parent_run_id:'a',baseline_run_id:'a',best_run_id:'a',previous_best_run_id:'a',
    primary_vs_previous_best:'Regressed',previous_best_validation:diff,comparison:{validation_metrics:diff,test_metrics:diff},
    parameter_changes:{max_depth:{before:2,after:3}}}
  const standalone = id => ({run_id:id,parent_run_id:null,baseline_run_id:id,best_run_id:id,previous_best_run_id:null})
  let failAnalyze = true
  const realFetch = globalThis.fetch
  const http = async (url, opts = {}) => {
    const {pathname:path, search} = new URL(url,window.location.href)
    const body = opts.body && JSON.parse(opts.body)
    calls.push({path,search,body,method:opts.method})
    await new Promise(r => setTimeout(r,40))
    if (path === '/model/analyze' && failAnalyze) {
      failAnalyze = false
      return Response.json({detail:'Analyze failed; try again.'},{status:400})
    }
    if (path === '/api/issues' || path === '/testing/suites/match') return Response.json(path === '/api/issues' ? [] : null)
    if (live) return realFetch(new URL(path + search,live),opts)
    if (opts.method === 'DELETE') {
      const id = path.split('/')[3]
      if (id === 'a' && saved.includes(child)) {
        return Response.json({detail:'Delete dependent runs first: b'},{status:409})
      }
      if (id) saved.splice(saved.findIndex(r => r.run_id === id),1)
      else saved.length=0
      return Response.json({deleted:true})
    }
    if (path.endsWith('/analyze')) return Response.json({models:[body.source===otherSource ? {...model,label:other.model_name} : model],
      source_digest:body.source===otherSource ? 'other' : 'digest',frameworks:['sklearn'],unresolved:[]})
    if (path === '/model/runs') {
      if (body && body.source === otherSource) { saved.push(other); return Response.json(standalone('c')) }
      if (body) return Response.json(standalone('a'))
      return Response.json(saved.map(r => ({...r,is_best:r!==child,
        best_metrics:r===child ? ['accuracy'] : r===base && saved.includes(child) ? ['f1_score'] : ['accuracy','f1_score']})))
    }
    if (path.endsWith('/recommend')) return Response.json({proposal_id:'p',parent_run_id:path.split('/')[3],
      resolved_params:{max_depth:3},reasoning:'Improve validation accuracy.',expected_impact:'Higher accuracy.'})
    const id = path.split('/')[3]
    if (path.endsWith('/rerun') || path.endsWith('/compare') && id==='b') return Response.json(summary)
    if (path.endsWith('/compare')) return Response.json({...standalone(id),
      comparison_metric:new URLSearchParams(search).get('metric') ?? 'accuracy'})
    return Response.json(saved.find(r => r.run_id===id))
  }
  for (const [key,value] of Object.entries({window,document:doc,navigator:window.navigator,
    localStorage:window.localStorage,MutationObserver:window.MutationObserver,HTMLElement:window.HTMLElement,
    FormData:window.FormData,fetch:http})) {
    const previous = Object.getOwnPropertyDescriptor(globalThis,key)
    Object.defineProperty(globalThis,key,{configurable:true,value})
    t.after(() => previous ? Object.defineProperty(globalThis,key,previous) : delete globalThis[key])
  }
  const entry = (await readdir(assets)).find(name => /^index-.*\.js$/.test(name))
  await import(new URL(entry,assets).href)
  async function find(selector,text='') {
    const until = Date.now() + (live ? 45000 : 3000)
    do {
      const el = [...doc.querySelectorAll(selector)].find(el => el.textContent.includes(text) && !el.matches(':disabled'))
      if (el) return el
      const error = doc.querySelector('[role="alert"]')
      if (live && error && !error.textContent.includes('try again.')) assert.fail(error.textContent)
      await new Promise(r => setTimeout(r,20))
    } while (Date.now()<until)
    assert.fail('Missing '+selector+' '+text+' '+doc.body.textContent)
  }
  async function click(text) { (await find('button',text)).click() }
  function edit(value) {
    const field = doc.querySelector('textarea')
    Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set.call(field,value)
    field.dispatchEvent(new window.Event('input',{bubbles:true}))
  }
  const controls = name => [...doc.querySelectorAll('label')].find(el=>el.textContent.startsWith(name))?.querySelector('select')
  function filter(name,value) {
    const control = controls(name)
    control.value=value
    control.dispatchEvent(new window.Event('change',{bubbles:true}))
  }
  async function upload(selector,file) {
    const input=await find(selector)
    Object.defineProperty(input,'files',{configurable:true,value:[file]})
    input.dispatchEvent(new window.Event('change',{bubbles:true}))
    await new Promise(r=>setTimeout(r,35))
  }

  ;(await find('nav button','Hyperparameter Tuning')).click()
  await find('h1','Hyperparameter Tuning')
  edit(source)
  await click('Analyze Script')
  await find('[role=status]','Analyzing')
  assert.ok(doc.querySelector('fieldset').disabled)
  await find('[role=alert]','try again')
  await click('Analyze Script')
  await find('details','Detected hyperparameters')
  assert.ok([...doc.querySelectorAll('button')].find(b=>b.textContent==='Run Model').disabled)
  assert.doesNotMatch(controls('Detected model').selectedOptions[0].textContent,/fit-\d/)
  assert.doesNotMatch(controls('Optimization metric').selectedOptions[0].textContent,/\((max|min)\)/)
  if (!live) {
    const params=await find('details','Detected hyperparameters')
    assert.match(params.textContent,/enabledfalse/)
    assert.match(params.textContent,/zero0/)
    const extra = params.querySelector("details")
    assert.equal(extra.open,false)
    assert.match(extra.textContent,/unset|obsolete/)
  }
  doc.querySelector('[type=checkbox]').click()
  await click('Run Model')
  await find('h3','Manual Run')
  await find('th','Test')
  assert.equal(doc.querySelector('.run-score-table tbody tr td:nth-child(3)').textContent,'—')
  assert.doesNotMatch(doc.body.textContent,/Dataset identity/)
  await click('Get AI Recommendations')
  await find('h3','Expected impact')
  assert.equal(calls.filter(c=>c.path.endsWith('/rerun')).length,0)
  await click('Approve & Run')
  await find('summary','Parent validation summary')
  await find('summary','Experiment lineage')
  await find('li','Selected Run')
  await find('li','Starting Run')
  if (!live) assert.equal(doc.querySelectorAll('.tuning-lineage li').length,2)
  await click('Continue Optimizing')
  await find('h3','Reasoning')
  const previousRecommendations=calls.filter(c=>c.path.endsWith('/recommend'))
  assert.equal(previousRecommendations.length,2)
  assert.notEqual(previousRecommendations[0].path,previousRecommendations[1].path)
  edit('# different script')
  await click('Experiment History')
  ;(await find('tbody button.run-link')).click()
  await find('h2','Run details')

  window.confirm=()=>false
  await click('Continue Optimizing')
  assert.match(doc.querySelector('[aria-pressed="true"]').textContent,/Experiment History/)
  window.confirm=()=>true
  await click('Continue Optimizing')
  await find('.model-results h3','AI Rerun')
  assert.equal(doc.querySelector('textarea').value,source)
  assert.equal(controls('Optimization metric').disabled,true)
  if (!live) assert.equal(controls('Optimization metric').value,'f1_score')
  assert.equal(calls.filter(c=>c.path==='/model/runs' && c.body).length,1)
  await click('Continue Optimizing')
  await find('h3','Expected impact')
  assert.equal(calls.filter(c=>c.path.endsWith('/recommend')).at(-1).path,previousRecommendations[1].path)
  if (live) return

  edit('# new source')
  await upload('input[accept=".py"]',new File([otherSource],'train.py'))
  const csv='x,target\n1,0\n2,1\n'
  await upload('input[accept=".csv"]',new File([csv],'tiny.csv'))
  await click('Analyze Script')
  await find('details','Detected hyperparameters')
  doc.querySelector('[type=checkbox]').click()
  await click('Run Model')
  await find('p','Using saved CSV')
  assert.deepEqual(calls.filter(c=>c.path==='/model/runs' && c.body).at(-1).body.upload,
    {filename:'tiny.csv',base64:Buffer.from(csv).toString('base64')})

  await click('Experiment History')
  await find('tbody button[title="c"]')
  assert.doesNotMatch(controls('Dataset').textContent,/csv-id|wine-id/)
  filter('Dataset','wine-id')
  filter('Type','BASELINE')
  await find('td','Manual Run')
  assert.equal(doc.querySelectorAll('tbody button.run-link').length,1)
  filter('Type','')
  filter('Rank by','f1_score')
  await find('td','Best F1')
  assert.equal(doc.querySelector('tbody button.run-link').title,'a')
  ;(await find('tbody button[title="a"]')).click()
  await find('h2','Run details')
  assert.ok(calls.some(c=>c.path==='/model/runs/a/compare' && c.search==='?metric=f1_score'))
  window.confirm=()=>false
  await click('Delete Run')
  assert.equal(calls.filter(c=>c.method==='DELETE').length,0)
  window.confirm=()=>true
  await click('Delete Run')
  await find('[role=alert]','Delete dependent runs first')
  assert.equal(doc.querySelector('tbody button[aria-current="true"]').title,'a')

  // Legacy records require the original script, supplied by paste or file.
  await click('Continue Optimizing')
  await find('p','Load the original script')
  await upload('input[accept=".py"]',new File([source],'original.py'))
  await click('Analyze Script')
  await find('button','Get AI Recommendations')
  assert.ok(![...doc.querySelectorAll('button')].some(button=>button.textContent==='Run Model'))

  await click('Experiment History')
  ;(await find('tbody button[title="b"]')).click()
  await find('h2','Run details')
  await click('Delete Run')
  await find('tr:has(button[title="a"]) td','Best Accuracy')
  assert.equal(doc.querySelector('tbody button[title="b"]'),null)
  assert.doesNotMatch(doc.body.textContent,/Run details/)
  const deletes=()=>calls.filter(c=>c.method==='DELETE')
  window.confirm=()=>false
  await click('Clear all history')
  assert.equal(deletes().length,2)
  window.confirm=()=>true
  await click('Clear all history')
  await find('p','No saved runs yet.')
  assert.equal(deletes().length,3)
  assert.ok(deletes().every(c=>c.search==='?confirm=true'))
})
