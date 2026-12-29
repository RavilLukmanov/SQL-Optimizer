const assert=require('node:assert/strict'), report=require('../web/evidence.js');
const r={parsed:true,source:'SECRET',findings:[{title:'Test',span:[0,3],fragment:'SECRET'}],
 alternatives:[{title:'Hypothesis',sql:'SECRET'}],orphan_ids:['9'],observed:true,
 nodes:[{id:'0',parent:null,name:'SECRET',actual:'0',estimate:'SECRET',access:['SECRET'],filter:[],missing:['Starts']}]};
for(const mode of ['plan','sql']){
 const o=report(mode,{result:r,dialect:'oracle',text:'SECRET'});
 assert(!JSON.stringify(o).includes('SECRET'));
 if(mode==='plan'){assert.equal(o.nodes[0].actual,'0');assert.equal(o.nodes[0].estimate,null);}
 else assert.equal(o.candidates[0].status,'гипотеза');
}
assert.throws(()=>report('sql',{}));
const hostile={id:'4',parent:'0',name:'SECRET',predicate:'SECRET',alias:'SECRET',buffers:'SECRET',temp:'SECRET',actual:'0',notes:['SECRET']};
const out=report('pair',{result:{nodes:[{match:'paired',reason:'parent',before:hostile,after:null,buffer_delta:null,sql:'SECRET'},
  {match:'SECRET',reason:'SECRET',after:hostile,buffer_delta:'SECRET'}]}});
assert(!JSON.stringify(out).includes('SECRET'));
assert.equal(out.pairs[0].after,null);
assert.equal(out.pairs[0].before.actual,'0');
assert.equal(out.pairs[0].bufferDelta,null);
assert.equal(out.pairs[1].reason,null);
const joint=report('sql',{dialect:'oracle',result:{...r,priority:'SECRET',findings:[{title:'Test',confidence:'SECRET'}]}});
assert.equal(joint.planIncluded,true);
assert(!JSON.stringify(joint).includes('SECRET'));
const move=report('pair',{result:{nodes:[{match:'paired',reason:'relocated',before:{...hostile,block:'SECRET'},after:hostile}]}});
assert.equal(move.pairs[0].reason,'relocated');
assert(!JSON.stringify(move).includes('SECRET'));
for(const elapsed of ['GMT','12:64:23','00:01:03.20']){
 const expected=elapsed==='00:01:03.20'?elapsed:null;
 const n={...r.nodes[0],elapsed,temp:'GMT'};
 const single=report('plan',{result:{...r,nodes:[n]}});
 const pair=report('pair',{result:{nodes:[{match:'paired',before:n,after:n}]}});
 assert.equal(single.nodes[0].elapsed,expected);
 assert.equal(pair.pairs[0].after.elapsed,expected);
 assert.equal(pair.pairs[0].before.temp,null);
}

// Keep the exported evidence counter shape in sync with both plan importers.
for(const v of ['0','10T','1 P','2.5e','2.125K','99999999999999999999E',
                 '1Q','1e3','1,5T','-1T','1TT','1.T','0.5','123456789012345678901E','1 T x','1T\n','１T']){
 const expected=['0','10T','1 P','2.5e','2.125K','99999999999999999999E','0.5'].includes(v)?v:null;
 const n={...r.nodes[0],estimate:v,buffers:v,starts:v,actual:v,temp:v};
 const single=report('plan',{result:{...r,nodes:[n]}});
 const pair=report('pair',{result:{nodes:[{match:'paired',before:n,after:n}]}});
 for(const key of ['estimate','buffers','starts','actual']){
  assert.equal(single.nodes[0][key],expected,v+' single '+key);
  assert.equal(pair.pairs[0].before[key],expected,v+' pair before '+key);
  assert.equal(pair.pairs[0].after[key],expected,v+' pair after '+key);
 }
 assert.equal(pair.pairs[0].before.temp,expected,v+' pair temp');
}
