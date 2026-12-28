// Explicit promise gates, no sleeps or real HTTP. Execute the actual UI entry.
const fs=require('node:fs'),vm=require('node:vm');
const code=fs.readFileSync('web/ui.js','utf8');
const turn=()=>new Promise(resolve=>setImmediate(resolve));
function gate(){
 let resolve,reject;
 const promise=new Promise((a,b)=>{resolve=a;reject=b});
 return {resolve,reject,promise};
}
class Element {
 children=[];value='';textContent='';dataset={};classList={toggle(){}};
 setAttribute(k,v){this[k]=v} focus(){} scrollIntoView(){}
 append(...xs){this.children.push(...xs)}
 replaceChildren(...xs){this.children=xs}
 get all(){return this.textContent+this.children.map(c=>c.all).join(' ')}
}
const sql={parsed:true,source:'SELECT 1 FROM dual',alternatives:[],findings:[]};
const examples={sql:sql.source,schema:{},cases:{}};
const ok=x=>({ok:true,json:async()=>x});
const fail=()=>({ok:false,json:async()=>({error:'BUSY'})});
const enc=t=>new TextEncoder().encode(t);
function start(){
 const nodes={},get=k=>nodes[k]??=new Element(),queue=[];
 const scope=vm.createContext({TextEncoder,TextDecoder,confirm:()=>true,
  document:{getElementById:get,createElement:()=>new Element()},
  fetch:path=>{let g=gate();queue.push({...g,path});return g.promise}});
 const run=s=>vm.runInContext(s,scope);
 run(code);
 function file(id,promise){
  const target=get(id);
  target.files=[{name:'synthetic.csv',size:10,text:()=>promise,arrayBuffer:()=>promise}];
  return target.onchange({target});
 }
 return {get,run,queue,file};
}
let n=0,bad=0;
function check(label,value){
 console.log(value?'PASS':'FAIL',label);n++;if(!value)bad++;
}
async function boot(){
 const ui=start();
 ui.queue.shift().resolve(ok(examples));await turn();
 ui.queue.shift().resolve(ok(sql));await turn();
 return ui;
}
(async()=>{
 {
  const {get,queue}=start();
  get('editor').value='EARLY';get('editor').oninput?.();
  queue.shift().resolve(ok(examples));await turn();
  check('early draft survives slow examples',get('editor').value==='EARLY');
 }
 for(const id of ['sqlFile','planFile']){
  const {file,get,run}=await boot();
  if(id==='planFile')run("switchMode('plan')");
  const a=gate(),b=gate(),old=file(id,a.promise),latest=file(id,b.promise);
  a.resolve(enc('OLD'));await old;b.resolve(enc('NEW'));await latest;
  check(id+' latest selection wins',get('editor').value==='NEW');
 }
 {
  const {file,get,queue}=await boot();
  const a=file('file','csv1'),b=file('file','csv2');await turn();
  queue.shift().resolve(ok({schema:{A:{}}}));await a;
  queue.shift().resolve(ok({schema:{B:{}}}));await b;
  check('latest CSV wins',get('schema').value==='{"B":{}}');
 }
 {
  const {file,get,queue,run}=await boot();
  const a=file('file','csv');await turn();run("switchMode('plan')");
  queue.shift().resolve(fail());await a;
  check('late CSV failure silent',!get('error').textContent);
  const g=gate(),p=file('planFile',g.promise);run("switchMode('sql')");
  g.reject(Error('OLD'));await p;
  check('late file failure silent',!get('error').textContent);
 }
 {
  const {get,run,queue}=await boot();
  const a=run('analyze()');get('alternatives').onclick();
  check('pending cannot revive previous report',get('exportReport').disabled&& !run('drafts.sql.result'));
  queue.shift().resolve(fail());await a;
  check('server failure retains draft',get('results').all.includes('BUSY')&&get('editor').value===sql.source);
  const b=run('analyze()'),c=run('analyze()');
  queue.pop().resolve(ok({...sql,warning:'LATEST'}));await c;
  queue.shift().resolve(fail());await b;
  check('retry wins over late error',get('results').all.includes('LATEST')&&!get('exportReport').disabled);
  const d=run('analyze()');get('schema').value='{}';get('schema').oninput();
  queue.shift().resolve(ok(sql));await d;
  check('schema edit invalidates analysis',!run('drafts.sql.result')&&get('exportReport').disabled);
 }
 {
  const {get,run,queue}=await boot();
  const a=run('analyze()');run("switchMode('plan');switchMode('sql')");
  queue.shift().resolve(ok({...sql,warning:'OLD'}));await a;
  check('round trip does not restore outdated report',!run('drafts.sql.result'));
  run("switchMode('pair')");get('before').value='A';get('after').value='B';
  const p=get('verify').onclick();get('before').oninput();
  queue.shift().resolve(ok({manual:'OLD'}));await p;
  check('pair edit invalidates script',!get('delta').all.includes('OLD'));
 }
 {
  const {get,run,queue}=await boot();
  run("switchMode('pair')");get('planA').value='A';get('planB').value='B';
  const pending=get('plans').onclick();
  run("switchMode('sql');switchMode('pair')");
  queue.shift().resolve(fail());await pending;
  check('comparison abandoned on mode change',!get('delta').all && get('planB').value==='B');
 }
 {
  const {get,run,queue,file}=await boot();
  const initial=get('schema').value;
  const a=file('file','invalid');await turn();
  check('import announced and blocks old export',get('results')['aria-busy']==='true'&&get('activity').textContent&&get('exportReport').disabled);
  queue.shift().resolve(fail());await a;
  check('failed schema import preserves previous fields',get('schema').value===initial&&get('editor').value===sql.source&&get('results').all.includes('BUSY')&&!get('analyze').disabled);
  const b=file('file','valid');await turn();
  queue.shift().resolve(ok({schema:{NEW:{}}}));await b;
  check('schema retry clears error and busy state',get('schema').value.includes('NEW')&&!get('error').textContent&&get('results')['aria-busy']==='false');
  const c=run('analyze()');
  queue.shift().resolve({ok:false,json:async()=>{throw Error('BAD_RAW')}});
  await c;
  check('non JSON failure has safe Russian message',get('results').all.includes('JSON')&&!get('results').all.includes('BAD_RAW'));
 }
 {
  const {queue,get}=start();
  queue.shift().reject(Error('network'));await turn();
  get('editor').value='EARLY';
  get('error').children.at(-1).onclick();
  queue.shift().resolve(ok(examples));await turn();
  check('startup retry keeps draft',get('editor').value==='EARLY'&&queue.length===0);
 }
 console.log(n-bad+'/'+n);if(bad)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
