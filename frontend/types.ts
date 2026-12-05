export interface Step {
  step_id: string; name: string; role: string; action_type: string; automation_policy: string;
  processing_min: number; waiting_min: number; next_steps: string[]; description?: string; error_rate?: number;
}
export interface Context {monthly_volume: number; hourly_cost_rub: number}
export interface Process extends Context {process_id: string; name: string; description?: string; steps: Step[]}
export interface Change {
  step_id: string; technology: string; rationale: string; human_control?: string;
  processing_min?:number; waiting_min?:number; processing_factor?:number; waiting_factor?:number;
  processing_assumption?:string; waiting_assumption?:string;
}
export interface Scenario {process_id:string; scenario_id:string; name:string; comparison_context?:Partial<Context>; step_overrides:Change[]}
export interface Recommendation {signals:string[]; risk:string; override:Change;source:'rules'|'llm';needs_llm:boolean}
export interface Result {
  before:Record<string,number>; after:Record<string,number>; delta:Record<string,number|null>;
  edges:{source:string;target:string}[];steps:Step[];context:Context;
}
export interface Review {strategies:Scenario[];strategy_reviews:Record<string,Recommendation[]>;elapsed_ms?:number;result:Result;recommendations:Recommendation[];mode:string;note:string;cache_status:'off'|'skipped'|'miss'|'hit'|'shared'|'fallback'}
export function sourceLabel(review:Review,row:Recommendation){
  if(row.source==='rules')return 'Локальные правила';
  return review.cache_status==='hit'?'ИИ · из кэша':'ИИ · '+review.mode.replace(/^LLM · /,'');
}
export interface Config {build?:string;features?:{chat:boolean;roadmap:boolean};examples:Process[];fixture:Scenario;llm:boolean;model:string;provider:string}
export const technology:Record<string,string>={manual:'Ручная операция',none:'Без изменений',rules_api:'Правила и API',rpa:'RPA',classic_ml:'Классическое ML',ocr_llm_human_review:'OCR / LLM с проверкой',llm_assistant:'LLM-ассистент',template_automation:'Автоматизация шаблона'};
export const policies:Record<string,string>={allow:'Автоматизация разрешена',human_review:'Обязательная проверка человеком',manual_only:'Только ручное выполнение'};
export const fmt=(n:number|null)=>n==null?'—':n.toLocaleString('ru-RU',{maximumFractionDigits:2});
export const empty=(p:Process):Scenario=>({process_id:p.process_id,scenario_id:'local',name:'Рабочий сценарий',step_overrides:[]});
export async function api<T>(url:string,body?:unknown):Promise<T>{
  const res=await fetch('/api/'+url,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(res.status===404&&url.startsWith('assistant/'))throw Error('HTTP 404: сервер не поддерживает /api/'+url+'. Остановите старый сервер, распакуйте обновление целиком в папку с run.cmd и запустите run.cmd заново.');
  if(!res.ok){const e=await res.json().catch(()=>({}));throw Error(typeof e.detail==='string'?e.detail:'Проверьте структуру JSON. Требуется объект процесса или сценария.');}
  return res.json();
}
