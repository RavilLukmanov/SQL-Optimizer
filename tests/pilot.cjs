// Minimal event-driven DOM for the actual web entry point. No user clipboard.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Node {
  children=[];value='';dataset={};textContent='';classList={toggle(){}};
  setAttribute(){} scrollIntoView(){} focus(){focus=this}
  get firstElementChild(){return this.children[0]}
  prepend(...items){this.children.unshift(...items)}
  append(...items){this.children.push(...items)}
  replaceChildren(...items){this.children=items}
  get all(){return this.textContent+this.children.map(c=>c.all).join(' ')}
}
let focus,requests=0,answer=false;
const nodes={},get=id=>nodes[id]??=new Node(),timers=[],writes=[];
const scope={TextEncoder,
 document:{getElementById:get,createElement:()=>new Node()},
 confirm:()=>answer, setTimeout:f=>timers.push(f),
 navigator:{clipboard:{writeText:async text=>writes.push(text)}},
 fetch:async path=>{
   requests++;
   const value=path==='/examples'?{schema:{},sql:'SELECT 1 FROM dual',cases:{}}:
     {parsed:false,warning:'Ошибка разбора',alternatives:[],findings:[]};
   return {ok:true,json:async()=>value};
 }
};
vm.createContext(scope);
vm.runInContext(fs.readFileSync('web/ui.js','utf8'),scope);
setImmediate(async()=>{
 try{
  const run=s=>vm.runInContext(s,scope);
  assert.match(get('results').all,/Запрос не разобран/);
  assert.doesNotMatch(get('results').all,/не выявили/);
  get('clear').onclick();
  assert.ok(get('copy').disabled&&get('exportReport').disabled&&get('previewReport').disabled);
  const count=requests;
  await get('analyze').onclick();
  assert.equal(requests,count);assert.equal(focus,get('editor'));
  get('editor').value='SELECT 2 FROM dual';get('editor').oninput();
  get('sample').onclick();assert.equal(get('editor').value,'SELECT 2 FROM dual');
  get('copy').textContent='Скопировать';
  await get('copy').onclick();await get('copy').onclick();
  timers.forEach(f=>f());assert.equal(get('copy').textContent,'Скопировать');
  assert.deepEqual(writes,['SELECT 2 FROM dual','SELECT 2 FROM dual']);
  get('planA').value='old';get('planB').value='keep';
  let prevented=false;
  get('before').onbeforeinput({cancelable:true,preventDefault(){prevented=true}});
  assert.ok(prevented);assert.equal(get('planA').value,'old');
  get('confirmed').value='T';get('before').oninput();
  assert.deepEqual(['planA','planB','confirmed'].map(id=>get(id).value),['','keep','']);
  run("switchMode('plan')");assert.match(get('results').all,/Учебный TXT/);
  run(`drafts.plan.result={observed:true,orphan_ids:[],nodes:['0','1'].map((id,i)=>({
    id,operation:'SCAN',line:i+1,per_start:null,missing:[],access:[],filter:[],notes:[],
    schema_ref:i?'0':undefined
  }))};showPlan()`);
  const cards=get('results').children.slice(-2);
  const jump=cards[1].children.find(n=>n.textContent.includes('к узлу #0'));
  assert.ok(jump);jump.onclick();assert.equal(focus,cards[0].firstElementChild);
  const calls=requests;
  for (const value of ['x'.repeat(98304),'я'.repeat(50000)]) {
    await assert.rejects(run("request('/sql', {sql:"+JSON.stringify(value)+"})"),/96 КиБ/);
  }
  assert.equal(requests,calls);
  await run("request('/sql',{sql:'x'.repeat(98304-10)})");
  assert.equal(requests,calls+1);
  console.log('Pilot UI OK');
 }catch(e){console.error(e);process.exitCode=1}
});
