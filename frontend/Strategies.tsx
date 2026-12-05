import {useEffect,useRef,useState} from 'react';
import {api,fmt,technology,type Process,type Scenario,type Review,type Result,type Context} from './types';
import {resolveCost,CostMethod,financial,currency,paybackLabel,type Cost} from './Finance';
import {estimateCost} from './costModel';
import {StrategyPicker,type AssistantVariant} from './DecisionTools';

const descriptions:Record<string,string>={
  conservative:'Простые правила, API и шаблоны либо сохранение этапа. Без сокращения очереди.',
  balanced:'Выбор технологий по данным, трудозатратам и рискам.',
  maximum:'Наиболее полная обоснованная автоматизация с сохранением ограничений; не обязательно быстрее остальных вариантов.',
  custom:'Собственные настройки. Измените этапы в To-Be — сравнение обновится автоматически.'
};
interface Evaluated {scenario_id:string;result:Result}
export function Strategies({process,scenario,review,context,active,busy,ready,costs,onCost,onResetCost,onAnalyze,onApply,onSnapshot,onSelectPlan}:{process:Process;scenario:Scenario;review:Review;context:Context;active:boolean;busy:boolean;ready:boolean;costs:Record<string,Partial<Cost>>;onResetCost:(id:string)=>void;onCost:(id:string,k:keyof Cost,v:string)=>void;onAnalyze:()=>void;onApply:(s:Scenario)=>void;onSnapshot:(v:AssistantVariant[])=>void;onSelectPlan:(id:string)=>void}){
  const [variants,setVariants]=useState<Scenario[]>([]),[results,setResults]=useState<Evaluated[]>([]);
  const [evaluating,setEvaluating]=useState(false),[evaluError,setEvaluError]=useState(''),[edited,setEdited]=useState<Record<string,boolean>>({}),[source,setSource]=useState('');
  const reviewUsed=useRef<Review>();
  function generate(keepCustom=false){
    const next=review.strategies.map(v=>v.scenario_id==='custom'?{...scenario,scenario_id:'custom',name:v.name}:v);
    setVariants(old=>keepCustom&&old.some(v=>v.scenario_id==='custom')?next.map(v=>v.scenario_id==='custom'?old.find(x=>x.scenario_id==='custom')!:v):next);
    setEdited((old):Record<string,boolean>=>keepCustom&&old.custom?{custom:true}:{});
    reviewUsed.current=review;setSource(review.mode);
  }
  useEffect(()=>{if(ready&&reviewUsed.current!==review)generate(true);},[ready,review]);
  // Working To-Be retains the slot ID: only edits of that slot update its comparison.
  const previousScenario=useRef(scenario);
  useEffect(()=>{
    const previous=previousScenario.current;previousScenario.current=scenario;
    if(!ready||previous===scenario||JSON.stringify(previous.step_overrides)===JSON.stringify(scenario.step_overrides)&&previous.scenario_id===scenario.scenario_id)return;
    const slot=variants.find(v=>v.scenario_id===scenario.scenario_id);
    if(!slot||JSON.stringify(slot.step_overrides)===JSON.stringify(scenario.step_overrides))return;
    setVariants(old=>old.map(v=>v.scenario_id===slot.scenario_id?{...scenario,name:v.name}:v));
    setEdited(old=>({...old,[slot.scenario_id]:true}));
  },[scenario]);
  useEffect(()=>{
    if(!ready||!variants.length)return;
    let cancelled=false;setEvaluating(true);setEvaluError('');setResults([]);
    api<Evaluated[]>('strategies/evaluate',{process,scenarios:variants,context}).then(value=>{if(!cancelled)setResults(value);}).catch(e=>{if(!cancelled)setEvaluError(e instanceof Error?e.message:'Ошибка сравнения');}).finally(()=>{if(!cancelled)setEvaluating(false);});
    return()=>{cancelled=true;};
  },[ready,process,variants,context.monthly_volume,context.hourly_cost_rub]);
  useEffect(()=>{
    onSnapshot(ready?variants.map(v=>({scenario:{...v,comparison_context:context},finance:resolveCost(estimateCost(process,v,context),costs[v.scenario_id])})):[]);
  },[ready,variants,process,context.monthly_volume,context.hourly_cost_rub,costs,onSnapshot]);
  const disabled=busy||evaluating;
  function updateCost(id:string,k:keyof Cost,value:string){onCost(id,k,value);}
  if(!ready)return <section hidden={!active} className="strategyPanel panel" aria-label="Сравнение стратегий"><div className="panelHead"><h2>Сравнение стратегий оптимизации</h2></div><div className="pad strategyEmpty"><h3>Расчёты ещё не производились</h3><p>Запустите «Анализ LLM» на вкладке «Обзор процесса». После завершения здесь появятся стратегии и сравнение их показателей.</p><button className="primary" disabled={busy} onClick={onAnalyze}>Перейти к анализу</button></div></section>;
  const data=variants.map(v=>({v,r:results.find(row=>row.scenario_id===v.scenario_id)?.result,c:resolveCost(estimateCost(process,v,context),costs[v.scenario_id])}));
  const measureRows:[string,(r:Result)=>number|null,string][]=[
    ['Полный цикл',r=>r.after.cycle_minutes,'мин'],['Активная работа',r=>r.after.active_minutes,'мин'],['Ожидание',r=>r.after.waiting_minutes,'мин'],['Высвобождение труда',r=>r.delta.monthly_labor_hours,'ч/мес'],['Валовая экономия',r=>r.delta.monthly_labor_cost_rub,'₽/мес'],['Сокращение цикла',r=>r.delta.cycle_minutes_pct,'%']];
  const automation=(v:Scenario)=>v.step_overrides.filter(o=>!['none','manual'].includes(o.technology));
  return <section hidden={!active} className="strategyPanel panel" aria-label="Сравнение стратегий">
    <div className="panelHead"><div><h2>Сравнение стратегий оптимизации</h2><p>Три стратегии из анализа As-Is и пользовательский To-Be. Все оценки — редактируемые гипотезы.</p></div></div>
    <div className="pad">
      <p className="muted">Общие условия для всех вариантов: {fmt(context.monthly_volume)} экз./мес. · {fmt(context.hourly_cost_rub)} ₽/ч. Изменить их можно во вкладке «Сравнение и эффект».</p>
      {source&&<p className="micro">Источник исходных предложений: {source}</p>}
      {!review.mode.startsWith('LLM · ')&&<p className="status">Локальный режим: альтернативные технологии ограничены правилами; сбалансированный и максимальный варианты могут совпадать. Чтобы получить варианты ИИ, запустите «Анализ LLM» в обзоре процесса.</p>}
      {review.mode.startsWith('LLM · ')&&<p className="status">Три автоматические стратегии обновляются при новом анализе; их ручные правки и финансовые допущения сбрасываются. Пользовательский вариант сохраняется. Оценки времени нужно подтвердить пилотом.</p>}
      {evaluError&&<p role="alert" className="error">{evaluError}</p>}{evaluating&&<p role="status">Расчёт стратегий…</p>}
      {variants.length>0&&<>
      <div className="strategyCards">{data.map(({v,r})=><article key={v.scenario_id} className="strategyCard"><h3>{v.name}</h3><p>{edited[v.scenario_id]?'Настроено пользователем в рабочем To-Be.':descriptions[v.scenario_id]}</p><strong>{r?fmt(r.after.cycle_minutes)+' мин':'—'}</strong><small>Полный цикл · To-Be</small><div className="actions"><button className="primary" disabled={disabled} onClick={()=>onApply({...v,comparison_context:{...context}})}>Открыть в To-Be</button></div></article>)}</div>
      <StrategyPicker process={process} data={data} disabled={disabled} onApply={v=>onApply({...v,comparison_context:{...context}})} onSelectPlan={onSelectPlan}/>
      <div className="tablewrap strategyTable"><table><thead><tr><th>Показатель</th><th>As-Is</th>{data.map(({v})=><th key={v.scenario_id}>{v.name}</th>)}</tr></thead><tbody>
      {measureRows.map(([name,get,unit],i)=><tr key={name}><td>{name}, {unit}</td><td>{results[0]?fmt(i===0?results[0].result.before.cycle_minutes:i===1?results[0].result.before.active_minutes:i===2?results[0].result.before.waiting_minutes:0):'—'}</td>{data.map(({v,r})=><td key={v.scenario_id}>{r?fmt(get(r)):'—'}</td>)}</tr>)}
      <tr><td>Предложено автоматизировать</td><td>—</td>{data.map(({v})=><td key={v.scenario_id}>{automation(v).length} из {process.steps.length}</td>)}</tr>
      <tr><td>Технологии</td><td>—</td>{data.map(({v})=><td key={v.scenario_id}>{Array.from(new Set(automation(v).map(o=>technology[o.technology]))).join(', ')||'Без автоматизации'}</td>)}</tr>
      <tr><td>Источник финансовых допущений</td><td>—</td>{data.map(({v})=><td key={v.scenario_id}>{Object.keys(costs[v.scenario_id]||{}).length?'Есть ручные правки':'Автооценка'}<br/><button disabled={!Object.keys(costs[v.scenario_id]||{}).length} onClick={()=>onResetCost(v.scenario_id)}>Сбросить к автооценке</button></td>)}</tr>
      <tr><td>Сложность внедрения (оценка)</td><td>—</td>{data.map(({v,c})=><td key={v.scenario_id}><select aria-label={'Сложность: '+v.name} value={c.difficulty} onChange={e=>updateCost(v.scenario_id,'difficulty',e.target.value)}><option value="">Не оценена</option><option>Без внедрения</option><option>Низкая</option><option>Средняя</option><option>Высокая</option></select></td>)}</tr>
      {([['investment','Разовые затраты, ₽'],['monthly','Расходы в месяц, ₽'],['realization','Доля валового эффекта, превращаемая в денежную экономию, %']] as const).map(([k,label])=><tr key={k}><td>{label}</td><td>—</td>{data.map(({v,c})=><td key={v.scenario_id}><input aria-label={label+': '+v.name} type="number" min="0" max={k==='realization'?100:undefined} step="any" placeholder="Не задано" value={c[k]} onChange={e=>updateCost(v.scenario_id,k,e.target.value)}/></td>)}</tr>)}
      {(['Чистый условный эффект, ₽/мес','Окупаемость, мес.','Эффект за 12 месяцев, ₽','ROI за 12 месяцев, %']).map((label,i)=><tr key={label}><td>{label}</td><td>—</td>{data.map(({v,r,c})=>{
        const f=financial(r?.delta.monthly_labor_cost_rub??null,c);
        return <td key={v.scenario_id}>{i===0?currency(f.net):i===1?paybackLabel(f):i===2?currency(f.year):f.roi===null?'—':fmt(f.roi)+'%'}</td>;
      })}</tr>)}
      </tbody></table></div>
      <CostMethod/><h3>Различия по этапам и основания выбора</h3>
      <p className="muted">Технология, минуты работы и ожидания, допущения, риски и контроль по каждому варианту. Выбор LLM может совпадать между сценариями.</p>
      <div className="tablewrap strategyTable strategyDetail"><table><thead><tr><th>Этап / As-Is</th>{data.map(({v})=><th key={v.scenario_id}>{v.name}</th>)}</tr></thead><tbody>
      {process.steps.map((step,i)=><tr key={step.step_id}><td><strong>{i+1}. {step.name}</strong><p>{fmt(step.processing_min)} мин работы / {fmt(step.waiting_min)} мин ожидания</p></td>{data.map(({v,r})=>{
        const o=v.step_overrides.find(x=>x.step_id===step.step_id), row=review.strategy_reviews[v.scenario_id]?.find(x=>x.override.step_id===step.step_id), target=r?.steps.find(x=>x.step_id===step.step_id);
        const original=!edited[v.scenario_id]&&v.scenario_id!=='custom';
        return <td key={v.scenario_id}><strong>{technology[o?.technology??'none']}</strong><p>{target?fmt(target.processing_min)+' / '+fmt(target.waiting_min)+' мин':'—'}</p><small>{original?(row?.source==='llm'?'ИИ · гипотеза':'Локальные правила'):'Пользовательские настройки'}</small><p>{o?.rationale||'Без изменений'}</p>{original&&row?.signals.length? <p><b>Признаки:</b> {row.signals.join(' ')}</p>:null}{o?.processing_assumption&&<p><b>Работа:</b> {o.processing_assumption}</p>}{o?.waiting_assumption&&<p><b>Очередь:</b> {o.waiting_assumption}</p>}{original&&row?.risk&&<p><b>Риск:</b> {row.risk}</p>}{o?.human_control&&<p><b>Контроль:</b> {o.human_control}</p>}</td>;
      })}</tr>)}
      </tbody></table></div>
      <p>Валовая экономия = разница стоимости активного труда. Чистый условный эффект = валовая экономия × доля реализации / 100 − ежемесячные расходы. Окупаемость = разовые затраты / положительный чистый эффект. ROI за 12 месяцев = (12 × чистый эффект − инвестиции) / (инвестиции + 12 × ежемесячные расходы) × 100%. Неизвестные затраты не считаются нулевыми. Высвобождение труда не гарантирует денежной экономии.</p>
      <p>Для индивидуальной настройки откройте нужную стратегию в To-Be и отредактируйте этапы. Изменения автоматически обновляют выбранный вариант. Во вкладке «Сравнение и эффект» доступны подробный финансовый калькулятор и график. Финансовые параметры общие для выбранной стратегии в обеих вкладках. Данные сравнения хранятся до загрузки другого процесса или обновления страницы.</p>
      </>}
    </div>
  </section>;
}
