'use strict';
// Explicit allowlist. Never serialize the original editor, arbitrary plan strings or notes.
function evidenceReport(mode,draft){
  const r=draft.result;
  if(!r)throw Error('Сначала выполните анализ.');
  const base={version:8,mode,status:'Не проверено. Статический отчёт без SQL, имён объектов и значений предикатов.'};
  if(mode==='sql')return {...base,dialect:draft.dialect,parsed:r.parsed,
    planIncluded:Boolean(r.priority),
    findings:r.findings.map(x=>({title:x.title,offset:x.span,
      confidence:['низкая','средняя','высокая'].includes(x.confidence)?x.confidence:null})),
    candidates:r.alternatives.map(x=>({title:x.title,status:'гипотеза',offset:x.span}))};
  // Same bounded decimal counter contract as the plan importers; no arbitrary text.
  const metric=v=>{
    const m=typeof v==='string'&&/^([0-9]+(?:\.[0-9]+)?)(?: *([KMGTPE]))?$/i.exec(v);
    return m&&m[0]===v&&m[1].length<=20?v:null;
  };
  const elapsed=v=>typeof v==='string'&&/^\d+:[0-5]\d:[0-5]\d(?:\.\d+)?$/.test(v)?v:null;
  const id=v=>typeof v==='string'&&/^\d+$/.test(v)?v:null;
  if(mode==='pair'){
    const counters=n=>n?{id:id(n.id),parent:id(n.parent),starts:metric(n.starts),
      actual:metric(n.actual),estimate:metric(n.estimate),buffers:metric(n.buffers),
      elapsed:elapsed(n.elapsed),temp:metric(n.temp),inactive:n.inactive===true}:null;
    return {...base,pairs:r.nodes.map(row=>({
      match:['paired','ambiguous','added','removed'].includes(row.match)?row.match:null,
      reason:['parent','branch','predicate','relocated'].includes(row.reason)?row.reason:null,
      bufferDelta:Number.isFinite(row.buffer_delta)?row.buffer_delta:null,
      before:counters(row.before),after:counters(row.after)
    }))};
  }
  return {...base,observations:r.observed,unlinked:r.orphan_ids.length,
    nodes:r.nodes.map(n=>({id:id(n.id),parent:id(n.parent),inactive:n.inactive,
      estimate:metric(n.estimate),starts:metric(n.starts),actual:metric(n.actual),
      elapsed:elapsed(n.elapsed),buffers:metric(n.buffers),rowsPerStart:n.per_start,
      accessCount:n.access.length,filterCount:n.filter.length,missing:n.missing}))};
}
if(typeof module!=='undefined')module.exports=evidenceReport;
