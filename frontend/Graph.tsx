import {useEffect,useMemo,useState} from 'react';
import {ReactFlow,Background,Controls,Handle,MarkerType,Position,type Node,type NodeProps} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {fmt,technology,type Process,type Result,type Scenario,type Step} from './types';

type Card=Node<{step:Step;base:Step;index:number;future:boolean;tech:string;chosen:boolean;incoming:Position;outgoing:Position},'stage'>;
function Stage({data:d}:NodeProps<Card>){
  const s=d.step;
  return <div className={'stageCard '+(d.chosen?'chosen':'')}>
    <Handle type="target" position={d.incoming}/><Handle type="source" position={d.outgoing}/>
    <div className="nodeline"><b>{String(d.index+1).padStart(2,'0')}</b><span>{s.role}</span></div>
    <strong>{s.name}</strong>
    <div className="nodeTime"><span>Работа <b>{d.future&&d.base.processing_min!==s.processing_min?fmt(d.base.processing_min)+' → ':''}{fmt(s.processing_min)}</b></span>
    <span>Ожидание <b>{d.future&&d.base.waiting_min!==s.waiting_min?fmt(d.base.waiting_min)+' → ':''}{fmt(s.waiting_min)}</b></span></div>
    {d.future&&<small>{technology[d.tech]}</small>}
  </div>;
}
const nodeTypes={stage:Stage};
export function Graph({p,result,scenario,future,selected,onSelect}:{p:Process;result:Result;scenario:Scenario;future:boolean;selected:string;onSelect:(id:string)=>void}){
  const [narrow,setNarrow]=useState(()=>window.innerWidth<650);
  useEffect(()=>{const q=window.matchMedia('(max-width:649px)');const update=()=>setNarrow(q.matches);q.addEventListener('change',update);return()=>q.removeEventListener('change',update);},[]);
  const nodes=useMemo<Card[]>(()=>p.steps.map((base,i)=>{
    const row=narrow?i:Math.floor(i/2),right=!narrow&&(row%2?i%2===0:i%2===1);
    const incoming=narrow||i%2===0?Position.Top:(right?Position.Left:Position.Right);
    const outgoing=narrow||i%2===1?Position.Bottom:(right?Position.Left:Position.Right);
    return {id:base.step_id,type:'stage',position:{x:right?310:0,y:row*173},data:{step:future?result.steps[i]:base,base,index:i,future,tech:scenario.step_overrides.find(x=>x.step_id===base.step_id)?.technology??'none',chosen:selected===base.step_id,incoming,outgoing}};
  }),[p,result,scenario,future,selected,narrow]);
  const edges=useMemo(()=>result.edges.map((e,i)=>({...e,id:'edge-'+i,type:'smoothstep',markerEnd:{type:MarkerType.ArrowClosed,color:'#8e98a8'},style:{stroke:'#8e98a8',strokeWidth:2}})),[result]);
  return <section className="panel"><div className="panelHead"><div><h2>Карта {future?'To-Be':'As-Is'}</h2><p>{future?'Работа и ожидание до → после, мин':'Работа и ожидание, мин на экземпляр'}</p></div><b className="graphCount">{nodes.length} этап. · {edges.length} связ.</b></div>
    <div className="canvas"><ReactFlow key={p.process_id+':'+narrow+':'+p.steps.length} nodes={nodes} edges={edges} nodeTypes={nodeTypes} nodesDraggable={false} nodesConnectable={false} onNodeClick={(_,n)=>onSelect(n.id)}
      fitView={nodes.length<=8} fitViewOptions={{padding:.12,maxZoom:1}} defaultViewport={{x:24,y:16,zoom:.9}} minZoom={.12} maxZoom={1.6} onlyRenderVisibleElements={false}>
      <Background color="#d3d8e1" gap={16}/><Controls showInteractive={false}/></ReactFlow></div></section>;
}
