import {technology,type Scenario,type Process,type Context} from './types';

// Editable scenario assumptions, NOT actual vendor quotes or measured implementation costs.
// Hours are estimated once per technology, plus integration per step and monthly maintenance.
export const COST_CATALOG:Record<string,{setup:number;integration:number;support:number;perCase:number;difficulty:number}>={
  template_automation:{setup:16,integration:8,support:2,perCase:0,difficulty:1},
  rules_api:{setup:40,integration:24,support:4,perCase:0.5,difficulty:1},
  rpa:{setup:64,integration:32,support:8,perCase:1,difficulty:2},
  classic_ml:{setup:120,integration:48,support:16,perCase:1,difficulty:3},
  ocr_llm_human_review:{setup:80,integration:40,support:12,perCase:3,difficulty:3},
  llm_assistant:{setup:64,integration:32,support:8,perCase:2,difficulty:2},
  organization:{setup:0,integration:8,support:1,perCase:0,difficulty:1},
};
export const DEFAULT_REALIZATION=50;
export function estimateCost(process:Process,scenario:Scenario,context:Context){
  const counts:Record<string,number>={};
  const stepMap=new Map(process.steps.map(s=>[s.step_id,s]));
  for(const o of scenario.step_overrides){
    const s=stepMap.get(o.step_id);if(!s)continue;
    const active=o.processing_min??s.processing_min*(o.processing_factor??1);
    const waiting=o.waiting_min??s.waiting_min*(o.waiting_factor??1);
    const id=Object.hasOwn(COST_CATALOG,o.technology)?o.technology:active!==s.processing_min||waiting!==s.waiting_min?'organization':null;
    if(id)counts[id]=(counts[id]||0)+1;
  }
  const rate=context.hourly_cost_rub,volume=context.monthly_volume;
  const rows=Object.entries(counts).map(([id,count])=>{
    const c=COST_CATALOG[id],hours=c.setup+c.integration*count;
    return {id,label:id==='organization'?'Организационные изменения':technology[id],count,hours,support:c.support*count,perCase:c.perCase,investment:hours*rate,monthly:c.support*count*rate+c.perCase*count*volume,difficulty:c.difficulty};
  });
  const sum=(key:'investment'|'monthly')=>Math.round(rows.reduce((a,r)=>a+r[key],0)*100)/100;
  const level=Math.max(0,...rows.map(r=>r.difficulty));
  return {rows,rate,volume,investment:String(sum('investment')),monthly:String(sum('monthly')),realization:String(DEFAULT_REALIZATION),difficulty:['Без внедрения','Низкая','Средняя','Высокая'][level]};
}
