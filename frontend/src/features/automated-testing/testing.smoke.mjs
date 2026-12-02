import assert from 'node:assert/strict'
import { readdir } from 'node:fs/promises'
import { test } from 'node:test'
import { JSDOM } from 'jsdom'

test('Testing previews benchmarks, restores runs, and displays benchmark reports', {timeout:15000}, async t => {
  const {window} = new JSDOM('<div id="root"></div>', {url:'http://localhost:5173/automated-testing'})
  window.matchMedia = () => ({matches:false, addListener(){}, removeListener(){}})
  t.after(() => window.close())
  const doc = window.document
  const calls = []
  const data = [
    {run_id:'classifier',model_name:'Classifier',dataset:{name:'Wine',source:'sklearn'},
      source:'BASELINE',timestamp:'2026-12-01T08:00:00Z',duration_seconds:.5,primary_metric:'accuracy_score',validation_metrics:{accuracy_score:.94},directions:{accuracy_score:'max'}},
    {run_id:'regressor',model_name:'Regressor',dataset:{name:'Diabetes',source:'sklearn'},
      source:'AI_RERUN',timestamp:'2026-12-01T09:00:00Z',duration_seconds:1,
      primary_metric:'mean_absolute_error',validation_metrics:{mean_absolute_error:.3},directions:{mean_absolute_error:'min'},
      benchmark:{status:'Outdated',passed:0,total:1}},
  ]
  const savedScript = '# saved Python'
  let suite = null
  const upload = {filename:'training.csv',base64:'eCx5Cg=='}
  const draftSource = '# benchmark Python'
  const currentSuite = {id:'regression-suite',name:'Regression checks',revision:2}
  const previousSuite = {...currentSuite,revision:1}
  const benchmarkCase = {metric:'mean_absolute_error',name:'MAE target',direction:'min', target:.25,
    actual:.3,status:'failed',failure:'Expected at most 0.25.'}
  const outdated = {status:'Outdated',suite:currentSuite,evaluated_suite:previousSuite,passed:0,total:1,cases:[benchmarkCase]}
  const compared = {classification:'Improved',metrics:{
    mean_absolute_error:{before:.4,after:.3,delta:-.1,outcome:'Improved'},
  }}
  const http = async (url, options = {}) => {
    const path = new URL(url,window.location.href).pathname
    const body = options.body && JSON.parse(options.body)
    calls.push({path,body})
    if (path === '/api/issues') return Response.json([])
    if (path === '/testing/suites') {
      if (!body) return Response.json(suite ? [suite] : [])
      suite = {id:'suite1', name:body.name, benchmarks:body.benchmarks, revision:1,
        model_name:'Classifier', directions:{accuracy_score:'max'}, dataset:{name:'training.csv', source:'upload'}}
      assert.equal(body.source, draftSource)
      assert.deepEqual(body.upload, upload)
      return Response.json(suite, {status:201})
    }
    if (path === '/testing/suites/preview') return Response.json({dataset:{name:'training.csv',source:'upload'},
      cases:[{name:'Accuracy meets its validation benchmark', metric:'accuracy_score', direction:'max', target:0.9}]})
    if (path === '/testing/suites/suite1') return Response.json({...suite, model_id:'classifier',
      source:draftSource, source_digest:'saved', upload})
    if (path === '/model/runs') return Response.json(data)
    if (path === '/model/runs/regressor') return Response.json({...data[1], script_source:null,
      test_metrics:{mean_absolute_error:.35},hyperparameters:{alpha:.01},benchmarks:{},benchmark:outdated})
    if (path === '/model/runs/regressor/compare') return Response.json({run_id:'regressor',baseline_run_id:'regression-parent',
      parent_run_id:'regression-parent',previous_best_run_id:'regression-parent',best_run_id:'regressor',
      comparison_metric:'mean_absolute_error',lineage_scores:{'regression-parent':.4,regressor:.3},
      comparison:{validation_metrics:compared,test_metrics:compared}})
    if (path === '/testing/runs/regressor/retest') return Response.json({...outdated,status:'Pass',passed:1,
      evaluated_suite:currentSuite,cases:[{...benchmarkCase,target:.31,status:'passed',failure:null}]})
    if (path === '/model/runs/classifier') return Response.json({
      ...data[0], script_source:savedScript, source_digest:'saved', duration_seconds:1,
      test_metrics:{accuracy_score:.9}, benchmarks:{}, hyperparameters:{max_depth:7},
    })
    if (path === '/model/analyze') return Response.json({
      source_digest:'saved', frameworks:['scikit-learn'], unresolved:[],
      models:[{id:'classifier',label:'Classifier',mode:'automatic',metrics:{accuracy_score:'max'},params:{max_depth:2}}],
    })
    if (path === '/model/runs/classifier/compare') return Response.json({
      run_id:'classifier',baseline_run_id:'classifier',parent_run_id:null,best_run_id:'classifier',comparison_metric:'accuracy_score',
    })
    throw new Error('Unexpected request: ' + path)
  }
  for (const [key, item] of Object.entries({window,document:doc,navigator:window.navigator,
    localStorage:window.localStorage,MutationObserver:window.MutationObserver,HTMLElement:window.HTMLElement,
    fetch:http})) {
    const previous = Object.getOwnPropertyDescriptor(globalThis,key)
    Object.defineProperty(globalThis,key,{configurable:true,value:item})
    t.after(() => previous ? Object.defineProperty(globalThis,key,previous) : delete globalThis[key])
  }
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
  const entry = (await readdir(assets)).find(name => /^index-.*\.js$/.test(name))
  await import(new URL(entry,assets).href)
  async function find(selector,text='') {
    for (let attempt=0; attempt<250; attempt++) {
      const el = [...doc.querySelectorAll(selector)].find(el => el.textContent.includes(text) && !el.matches(':disabled') && !el.closest('[hidden]'))
      if (el) return el
      await new Promise(r=>setTimeout(r,20))
    }
    assert.fail('Missing '+selector+' '+text)
  }
  async function enter(number) {
    const input = await find('input[type="number"]')
    Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set.call(input,String(number))
    input.dispatchEvent(new window.Event('input',{bubbles:true}))
  }
  ;(await find('nav button','Model Testing')).click()
  await find('h1','Model Testing')
  assert.equal(doc.querySelector('[aria-label="Testing view"]'), null)
  const editor = await find('#benchmark-code')
  Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set.call(editor,draftSource)
  editor.dispatchEvent(new window.Event('input',{bubbles:true}))
  const csv = await find('input[accept=".csv"]')
  Object.defineProperty(csv,'files',{value:[{name:'training.csv',size:4,arrayBuffer:async () => new Uint8Array([120,44,121,10]).buffer}]})
  csv.dispatchEvent(new window.Event('change',{bubbles:true}))
  ;(await find('button','Analyze Script')).click()
  await enter(.9)
  ;(await find('button','Generate Test Suite')).click()
  const generated = await find('li','Accuracy')
  assert.ok(generated.closest('.testing-preview').querySelector('#benchmark-name'))
  await find('.model-chip','Ready to run')
  const name = await find('input[maxlength="100"]')
  Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set.call(name,'Project targets')
  name.dispatchEvent(new window.Event('input',{bubbles:true}))
  ;(await find('button','Save Suite')).click()
  ;(await find('button','Continue to Hyperparameter Tuning')).click()
  await find('p','Benchmark suite: Project targets')
  await find('p','Using CSV: training.csv')
  assert.equal(doc.querySelector('textarea').value,draftSource)
  assert.equal(doc.querySelector('input[type="checkbox"]').checked,false)
  assert.ok(!calls.some(c=>c.path.endsWith('/recommend') || c.path.endsWith('/rerun') || c.path==='/model/runs' && c.body))
  ;(await find('button','Experiment History')).click()
  assert.equal((await find('.history-table th','Benchmark')).textContent,'Benchmark')
  ;(await find('button','regresso')).click()
  const resultsTable = await find('.run-score-table')
  assert.equal(doc.querySelectorAll('.run-score-table').length,1)
  assert.deepEqual([...resultsTable.querySelectorAll('thead th')].map(el => el.textContent),
    ['Metric','Current Test Score','Current Validation Score','Parent Validation Score','Difference','Outcome','Benchmark Target','Benchmark Status'])
  const cells = [...resultsTable.querySelectorAll('tbody td')]
  assert.deepEqual(cells.slice(0,3).map(el => el.textContent),['0.3500','0.3000','0.4000'])
  assert.match(cells[3].textContent,/-0.1000/)
  assert.equal(cells[4].textContent,'Improved')
  assert.equal(cells[4].querySelector('[data-tone]').dataset.tone,'positive')
  assert.equal(cells[6].textContent,'Prior Fail')
  await find('.run-note-warning','revision 1')
  const lineage = await find('details','Experiment lineage')
  assert.equal(lineage.open,false)
  assert.equal(lineage.querySelectorAll('li').length,2)
  ;(await find('button','Retest saved validation scores')).click()
  await find('.run-score-table td','Pass')
  assert.equal(doc.querySelector('.run-note-warning'),null)
  assert.ok(calls.some(call => call.path === '/testing/runs/regressor/retest'))

})
