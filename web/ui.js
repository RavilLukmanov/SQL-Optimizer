'use strict';
const $ = id => document.getElementById(id);
const modes = {
  pair:['SQL до / SQL после','Вставьте две версии и соответствующие планы. Скрипт предназначен только для разрешённой тестовой Oracle.','Без исполнения'],
  sql:['Анализ SQL','Проверьте запрос и условия, при которых его можно переписать.','Только SQL · без новых индексов'],
  plan:['План Oracle','Вставьте один текстовый DBMS_XPLAN · DISPLAY или DISPLAY_CURSOR.','Только импорт · без подключения'],
  lab:['Демонстрации','Сравните две версии на одних данных в DuckDB. Выводы не переносятся на Oracle.','Синтетические данные']
};
const labels = {match:'Совпало на тесте', different:'Различие результатов', unchecked:'Не проверено'};
let labRevision=0;
let examples, mode, selected='day', measured=null, revision=0;
const drafts = {sql:{},plan:{}};
function el(tag, text, cls){
  const n=document.createElement(tag);
  if(text!==undefined)n.textContent=text;
  if(cls)n.className=cls;
  return n;
}
function btn(text,fn,cls='link'){
  const n=el('button',text,cls); n.onclick=fn; return n;
}
async function copy(n,text){
  if(!text.trim())return;
  const label=n.dataset.label ||= n.textContent;
  const sourceRevision=revision;
  const token=n.copyToken=(n.copyToken||0)+1;
  try{
    await navigator.clipboard.writeText(text);
    if(n.copyToken!==token)return;
    n.textContent='Скопировано';
    setTimeout(()=>{if(n.copyToken===token)n.textContent=label;},1300);
  }catch{
    if(n.copyToken!==token)return;
    n.textContent=label;
    if(revision!==sourceRevision)return;
    $('error').textContent='Буфер недоступен. Выделите текст и нажмите ⌘C.';
    $('error').scrollIntoView({block:'nearest'});
  }
}
function copyBtn(text,subject='SQL'){
  const b=btn('Скопировать '+subject,()=>copy(b,text));
  b.setAttribute('aria-live','polite');
  return b;
}
function reportReady(ok){
  $('exportReport').disabled=$('previewReport').disabled=!ok;
}
async function request(path,data){
  const body=data?JSON.stringify(data):null;
  if(body && (body.length>98304 || new TextEncoder().encode(body).length>98304))
    throw Error('Превышен лимит 96 КиБ для всего JSON в UTF-8. Уменьшите выгрузку или оставьте только нужные таблицы. Планы вставляйте целиком.');
  let response;
  try{response=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json','X-Workbench':'1'},body}:{});}
  catch{throw Error('Нет связи с локальным сервером. Проверьте окно SQL Optimizer.command и повторите действие.');}
  let result;
  try{result=await response.json();}
  catch{throw Error('Локальный сервер не вернул JSON. Повторите действие.');}
  if(!result || typeof result!=='object' || Array.isArray(result))
    throw Error('Неверный ответ локального сервера. Повторите действие.');
  if(!response.ok||result.error)throw Error(result.error||'Ошибка запроса');
  return result;
}
function selectTab(current,...ids){
  for(const id of ids){
    $(id).classList.toggle('active',id===current);
    $(id).setAttribute('aria-pressed',String(id===current));
  }
}
function fragment(item){
  if(!item.span)return el('pre',item.fragment);
  const arr=Array.from($('editor').value);
  const [a,b]=item.span;
  const n=btn(arr.slice(a,b).join('').slice(0,320),()=>{
    const field=$('editor'); field.focus();
    field.setSelectionRange(arr.slice(0,a).join('').length,arr.slice(0,b).join('').length);
  },'fragment');
  n.title='Выделить фрагмент в редакторе'; return n;
}
function showSQL(alt=false){
  const out=$('results'), r=drafts.sql.result;
  selectTab(alt?'alternatives':'diagnostics','diagnostics','alternatives');
  $('diagnostics').textContent='Диагностика'+(r?' · '+r.findings.length:'');
  $('alternatives').textContent='Альтернативы'+(r?' · '+r.alternatives.length:'');
  reportReady(!!r);
  out.replaceChildren();
  if(!r){
    const hasText=!!drafts.sql.text?.trim();
    out.append(el('h3',hasText?'Запрос изменён':'Начните с запроса'),
      el('p',hasText?'Проверьте диалект и схему, затем нажмите «Анализировать».':'Вставьте SELECT, загрузите файл SQL или нажмите «Пример SQL + план». Запрос не выполняется.'));
    return;
  }
  if(drafts.sql.synthetic)out.append(el('strong','Учебный пример','tag'));
  out.append(el('div',alt?'Каждая замена — отдельная гипотеза. Сравните результаты и время на разрешённой тестовой БД.':'Статический анализ без исполнения. Скорость и корректность запроса не проверены.','notice'));
  if(r.warning)out.append(el('div',r.warning,'warn'));
  if(!r.parsed){
    out.append(el('p','Запрос не разобран. Проверьте диалект и оставьте один SELECT. Исходный текст сохранён.'));
    return;
  }
  if(!alt && r.priority){
    out.append(el('article',r.priority),el('p','Связь узла с выражением SQL не установлена. Проверьте соответствие курсора и предикаты вручную.'));
  }
  const items=alt?r.alternatives:r.findings;
  if(!items.length)out.append(el('p',alt?'Автоматической замены нет. Проверьте условия в диагностике и типы колонок в схеме. Свой вариант можно вставить в «SQL до / SQL после».':'Правила не выявили признаков. Для проверки фактической работы добавьте план DBMS_XPLAN.'));
  if(!alt && r.alternatives.length)out.append(btn('Посмотреть варианты · '+r.alternatives.length,()=>{
    showSQL(true);$('alternatives').focus();
  }));
  for(const item of items){
    const c=el('article');
    c.append(el('h3',item.title),fragment(item),el('p',item.detail));
    if(!alt && item.confidence)c.append(el('small','Уверенность в признаке · '+item.confidence+' · требуется проверка'));
    if(alt)c.append(el('strong','Изменение · гипотеза'),el('pre',diffText(r.source,item.sql)),el('strong','Полный SQL после замены'),el('pre',item.sql),copyBtn(item.sql),
      el('p','До замера сверьте типы, NULL, дубли и порядок строк. Для измерений используйте одинаковые данные и параметры.'),
      btn('Открыть сравнение',()=>{
        if(['before','after','planA','planB','confirmed'].some(k=>$(k).value) &&
           !confirm('Заменить черновик сравнения и убрать старые планы и подтверждение?'))return;
        $('confirmed').value='';$('before').value=r.source;$('after').value=item.sql;
        $('planA').value=$('planB').value='';switchMode('pair');$('diff').click();$('before').focus();
      }));
    out.append(c);
  }
  if(items.length)out.append(el('p','Нажмите на фрагмент, чтобы выделить его в исходном тексте.'));
}
function showPlan(){
  const out=$('results'), r=drafts.plan.result;
  reportReady(!!r);
  out.replaceChildren(el('h2',r?'Узлы плана · '+r.nodes.length:'Добавьте план Oracle'));
  if(!r){
    out.append(el('p','Вставьте таблицу с заголовками Id и Operation или откройте «Учебный TXT». Сохраните отступы и секцию предикатов.'));
    return;
  }
  if(drafts.plan.synthetic)out.append(el('strong','Учебный пример','tag'));
  out.append(el('p','Cost — оценка оптимизатора, Time — оценка длительности. A-Time узлов может включать дочерние операции. Не складывайте времена. Прочерк означает отсутствие данных.'));

  out.prepend(el('div',r.observed?'В тексте есть счётчики. Проверьте, что курсор полностью вычитан и указан ALLSTATS LAST.':'Фактические метрики отсутствуют. Скорость не проверена.','notice'));
  if(r.orphan_ids.length)out.append(el('div','Нет операции для предикатов с Id '+r.orphan_ids.join(', ')+'. Проверьте полноту плана.','warn'));
  out.append(el('p','Выберите узел, чтобы найти строку плана. Сверяйте E-Rows со строками за запуск только при известных положительных Starts.'));
  const lines=$('editor').value.split('\n'), offsets=[0];
  for(const line of lines)offsets.push(offsets.at(-1)+line.length+1);
  const headings=new Map();
  for(const n of r.nodes){
    const c=el('article'), v=x=>x??'—', pos=offsets[n.line-1];
    c.append(btn('#'+n.id+'  '+n.operation+' '+(n.name||'')+(n.inactive?' · неактивен':''),()=>{
      $('editor').focus();$('editor').setSelectionRange(pos,pos+lines[n.line-1].length);
    },'fragment'));
    headings.set(n.id,c.firstElementChild);
    if(n.schema_ref!==undefined){
      const ref=headings.get(n.schema_ref);
      if(ref)c.append(btn('Схема объекта · к узлу #'+n.schema_ref,()=>{
        ref.focus();ref.scrollIntoView({block:'center'});
      }));
    }
    c.append(el('p','Оценка · E-Rows '+v(n.estimate)+' · Cost '+v(n.cost)+' · Time '+v(n.time_est)),
      el('p','Факт · Starts '+v(n.starts)+' · A-Rows '+v(n.actual)+' · A-Time '+v(n.elapsed)+' · Buffers '+v(n.buffers)));
    c.append(el('small','Уровень '+n.depth+' · родитель '+(n.parent??'корень')));
    if(n.alias||n.block)c.append(el('p','Блок '+v(n.block)+' · Alias '+v(n.alias)));
    if(n.memory||n.temp||n.temp_est)c.append(el('p','Used-Mem '+v(n.memory)+' · Used-Tmp '+v(n.temp)+' · TempSpc (оценка) '+v(n.temp_est)));
    if(n.pstart||n.pstop||n.queue)c.append(el('p','Pstart '+v(n.pstart)+' · Pstop '+v(n.pstop)+' · TQ '+v(n.queue)));
    if(n.per_start!==null)c.append(el('p','Строк за запуск ≈ '+Number(n.per_start.toPrecision(5))+' · A-Rows / Starts'));
    if(n.missing.length)c.append(el('p','Нет данных · '+n.missing.join(', ')));
    for(const [label,terms] of [['Доступ',n.access],['Фильтр',n.filter]]){
      if(terms.length)c.append(el('p',label),el('pre',terms.join('\n')));
    }
    if(n.predicate&&!n.access.length&&!n.filter.length)c.append(el('pre',n.predicate));
    n.notes.forEach(s=>c.append(el('p',s)));out.append(c);
  }
}
// One owner for the shared editor. A second selection supersedes the first
// before either File.text() or a server response can settle.
let pending='';
function setActivity(message=''){
  pending=message;
  $('activity').textContent=message;
  $('analyze').disabled=!!message && message.startsWith('Загружаем');
  $('results').setAttribute('aria-busy',String(!!message));
  for(const id of ['diagnostics','alternatives'])$(id).disabled=!!message;
}
function begin(message){
  const ticket=++revision;
  drafts[mode].result=null;
  $('error').textContent=$('loaded').textContent='';
  reportReady(false);
  setActivity(message);
  $('results').replaceChildren();
  $('diagnostics').textContent='Диагностика';
  $('alternatives').textContent='Альтернативы';
  return ticket;
}
function finishImport(ticket,error){
  if(ticket!==revision)return;
  setActivity();
  if(mode==='sql')showSQL();else showPlan();
  if(error){
    $('error').textContent='Импорт не выполнен. Прежние поля сохранены. '+error;
    $('results').replaceChildren(el('div',$('error').textContent,'warn'));
  }
}
function refresh(){
  setActivity();
  revision++;$('error').textContent='';
  $('loaded').textContent='';
  const d=drafts[mode];
  Object.assign(d,{dialect:$('dialect').value,text:$('editor').value,schema:$('schema').value,result:null});
  $('meta').textContent=d.synthetic?'Пример · JSON':d.schema?'Введена · JSON':'Необязательно · JSON';
  $('copy').disabled=!d.text.trim();
  $('stats').textContent=d.text.split('\n').length+' стр. · '+d.text.length+' симв.';
  if(mode==='sql')showSQL();else showPlan();
}
function editText(){
  const d=drafts[mode], sql=mode==='sql';
  if(d.synthetic || (sql && d.text && d.text!==$('editor').value && ($('attached').value || $('schema').value))){
    if(!d.synthetic && !confirm('Изменить SQL и убрать прежнюю схему и план? Отмена сохранит исходный запрос.')){
      $('editor').value=d.text;
      return;
    }
    if(sql)$('attached').value='';
    $('schema').value='';
    d.synthetic=false;
  }
  refresh();
}
function loadSample(){
  if(mode==='sql'){$('attached').value='';$('joint').hidden=false;}
  $('editor').value=examples[mode];$('schema').value=JSON.stringify(examples.schema,null,2);
  $('dialect').value='oracle';drafts[mode].synthetic=true; refresh();analyze();
}
async function analyze(){
  const m=mode, d=drafts[m], id=begin('Разбираем текст…');
  if(!d.text.trim()){
    setActivity();
    $('results').replaceChildren(el('div',m==='sql'?'Вставьте запрос SELECT или выберите «Пример».':'Вставьте DBMS_XPLAN или выберите «Учебный TXT».','warn'));
    $('editor').focus();
    return;
  }

  const data={schema:d.schema,[m]:d.text};if(m==='sql')data.dialect=$('dialect').value;
  try{
    if(m==='sql' && data.dialect==='oracle' && $('attached').value.trim())data.plan=$('attached').value;
    const r=await request(data.plan && m==='sql'?'/review':'/'+m,data);
    if(id!==revision)return;
    setActivity();d.result=r;if(m==='sql')showSQL();else showPlan();
  }catch(e){if(id===revision){setActivity();reportReady(false);d.result=null;$('results').replaceChildren(el('div',e.message,'warn'));}}
}
function switchMode(m){
  setActivity();
  labRevision++;
  if(mode==='pair' && m!=='pair')cancelComparison();
  $('loaded').textContent='';revision++;mode=m;$('error').textContent='';
  for(const n of $('modes').children){n.classList.toggle('active',n.dataset.mode===m);n.setAttribute('aria-pressed',String(n.dataset.mode===m));}
  ['heading','lead','scope'].forEach((id,i)=>$(id).textContent=modes[m][i]);
  $('comparison').hidden=m!=='pair';$('workspace').hidden=['lab','pair'].includes(m);$('lab').hidden=m!=='lab';
  $('sqlLoad').hidden=m!=='sql';
  $('joint').hidden=m!=='sql'||drafts.sql.dialect && drafts.sql.dialect!=='oracle';
  $('steps').hidden=m==='lab';$('planImport').hidden=m!=='plan';
  if(m==='pair')return;
  if(m==='lab'){renderCase();return;}
  $('tabs').hidden=$('dialect').hidden=m==='plan';
  $('editor').placeholder=m==='sql'?'Вставьте SELECT или выберите пример':'Вставьте таблицу DBMS_XPLAN с заголовками Id и Operation';
  $('editorName').textContent=m==='sql'?'Запрос':'Текст DBMS_XPLAN';
  $('analyze').textContent=m==='sql'?'Анализировать':'Разобрать план';
  const d=drafts[m];
  $('dialect').value=d.dialect||'oracle';
  $('editor').value=d.text||'';$('schema').value=d.schema||'';
  const cached=d.result;refresh();d.result=cached;
  if(m==='sql')showSQL();else showPlan();
}
function renderCase(compare=false){
  const c=examples.cases[selected], out=$('report');
  for(const n of $('scenarios').children)n.classList.toggle('active',n.dataset.key===selected);
  $('caseName').textContent=c.title;$('why').textContent=c.why;
  selectTab(compare?'compare':'queries','queries','compare');
  out.replaceChildren();
  if(compare&&!measured){out.append(el('div','Нажмите «Запустить демо» для получения измерений и планов.','notice'));return;}
  if(compare){
    out.append(el('div',labels[measured.status]+' · '+measured.detail,measured.status==='match'?'good':'warn'),
    el('h3',measured.verdict),el('p',measured.engine+' · '+(measured.identical?'Тексты планов совпали.':'Тексты планов различаются.')));
  }
  const pair=el('div',undefined,'pair');
  for(const [i,sql] of [c.before,c.after].entries()){
    const card=el('article'), head=el('div',undefined,'row');
    head.append(el('h3',i?'Вариант':'Исходный'),copyBtn(sql));card.append(head);
    if(compare){
      const v=measured.versions[i];
      card.append(el('strong',v.median.toFixed(3)+' мс','metric'),el('small','Медиана · строк '+v.count),
        el('p',v.times.map(x=>x.toFixed(3)).join(' · ')+' мс'),el('pre',v.schema.map(x=>x.join(' ')).join(', ')+'\n'+(v.sample.join('\n')||'Нет строк')));
      const det=el('details');det.append(el('summary','SQL'),el('pre',sql));card.append(det,el('h3','План DuckDB · EXPLAIN'),el('pre',v.plan,'plan'));
    }else card.append(el('pre',sql));
    pair.append(card);
  }
  out.append(pair,el('p','DuckDB в памяти · 300 000 продаж, 3 клиента, 4 метки · 1 поток · 1 прогрев и 8 замеров на вариант, порядок чередуется. Время включает получение строк. Сравниваются все строки, показаны первые четыре. Совпадение на выборке не доказывает эквивалентность.'));
}
async function init(){
  examples=await request('/examples');
  for(const step of $('steps').children)step.onclick=()=>{
    const key=step.dataset.step;
    const dest=['editor','schema','alternatives'].includes(key)?'sql':'pair';
    if(mode!==dest)switchMode(dest);
    if(key==='schema')$('context').open=true;
    if(key==='alternatives' && !pending)showSQL(true);
    if(key==='before'&&!['before','after','planA','planB','confirmed'].some(k=>$(k).value)){
      $('before').value=drafts.sql.text||'';$('diff').click();
    }
    $(key).focus();
    $(key).scrollIntoView({block:'center'});
  };
  for(const n of $('modes').children)n.onclick=()=>switchMode(n.dataset.mode);
  for(const [i,[key,c]] of Object.entries(examples.cases).entries()){
    const n=btn('0'+(i+1)+'   '+c.title,()=>{labRevision++;selected=key;measured=null;$('error').textContent='';renderCase();},'scenario');
    n.dataset.key=key;$('scenarios').append(n);
  }
  $('run').onclick=async()=>{
    const key=selected, ticket=++labRevision, b=$('run');b.disabled=true;b.textContent='Измеряем…';$('error').textContent='';
    measured=null;$('report').replaceChildren(el('p','Прогрев и 8 пар запусков…'));
    try{const r=await request('/run',{id:key});if(ticket===labRevision && mode==='lab'){measured=r;renderCase(true);}}
    catch(e){if(ticket===labRevision && mode==='lab')$('report').replaceChildren(el('div',e.message,'warn'));}
    finally{b.disabled=false;b.textContent='Запустить демо';}
  };
  $('diagnostics').onclick=()=>{if(!pending)showSQL();};$('alternatives').onclick=()=>{if(!pending)showSQL(true);};
  $('queries').onclick=()=>renderCase();$('compare').onclick=()=>renderCase(true);
  $('copy').onclick=()=>copy($('copy'),$('editor').value);
  $('editor').oninput=editText;
  $('schema').oninput=()=>{drafts[mode].synthetic=false;refresh();};
  $('attached').oninput=()=>{drafts.sql.synthetic=false;refresh();};
  $('dialect').onchange=()=>{$('joint').hidden=$('dialect').value!=='oracle';refresh();};
  for(const id of ['guided','trap','month','year'])$(id).onclick=()=>{
    if(!drafts.sql.synthetic && ($('editor').value || $('schema').value || $('attached').value) && !confirm('Заменить SQL, схему и план примером?'))return;
    const guided=id==='guided';
    $('editor').value=guided?examples.sql:'SELECT o.customer_id FROM orders o\nWHERE NOT EXISTS (SELECT COUNT(*) FROM orders x WHERE x.customer_id=o.customer_id)';
    if(id==='month'||id==='year'){
      const month=id==='month';
      $('editor').value="SELECT o.customer_id, COUNT(*) AS orders_count\nFROM orders o\nWHERE TRUNC(o.placed_at,'"+(month?'MM':'YYYY')+"') = DATE '2024-"+(month?'02':'01')+"-01'\nGROUP BY o.customer_id";
    }
    $('schema').value=JSON.stringify(examples.schema,null,2);
    $('dialect').value='oracle';$('attached').value=guided?examples.plan:'';
    $('planBox').open=guided;drafts.sql.synthetic=true;refresh();analyze();
  };
  $('sample').onclick=()=>{
    const d=drafts[mode];
    if(!d.synthetic && (d.text || d.schema || (mode==='sql' && $('attached').value)) &&
       !confirm('Заменить текст и связанные данные учебным примером?'))return;
    loadSample();
  };
  $('clear').onclick=()=>{if(mode==='sql')$('attached').value='';$('editor').value=$('schema').value='';drafts[mode].synthetic=false;refresh();$('editor').focus();};
  $('analyze').onclick=async()=>{
    const current=mode, expected=revision+1;
    await analyze();
    if(revision===expected && mode===current && $('editor').value.trim() && $('results').getBoundingClientRect().top>=innerHeight)
      $('results').scrollIntoView({block:'start'});
  };
  const early=$('editor').value || $('attached').value || $('schema').value || $('dialect').value && $('dialect').value!=='oracle';
  if(early)Object.assign(drafts.sql,{text:$('editor').value,schema:$('schema').value,dialect:$('dialect').value});
  switchMode('sql');
  if(!early)loadSample();
}
function startupError(e){
  $('error').replaceChildren(el('p',e.message),btn('Повторить загрузку',()=>{
    $('error').replaceChildren();
    init().catch(startupError);
  }));
}
init().catch(startupError);

function diffText(a,b){
  if(a===b)return a?'Текст совпадает':'Введите SQL';
  const x=a.split('\n'),y=b.split('\n');
  let i=0,j=0;
  while(i<x.length && x[i]===y[i])i++;
  while(j<Math.min(x.length,y.length)-i && x.at(-1-j)===y.at(-1-j))j++;
  return ['Строка '+(i+1),...x.slice(i,x.length-j).map(v=>'− '+v),...y.slice(i,y.length-j).map(v=>'+ '+v)].join('\n');
}
$('file').onchange=async e=>{
  const f=e.target.files[0];
  if(!f||!drafts[mode])return;
  e.target.value='';
  const id=begin('Загружаем схему…');
  try{
    if(f.size>96000)throw Error('Сократите выгрузку до 70 КБ.');
    const fmt=f.name.split('.').pop().toLowerCase();
    const raw=fmt==='xlsx'?btoa(Array.from(new Uint8Array(await f.arrayBuffer()),v=>String.fromCharCode(v)).join('')):await f.text();
    const data=await request('/import',{fmt,raw});
    if(id===revision){
      $('schema').value=JSON.stringify(data.schema);
      $('schema').oninput();
      const tables=Object.values(data.schema);
      const unverified=tables.some(t=>(t.keys||[]).some(k=>['P','U'].includes(k.kind) &&
        !(t.unique||[]).some(u=>u.length===k.parts?.length && u.every((c,i)=>c===k.parts[i].column))));
      $('loaded').textContent='Таблиц загружено · '+tables.length+
        (unverified?' · Неполные PK/UK без KEY_SIZE не подтверждают уникальность.':'');
    }
  }catch(err){finishImport(id,err.message);}
};
let dictionaryRequest=0;
$('dictionary').onclick=async()=>{
  const ticket=revision,seq=++dictionaryRequest;
  const current=()=>seq===dictionaryRequest && ticket===revision;
  try{
    const data=await request('/dictionary');
    if(current())$('extract').textContent=data.sql;
  }catch(e){if(current())$('extract').textContent=e.message;}
};
const delta=$('delta');
let comparing=false;
function cancelComparison(){
  if(comparing){generation++;comparing=false;delta.replaceChildren();}
}
let generation=0;
for(const key of ['before','after','planA','planB','confirmed']){
  const sql=key==='before'||key==='after';
  const plan=key==='before'?'planA':'planB';
  if(sql)$(key).onbeforeinput=e=>{
    if($(plan).value && e.cancelable && !confirm('Изменить SQL и убрать план этой версии?'))e.preventDefault();
  };
  $(key).oninput=()=>{
    const removed=sql && $(plan).value;
    if(sql){$('confirmed').value='';$(plan).value='';}
    generation++;delta.replaceChildren();
    if(removed)delta.append(el('p','SQL изменён. Добавьте актуальный план этой версии для сравнения.'));
  };
}
$('diff').onclick=()=>{
  comparing=false;generation++;delta.replaceChildren(el('pre',diffText($('before').value,$('after').value)));
};
function line(n){
  if(!n)return 'Нет узла';
  return '  '.repeat(n.depth)+n.operation+' '+(n.name||'')+(n.inactive?' · неактивен':'')+
    ' · родитель '+(n.parent??'—')+'\nОценка E-Rows '+(n.estimate??'—')+' · Cost '+(n.cost??'—')+' · Time '+(n.time_est??'—')+
    '\nФакт Starts '+(n.starts??'—')+' · A-Rows '+(n.actual??'—')+' · Buffers '+(n.buffers??'—')+
    ' · A-Time '+(n.elapsed??'—')+
    '\nUsed-Mem '+(n.memory??'—')+' · Used-Tmp '+(n.temp??'—')+' · TempSpc (оценка) '+(n.temp_est??'—')+
    '\nPstart / Pstop '+(n.pstart??'—')+' / '+(n.pstop??'—')+' · TQ '+(n.queue??'—')+' · Блок '+(n.block??'—')+' · Alias '+(n.alias??'—')+'\n'+n.predicate+'\n'+n.notes.join('\n');
}
for(const action of ['plans','verify']){
  $(action).onclick=async()=>{
    const id=++generation,p=action==='plans';
    comparing=false;
    delta.replaceChildren();
    if(!$(p?'planA':'before').value.trim()||!$(p?'planB':'after').value.trim()){
      delta.append(el('div',p?'Вставьте оба плана.':'Введите обе версии SQL.','warn'));return;
    }
    try{
      const body={before:$(p?'planA':'before').value,after:$(p?'planB':'after').value};
      if(!p && $('confirmed').value.trim())body.confirmed=$('confirmed').value.trim();
      comparing=true;
      delta.append(el('p',p?'Сравниваем планы…':'Готовим протокол…'));
      const data=await request('/'+action,body);
      if(id!==generation)return;
      comparing=false;delta.replaceChildren();
      if(data.manual){
        delta.append(el('div',data.reason,'warn'),el('pre',data.manual),copyBtn(data.manual,'протокол'));return;
      }
      if(!p){
        delta.append(el('p','Не проверено. Только для тестовой Oracle. Подтвердите физические таблицы, имена и типы колонок, отсутствие функций и VPD. Проверьте NULL, дубли и кратность ключей. Сравнение ограничено выборкой.'),copyBtn(data.sql,'скрипт'),el('pre',data.sql));return;
      }
      if(pairState()===lastExample||pairState()===lastPX)delta.append(el('div','Синтетические планы, без исполнения SQL.','notice'));
      delta.append(el('p','Сравниваем операции и объекты под общим родителем. Учитываем Alias и структуру дочерних операций. Номера очередей PX SEND могут меняться. При смене родителя возможная связь по уникальному Alias@блок отмечена как гипотеза. Для уточнения добавьте +ALIAS в оба плана. Не складывайте вложенные A-Time. Прочерк означает отсутствие данных.'));
      const paired=data.nodes.filter(r=>r.match==='paired');
      const moved=paired.filter(r=>r.reason==='relocated').length;
      const uncertain=data.nodes.filter(r=>r.match==='ambiguous').length;
      const growth=paired.filter(r=>r.buffer_delta>0).sort((a,b)=>b.buffer_delta-a.buffer_delta);
      delta.append(el('div','Пар · '+(paired.length-moved)+'   |   Возможных переносов · '+moved+'   |   Неоднозначных узлов · '+uncertain+
        '   |   Без пары · '+(data.nodes.length-paired.length-uncertain)+'   |   Рост Buffers · '+growth.length,'notice'));
      if(growth.length)delta.append(el('div','Максимальный рост Buffers у #'+growth[0].before.id+' → #'+growth[0].after.id+
        '. Сверьте Starts, число строк, одинаковые значения параметров и полноту выборки. Вложенные счётчики не суммируйте. Рост не доказывает замедление.','warn'));
      delta.append(btn('Отчёт сравнения JSON',()=>saveReport('pair',{result:data})));
      for(const row of data.nodes){
        const box=el('div',undefined,'pair');
        box.append(el('pre','До\n'+line(row.before)),el('pre','После\n'+line(row.after)));
        const status={paired:row.changes.length?'различия':'без изменений',ambiguous:'неоднозначно',added:'без пары · после',removed:'без пары · до'};
        const title=(row.reason==='relocated'?'Возможный перенос · ':'')+(row.before?'#'+row.before.id:'—')+' → '+(row.after?'#'+row.after.id:'—')+(row.reason==='relocated'?'':' · '+status[row.match]);
        const fields={inactive:'активность',starts:'Starts',estimate:'E-Rows',actual:'A-Rows',cost:'Cost',time_est:'Time',elapsed:'A-Time',buffers:'Buffers',predicate:'предикат',memory:'Used-Mem',temp:'Used-Tmp',optimal:'OMem',onepass:'1Mem',temp_est:'TempSpc',pstart:'Pstart',pstop:'Pstop',queue:'TQ'};
        const reason={relocated:'Гипотеза переноса. Совпали уникальный Alias@блок, объект, операция и текст предиката. Родители различаются, счётчики не сравниваются.',parent:'Единственная пара под сопоставленными родителями',branch:'Уникальная структура дочерних операций и совпадение предиката',predicate:'Уникальный предикат среди повторов'};
        const why=reason[row.reason]||(row.match==='ambiguous'?'Нельзя различить повторяющиеся ветви по дереву, Alias и предикатам. Метрики не сопоставлены.':'Нет надёжной пары в этой ветви. Проверьте родителя, операцию, объект и Alias.');
        delta.append(el('h3',title),el('p',why));
        if(row.match==='paired')delta.append(el('p',row.buffer_delta===null?'Δ Buffers недоступна. Нужны активные узлы, Buffers, положительные Starts и сопоставимые родители.':'Δ Buffers ≈ '+(row.buffer_delta>0?'+':'')+Number(row.buffer_delta.toPrecision(5))));
        delta.append(el('p',(row.reason==='relocated'?[]:row.changes).map(k=>fields[k]).join(' · ')),box);
      }
    }catch(err){if(id===generation){comparing=false;delta.replaceChildren(el('p',err.message,'warn'));}}
  };
}

$('csvExample').onclick=()=>{
  if($('schema').value&&!drafts[mode].synthetic&&!confirm('Заменить текущую схему учебной?'))return;
  const csv='TABLE_NAME,COLUMN_NAME,DATA_TYPE\nORDERS,PLACED_AT,DATE\nORDERS,CUSTOMER_ID,NUMBER';
  $('file').onchange({target:{files:[new File([csv],'example.csv')]}});
};
const examplePairs={
  demoCount:["SELECT o.cid AS client_key, COUNT(*) AS n FROM mvp_orders o WHERE TRUNC(o.d) = DATE '2024-02-29' GROUP BY o.cid",
             "SELECT o.cid AS client_key, COUNT(*) AS n FROM mvp_orders o WHERE (o.d >= DATE '2024-02-29' AND o.d < DATE '2024-03-01') GROUP BY o.cid"],
  demoJoin:['SELECT o.id, c.city FROM orders o INNER JOIN customers c ON o.cid=c.id',
            'SELECT o.id, c.city FROM orders o INNER JOIN customers c ON o.cid=c.id AND o.region=c.region'],
  demoCte:['WITH q AS (SELECT id FROM orders WHERE id>0) SELECT q.id FROM q',
           'WITH q AS (SELECT id FROM orders WHERE id>=1) SELECT q.id FROM q'],
  demoBind:['SELECT COUNT(*) FROM orders WHERE placed_at>=:p7 AND customer_id=&p8',
            'SELECT COUNT(customer_id) FROM orders WHERE placed_at>=:p7 AND customer_id=&p8']
};
$('pxDemo').onclick=()=>{
  if(($('planA').value||$('planB').value)&&!confirm('Заменить оба плана синтетическим примером PX?'))return;
  const demo=(queue,first,second)=>[
    '| Id | Operation | Name | Starts | E-Rows | A-Rows | Buffers |',
    '| 0 | UNION-ALL | | 1 | 9 | 40 | 30 |',
    '| 1 |  PX RECEIVE | | | 5 | 30 | |',
    '| 2 |   PX SEND HASH | :TQ'+queue+'1 | | | | |',
    '| 3 |    TABLE ACCESS FULL | F | | 5 | 30 | 20 |',
    '| 4 |  PX RECEIVE | | | | | |',
    '| 5 |   PX SEND HASH | :TQ'+queue+'2 | | | | |',
    '| 6 |    TABLE ACCESS FULL | F | | | | |',
    'Query Block Name / Object Alias (identified by operation id):',
    '  3 - '+first+' / X@'+first, '  6 - '+second+' / X@'+second
  ].join('\n');
  $('planA').value=demo('1000','SEL$1','SEL$2');
  $('planB').value=demo('2000','SEL$2','SEL$1');
  lastPX=pairState();
  $('plans').click();
};
let lastExample='',lastPX='';
const pairState=()=>JSON.stringify(['before','after','planA','planB'].map(k=>$(k).value));
for(const [id,queries] of Object.entries(examplePairs)){
  $(id).onclick=()=>{
    if(pairState()!==lastExample&&['before','after','planA','planB'].some(k=>$(k).value)&&
       !confirm('Заменить оба запроса и плана учебным примером?'))return;
    $('confirmed').value='';
    [$('before').value,$('after').value]=queries;
    if(id==='demoCount'){
      $('planA').value=$('planB').value='';
      lastExample=pairState();
      $('diff').click();
      delta.prepend(el('div','Учебный отчёт за 29 февраля. Проверьте физическую таблицу MVP_ORDERS в изолированной схеме. Скрипт здесь не исполняется.','notice'));
      return;
    }
    $('planA').value=examples.plan;
    $('planB').value=examples.plan.replace('*  1','*  7').replace('1 -','7 -').replaceAll('400','300').replaceAll(' 60 |',' 90 |');
    lastExample=pairState();
    $('diff').click();
    delta.prepend(el('div','Учебные планы иллюстрируют перенумерацию. Они не получены из этих SQL. Эквивалентность не проверена.','notice'));
  };
}

$('sqlFile').onchange=$('planFile').onchange=async e=>{
  const sql=e.target===$('sqlFile');
  const file=e.target.files[0];
  if(!file||mode!==(sql?'sql':'plan'))return;
  e.target.value='';
  const rev=begin(sql?'Загружаем SQL…':'Загружаем план…');
  try{
    if(file.size>90000)throw Error('Сократите файл до 90 КБ.');
    const value=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    if(rev!==revision||mode!==(sql?'sql':'plan'))return;
    if(!value.trim()||value.includes('\0'))throw Error('Пустой или двоичный файл. Нужен текст UTF-8.');
    const reset=sql && ($('schema').value || $('attached').value);
    if(!drafts[mode].synthetic && (reset || $('editor').value) &&
       !confirm(reset?'Загрузить новый SQL и убрать прежнюю схему и план?':'Заменить текст редактора?'))return finishImport(rev);
    if(sql){$('attached').value='';$('schema').value='';}
    $('editor').value=value;$('editor').oninput();analyze();
  }catch(err){finishImport(rev,err instanceof TypeError?'Проверьте кодировку UTF-8.':err.message);}
};
$('previewReport').onclick=()=>{
  try{
    const json=JSON.stringify(evidenceReport(mode,drafts[mode]),null,2);
    const card=el('article');
    card.id='reportPreview';
    card.append(el('h3','Отчёт без текста SQL'),copyBtn(json,'JSON'),btn('Закрыть',()=>card.remove()),el('pre',json));
    $('reportPreview')?.remove();
    $('results').prepend(card);
    card.scrollIntoView({block:'nearest'});
  }catch(e){$('error').textContent=e.message;}
};
$('exportReport').onclick=()=>saveReport(mode,drafts[mode]);
function saveReport(mode,draft){
  try{
    const report=evidenceReport(mode,draft);
    const blob=new Blob([JSON.stringify(report,null,2)],{type:'application/json'});
    const link=el('a');link.href=URL.createObjectURL(blob);link.download='sql-optimizer-'+mode+'.json';
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);
  }catch(e){$('error').textContent=e.message;}
};

$('planExample').onclick=()=>{
  const file=new File([examples.plan+'\n       access("CUSTOMER_ID"=42)\n'],'plan.txt');
  $('planFile').onchange({target:{files:[file]}});
};
