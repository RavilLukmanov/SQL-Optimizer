const fs=require('fs'),assert=require('assert'),nodes={};
global.document={getElementById:id=>nodes[id]??={children:[],setAttribute(){},dataset:{},replaceChildren(){},append(){},classList:{toggle(){}}}};
eval(fs.readFileSync('web/ui.js','utf8').split('\ninit().catch')[0]+`
showSQL=showPlan=()=>{};
examples={plan:'P',schema:{}};
analyze=()=>{};
switchMode('sql');
$('editor').value='select 1';$('schema').value='{}';$('dialect').value='postgres';refresh();
drafts.sql.result={ok:true};
switchMode('plan');loadSample();switchMode('sql');
assert.deepEqual([$('dialect').value,$('editor').value,$('schema').value,drafts.sql.result.ok],['postgres','select 1','{}',true]);
$('attached').value='P';$('loaded').textContent='1';
let confirm=()=>false;
$('editor').value='select 2';editText();
assert.deepEqual([$('editor').value,$('attached').value,$('schema').value],['select 1','P','{}']);
confirm=()=>true;$('editor').value='select 2';editText();
assert.deepEqual([drafts.sql.text,$('attached').value,drafts.sql.schema,$('loaded').textContent,drafts.sql.result],['select 2','','','',null]);

`);
const html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
for(const label of ['SQL до','SQL после','Сравнить планы','Скрипт проверки','Импорт схемы','Диагностика'])assert(html.includes(label));
assert(/@media\(max-width:640px\).*?#comparison .pair\{grid-template-columns:1fr/.test(css));
eval(fs.readFileSync('web/ui.js','utf8').split('function diffText')[1].split("$('file')")[0].replace(/^\(a,b\)/,'function diffText(a,b)')+
"\nassert.equal(diffText('',''),'Введите SQL');assert(diffText('a','b').includes('+ b'));");
for(const id of ['demoJoin','demoCte','demoBind','csvExample'])assert(html.includes('id="'+id+'"'));
assert(html.includes('план сверки'));
for(const id of ['attached','guided','trap'])assert(html.includes('id="'+id+'"'));
document.createElement=()=>({});
eval(fs.readFileSync('web/ui.js','utf8').split('\ninit().catch')[0]+ `
(async()=>{
  showSQL=()=>{};
  mode='sql';
  drafts.sql={schema:'{}',text:'select a from t'};
  $('attached').value='P';
  const routes=[];
  request=async(path,data)=>{routes.push([path,data.plan]);return {}};
  for(const dialect of ['oracle','postgres']){
    $('dialect').value=dialect;
    await analyze();
  }
  assert.deepStrictEqual(routes,[['/review','P'],['/sql',undefined]]);
})().catch(e=>{console.error(e);process.exitCode=1});
`);
assert(html.includes('id="previewReport"') && html.includes('id="sqlFile"'));
for(const id of ['confirmed','demoCount'])assert(html.includes('id="'+id+'"'));
const handlers=fs.readFileSync('web/ui.js','utf8').split('let generation=0;')[1].split("$('diff').onclick")[0];
eval("let generation=0,delta={replaceChildren(){}},$=document.getElementById;"+handlers+
  "for(const id of ['before','after']){$('confirmed').value='MVP_ORDERS';$(id).oninput();assert.equal($('confirmed').value,'');}");
