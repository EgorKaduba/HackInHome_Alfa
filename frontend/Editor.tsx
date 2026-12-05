import {useState,type FormEvent} from 'react';
import {technology,policies,fmt,type Step,type Change} from './types';

type Kind='processing'|'waiting';
function ScenarioTimeField({kind,step,change}:{kind:Kind;step:Step;change:Change}){
  const min=`${kind}_min` as const, factor=`${kind}_factor` as const, reason=`${kind}_assumption` as const;
  const [mode,setMode]=useState(change[min]!=null?'min':change[factor]!=null?'factor':'keep');
  const label=kind==='processing'?'Работа':'Ожидание';
  return <fieldset><legend>{label} · As-Is {fmt(step[min])} мин</legend>
    <div className="fields"><label>Изменить через<select name={kind+'Mode'} value={mode} onChange={e=>setMode(e.target.value)}><option value="keep">Без изменений</option><option value="min">Минуты</option><option value="factor">Множитель</option></select></label>
    {mode!=='keep'&&<label>{mode==='min'?'Минуты':'Коэффициент'}<input key={mode} name={kind+'Value'} type="number" step="any" min="0" required defaultValue={mode==='min'?change[min]??step[min]:change[factor]??1}/></label>}</div>
    {mode!=='keep'&&<label>{kind==='waiting'?'Отдельное допущение об ожидании':'Допущение об активной работе'}<textarea name={reason} defaultValue={change[reason]} required/></label>}</fieldset>;
}
export function ScenarioEditor({step,change,onSave,onSuggest,busy}:{step:Step;change:Change;onSave:(o:Change)=>void;onSuggest:()=>void;busy:boolean}){
  const [tech,setTech]=useState(change.technology);
  function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();const f=new FormData(e.currentTarget);
    const o:Change={step_id:step.step_id,technology:tech,rationale:String(f.get('rationale')).trim()};
    const control=String(f.get('human')??'').trim();if(control)o.human_control=control;
    for(const k of ['processing','waiting'] as const){
      const mode=f.get(k+'Mode');
      if(mode==='min'||mode==='factor'){o[`${k}_${mode}`]=Number(f.get(k+'Value'));o[`${k}_assumption`]=String(f.get(k+'_assumption')).trim();}
    }
    onSave(o);
  }
  return <form id="step-editor" className="form" onSubmit={submit}><p className="muted">{policies[step.automation_policy]}</p>
    <label>Технология<select value={tech} onChange={e=>setTech(e.target.value)}>{Object.entries(technology).filter(([id])=>step.automation_policy!=='manual_only'||['none','manual'].includes(id)).map(([id,t])=><option key={id} value={id}>{t}</option>)}</select></label>
    <label>Обоснование выбора<textarea required name="rationale" defaultValue={change.rationale}/></label>
    <label>Контроль человеком<textarea name="human" defaultValue={change.human_control} required={tech==='ocr_llm_human_review'||(step.automation_policy==='human_review'&&!['none','manual'].includes(tech))}/></label>
    <ScenarioTimeField kind="processing" step={step} change={change}/><ScenarioTimeField kind="waiting" step={step} change={change}/>
    <div className="actions"><button className="primary" disabled={busy}>Применить к этапу</button><button type="button" disabled={busy} onClick={onSuggest}>Подставить рекомендацию</button></div></form>;
}
