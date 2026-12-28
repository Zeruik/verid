// Synthetic lookup only. No DOM rendering, storage or study data.
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
Object.defineProperty(globalThis,'sessionStorage',{value:{getItem:()=>null},configurable:true});
const {evidenceIndex}=await import('../verid/static/panels.js');

function sample(size){
  const nodes=Array.from({length:size},(_,i)=>({id:'n'+i}));
  const links=nodes.flatMap(({id},i)=>[0,1,3,3].map(delta=>({source:id,target:nodes[(i+delta)%size].id})));
  return {nodes,links};
}
function scan(g,id){
  const nodes=new Map(g.nodes.map(n=>[n.id,n]));
  return [nodes.get(id),g.links.filter(e=>[e.source,e.target].includes(id))];
}
function lookup(g,id){
  const {nodes,edges}=evidenceIndex(g);
  return [nodes.get(id),edges.get(id)];
}
for(const size of [25,500]){
  const g=sample(size),before=JSON.stringify(g);
  const started=performance.now();
  evidenceIndex(g);
  const build=performance.now()-started;
  for(const n of g.nodes)assert.deepEqual(lookup(g,n.id),scan(g,n.id));
  const changed={nodes:g.nodes,links:g.links.slice(1)};
  assert.deepEqual(lookup(changed,'n0'),scan(changed,'n0'));
  const stats=[[],[]];
  let sum=0;
  for(let i=0;i<41;i++){
    for(const j of i%2?[0,1]:[1,0]){
      const fn=j?lookup:scan,start=performance.now();
      for(let k=0;k<100;k++)sum+=fn(g,g.nodes[(100*i+k)%size].id)[1].length;
      if(i)stats[j].push((performance.now()-start)*10);
    }
  }
  assert.equal(sum,41*2*100*7);
  assert.equal(JSON.stringify(g),before);
  const [scanUs,indexUs]=stats.map(a=>a.sort((x,y)=>x-y)[37]);
  console.log(JSON.stringify({nodes:size,links:g.links.length,buildMs:build,p95BatchMeanUs:{scanUs,indexUs}}));
}
