import {useEffect,useRef,useState,type FormEvent} from 'react';
import {createRoot} from 'react-dom/client';
import {Graph} from './Graph';
import {ScenarioEditor} from './Editor';
import {ReviewPanel} from './ReviewPanel';
import {Strategies} from './Strategies';
import {ProcessChat,Roadmap,type AssistantVariant} from './DecisionTools';
import {Finance,resolveCost,type Cost} from './Finance';
import {estimateCost} from './costModel';
import {api,empty,fmt,technology,policies,sourceLabel,type Process,type Change,type Scenario,type Config,type Review,type Result} from './types';
import './style.css';

type Tab='overview'|'scenario'|'effect'|'strategies'|'assistant'|'roadmap';
const names:Record<Tab,string>={overview:'Обзор процесса',scenario:'Сценарий To-Be',effect:'Сравнение и эффект',strategies:'Стратегии оптимизации',assistant:'ИИ-ассистент',roadmap:'Дорожная карта'};
const measures=[['active_minutes','Работа, мин/экз.'],['waiting_minutes','Ожидание, мин/экз.'],['cycle_minutes','Полный цикл, мин/экз.'],['monthly_labor_hours','Трудозатраты, ч/мес'],['monthly_labor_cost_rub','Стоимость труда, ₽/мес']];
function Metric({label,value,unit}:{label:string;value:number|null;unit:string}){return <article><span>{label}</span><strong>{fmt(value)} <small>{unit}</small></strong></article>}
function App(){
  const [config,setConfig]=useState<Config>(),[p,setProcess]=useState<Process>(),[scenario,setScenario]=useState<Scenario>(),[review,setReview]=useState<Review>(),[result,setResult]=useState<Result>();
  const [tab,setTab]=useState<Tab>('overview'),[selected,setSelected]=useState(0),[draft,setDraft]=useState<Change>(),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const [pending,setPending]=useState<'request'|'llm'|null>(null),[localChoices,setLocalChoices]=useState(new Map<string,string>());
  const busy=pending!==null;
  const [processRevision,setProcessRevision]=useState(0);
  const [assistantVariants,setAssistantVariants]=useState<AssistantVariant[]>([]);
  const [planChoice,setPlanChoice]=useState('balanced');
  const [strategiesReady,setStrategiesReady]=useState(false),[finance,setFinance]=useState<Record<string,Partial<Cost>>>({});
  function updateFinance(id:string,k:keyof Cost,value:string){setFinance(old=>({...old,[id]:{...(old[id]||{}),[k]:value}}));}
  function resetFinance(id:string){setFinance(old=>{const next={...old};delete next[id];return next;});}
  function analysisReady(x:Review){setReview(x);setStrategiesReady(true);setFinance(old=>Object.fromEntries(Object.entries(old).filter(([id])=>!['conservative','balanced','maximum'].includes(id))));}
  const file=useRef<HTMLInputElement>(null),version=useRef(0);
  async function run(task:(current:()=>boolean)=>Promise<void>,kind:'request'|'llm'='request'){
    const id=++version.current,current=()=>id===version.current;setPending(kind);setError('');setNotice('');
    try{await task(current);}catch(e){if(current())setError(e instanceof Error?e.message:'Ошибка запроса');}finally{if(current())setPending(null);}
  }
  async function open(raw:Process,current:()=>boolean){
    const data=await api<Review>('analyze',{process:raw,prepare_strategies:false});if(!current())return;
    setProcessRevision(v=>v+1);setAssistantVariants([]);setPlanChoice('balanced');setStrategiesReady(false);setFinance({});setProcess(raw);setScenario(empty(raw));setReview(data);setResult(data.result);setDraft(undefined);setTab('overview');
    setLocalChoices(new Map(data.recommendations.map(({override:o})=>[o.step_id,o.technology])));
    setSelected(raw.steps.reduce((best,s,i)=>s.waiting_min>raw.steps[best].waiting_min?i:best,0));
  }
  useEffect(()=>{void run(async current=>{const cfg=await api<Config>('config');if(current())setConfig(cfg);await open(cfg.examples[0],current);});},[]);
  const commit=async(next:Scenario,current:()=>boolean,msg:string)=>{
    const data=await api<Result>('evaluate',{process:p,scenario:next});if(!current())return;
    setScenario(next);setResult(data);setDraft(undefined);setNotice(msg);
  };
  async function importFile(f:File){
    await run(async current=>{
      let value;try{value=JSON.parse((await f.text()).replace(/^\uFEFF/,''));}catch{throw Error('Синтаксическая ошибка JSON. Проверьте кавычки, скобки и запятые.');}
      if(value&&typeof value==='object'&&('scenario_id' in value||'step_overrides' in value)){
        await commit(value,current,'Сценарий загружен из '+f.name);if(current())setTab('scenario');
      }else{await open(value,current);if(current())setNotice('Процесс загружен из '+f.name);}
    });
  }
  const header=<header><div className="top"><div className="brand"><i aria-hidden="true">↗</i><span>AI Process Architect<small>Рабочее пространство аналитика</small></span></div><div className="actions">
    {config&&<select aria-label="Учебные примеры" value="" onChange={e=>{const next=config.examples[Number(e.target.value)];if(next)void run(c=>open(next,c));}} disabled={busy}><option value="" disabled>Примеры процессов</option>{config.examples.map((e,i)=><option value={i} key={e.process_id}>{e.process_id} · {e.name}</option>)}</select>}
    <button className="primary" onClick={()=>file.current?.click()} disabled={busy||!config}>↑ Загрузить JSON</button><input type="file" accept=".json,application/json" hidden ref={file} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void importFile(f);}}/></div></div></header>;
  if(!p||!scenario||!review||!result||!config)return <>{header}<main><p role="status">{error||'Загружаем процесс…'}</p></main></>;
  const s=p.steps[selected],r=review.recommendations[selected],o=r.override,ctx=result.context;
  const applied=scenario.step_overrides.find(x=>x.step_id===s.step_id);
  const edit=draft||applied||{step_id:s.step_id,technology:s.automation_policy==='manual_only'?'manual':'none',rationale:'Сохранить текущий способ выполнения.'};
  function select(index:number){setSelected(index);setDraft(undefined);}
  function updateStep(change:Change){
    const previous=scenario!.step_overrides.find(v=>v.step_id===change.step_id);
    const same=previous&&Object.keys(previous).length===Object.keys(change).length&&Object.entries(previous).every(([k,v])=>change[k as keyof Change]===v);
    const changes=same?scenario!.step_overrides:previous?scenario!.step_overrides.map(v=>v.step_id===change.step_id?change:v):[...scenario!.step_overrides,change];
    void assign({...scenario!,step_overrides:changes},'Параметры этапа сохранены.');
  }
  const assign=(next:Scenario,msg:string)=>run(c=>commit(next,c,msg));
  function replace(next:Scenario,msg:string,destination?:Tab){
    if((scenario!.step_overrides.length||scenario!.comparison_context)&&!window.confirm('Заменить текущие настройки сценария?'))return;
    void run(async current=>{await commit(next,current,msg);if(destination&&current())setTab(destination);});
  }
  const proposals=review.recommendations.map(row=>row.override);
  const proposalsApplied=scenario.scenario_id==='balanced'&&JSON.stringify(proposals)===JSON.stringify(scenario.step_overrides);
  const strategySuggestion=review.strategy_reviews[scenario.scenario_id]?.find(row=>row.override.step_id===s.step_id)?.override;
  const suggested=strategySuggestion||('custom'===scenario.scenario_id?edit:o);
  const costEstimate=estimateCost(p,scenario,ctx);
  function applyProposals(destination?:Tab){
    if(proposalsApplied&&destination){setTab(destination);return;}
    const balanced=review!.strategies.find(v=>v.scenario_id==='balanced');
    replace({...balanced||empty(p!),scenario_id:balanced?'balanced':'local',name:balanced?.name||'Гипотезы пилота',comparison_context:{...ctx},step_overrides:proposals},'Сбалансированный сценарий применён. Эффект пересчитан.',destination);
  }
  function exportFile(){
    const url=URL.createObjectURL(new Blob([JSON.stringify(scenario,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='scenario-'+p!.process_id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  function changeContext(e:FormEvent<HTMLFormElement>){e.preventDefault();const f=new FormData(e.currentTarget);void assign({...scenario!,comparison_context:{monthly_volume:Number(f.get('volume')),hourly_cost_rub:Number(f.get('rate'))}},'Сравнение пересчитано.');}
  const stageSelector=<label className="selector">Этап<select value={selected} onChange={e=>select(Number(e.target.value))}>{p.steps.map((v,i)=><option key={v.step_id} value={i}>{i+1}. {v.name}</option>)}</select></label>;
  return <>{header}<main aria-busy={busy}><div className="intro"><div className="eyebrow">AI PROCESS ARCHITECT · ХАКАТОН 2026</div><span className="id">{p.process_id}</span><h1>{p.name}</h1><p>{p.description}</p></div>
    <nav className="workspaceTabs" aria-label="Разделы приложения">{(Object.keys(names) as Tab[]).map(t=><button key={t} aria-current={tab===t?'page':undefined} onClick={()=>{setTab(t);setError('');setNotice('');}}>{names[t]}</button>)}</nav>
    {error&&<div className="error" role="alert">{error}</div>}{(notice||busy)&&<div className="status" role="status">{pending==='llm'?'ИИ формирует три стратегии оптимизации. Ожидаем ответ модели…':busy?'Выполняется запрос…':notice}</div>}
    {tab==='strategies'||tab==='assistant'||tab==='roadmap'?null:tab==='effect'?<div className="metrics"><Metric label="Валовая экономия" value={result.delta.monthly_labor_cost_rub} unit="₽/мес"/><Metric label="Активные часы" value={result.delta.monthly_labor_hours} unit="ч/мес"/><Metric label="Сокращение работы" value={result.delta.active_minutes_pct} unit="%"/><Metric label="Сокращение цикла" value={result.delta.cycle_minutes_pct} unit="%"/></div>:
    <div className="metrics">{(['cycle_minutes','active_minutes','waiting_minutes','monthly_labor_hours'] as const).map((k,i)=><Metric key={k} label={['Полный цикл','Активная работа','Ожидание','Трудозатраты'][i]+' · '+(tab==='overview'?'As-Is':'To-Be')} value={(tab==='overview'?result.before:result.after)[k]} unit={i===3?'ч/мес':'мин'}/>)}</div>}
    {tab==='overview'&&<section className="toolbar analysisToolbar"><div><strong>Анализ этапов</strong><small>Источник рекомендаций · {review.mode}</small>{review.cache_status!=='off'&&review.elapsed_ms!==undefined&&<small>Время анализа: {review.elapsed_ms<1000?fmt(review.elapsed_ms)+' мс':fmt(review.elapsed_ms/1000)+' с'}</small>}{config.llm&&<small>Этапов для модели: {review.recommendations.filter(row=>row.needs_llm).length} из {p.steps.length}. Провайдер · {config.provider}.</small>}</div><div className="actions"><button disabled={busy} onClick={()=>void run(async c=>{const x=await api<Review>('analyze',{process:p,scenario});if(c()){analysisReady(x);setNotice('Анализ по локальным правилам завершён.');}})}>Анализ по правилам</button>
    <button className="primary" disabled={busy||!config.llm} title={config.llm?'Отправить описание процесса настроенной модели':'Для подключения Groq задайте GROQ_API_KEY в .env на сервере'} onClick={()=>void run(async c=>{const x=await api<Review>('analyze',{process:p,scenario,use_llm:true});if(c()){analysisReady(x);setNotice(x.mode.startsWith('LLM · ')?'Три стратегии готовы. Откройте вкладку «Стратегии оптимизации».':'');}},'llm')}>{pending==='llm'?'Ожидаем модель…':config.llm?'Анализ LLM · '+config.model:'LLM не настроена'}</button></div></section>}
    {tab==='overview'&&pending!=='llm'&&<ReviewPanel process={p} review={review} localChoices={localChoices} busy={busy} applied={proposalsApplied} onApply={()=>applyProposals('effect')} onStrategies={()=>setTab('strategies')}/>}
    {tab==='overview'&&!review.recommendations.some(v=>v.signals.length)&&<p className="status">Существенных проблем по заданным порогам не обнаружено.</p>}
    {tab==='scenario'&&<div className="toolbar"><div><strong>{scenario.name}</strong><small>Настроено этапов: {scenario.step_overrides.length} из {p.steps.length}</small></div><div className="actions">
    <button disabled={busy} className="primary" type="submit" form="step-editor">Применить изменения</button>
    {p.process_id===config.fixture.process_id&&<button disabled={busy} onClick={()=>replace(config.fixture,'Загружен учебный сценарий.')}>Пример из задания</button>}<button onClick={exportFile}>Скачать JSON</button><button disabled={busy} onClick={()=>replace(empty(p),'Восстановлен исходный процесс.')}>Сбросить</button></div></div>}
    {tab==='strategies'||tab==='assistant'||tab==='roadmap'?null:tab!=='effect'?<div className="grid"><Graph p={p} result={result} scenario={scenario} future={tab==='scenario'} selected={s.step_id} onSelect={id=>select(p.steps.findIndex(v=>v.step_id===id))}/>
      <aside className="panel"><div className="panelHead">{stageSelector}</div><div className="pad">
      {tab==='overview'?<><p className="micro">Факты</p><p>{s.description}</p><p>{s.role} · {policies[s.automation_policy]} · Ошибки: {s.error_rate==null?'нет данных':fmt(s.error_rate*100)+'%'}</p>
      {r.signals.length?<ul>{r.signals.map(v=><li key={v}>{v}</li>)}</ul>:<p>Показатели ниже порогов отбора.</p>}
      <hr/><p className="micro">Рекомендация · {sourceLabel(review,r)}</p><h3>{technology[o.technology]}</h3><p>{o.rationale}</p><p><b>Ограничение.</b> {r.risk}</p>{o.human_control&&<p><b>Контроль.</b> {o.human_control}</p>}
      <hr/><p className="micro">Допущения для пилота</p><p>{o.processing_assumption||'Активное время сохраняется.'}</p><p>{o.waiting_assumption||'Ожидание сохраняется.'}</p>
      <button className="primary" disabled={busy} onClick={()=>{setDraft({...suggested});setTab('scenario');}}>Проверить в сценарии →</button></>:
      <ScenarioEditor key={scenario.scenario_id+s.step_id+JSON.stringify(edit)} busy={busy} step={s} change={edit} onSuggest={()=>setDraft({...suggested})} onSave={updateStep}/>}</div></aside></div>:
      <div className="grid"><section className="panel"><div className="panelHead"><div><h2>Эффект сценария</h2><p>{scenario.name}</p></div></div><div className="pad tablewrap"><table><thead><tr>{['Показатель','As-Is','To-Be','Сокращение'].map(t=><th key={t}>{t}</th>)}</tr></thead><tbody>{measures.map(([k,t])=><tr key={k}><td>{t}</td><td>{fmt(result.before[k])}</td><td>{fmt(result.after[k])}</td><td>{fmt(result.delta[k])}</td></tr>)}</tbody></table><p>Валовая оценка учитывает активные часы. Внедрение, API, сопровождение и контроль качества требуют отдельной оценки.</p></div></section>
      <aside className="panel"><div className="panelHead"><h2>Условия сравнения</h2></div><form className="pad form" key={ctx.monthly_volume+'-'+ctx.hourly_cost_rub} onSubmit={changeContext}><p>{p.monthly_volume===ctx.monthly_volume&&p.hourly_cost_rub===ctx.hourly_cost_rub?'Исходные условия':'Сценарные условия'} для обоих состояний</p><label>Экземпляров в месяц<input name="volume" type="number" min="1" step="1" defaultValue={ctx.monthly_volume} required/></label><label>Стоимость активного часа, ₽<input name="rate" type="number" min="0" step="any" defaultValue={ctx.hourly_cost_rub} required/></label><div className="actions"><button className="primary" disabled={busy}>Пересчитать</button><button type="button" onClick={()=>{const next={...scenario};delete next.comparison_context;void assign(next,'Восстановлены исходные условия.');}}>Вернуть исходные</button></div></form></aside></div>}
    {tab==='effect'&&<Finance gross={result.delta.monthly_labor_cost_rub} cost={resolveCost(costEstimate,finance[scenario.scenario_id])} estimate={costEstimate} overridden={!!Object.keys(finance[scenario.scenario_id]||{}).length} onReset={()=>resetFinance(scenario.scenario_id)} onChange={(k,v)=>updateFinance(scenario.scenario_id,k,v)} name={scenario.name}/>}
    <Strategies onSnapshot={setAssistantVariants} onSelectPlan={id=>{setPlanChoice(id);setTab('roadmap');}} key={processRevision} ready={strategiesReady} costs={finance} onCost={updateFinance} onResetCost={resetFinance} process={p} scenario={scenario} review={review} context={ctx} active={tab==='strategies'} busy={busy} onAnalyze={()=>setTab('overview')} onApply={next=>replace(next,'Стратегия открыта. Изменения этапов автоматически обновят её в сравнении.','scenario')}/>
    {(tab==='assistant'||tab==='roadmap')&&(!config.features?.chat||!config.features?.roadmap)&&<p className="error" role="alert">Сервер не поддерживает новые API-маршруты. Текущая сборка: {config.build||'неизвестна'}. Остановите старый сервер и запустите обновлённый run.cmd.</p>}
    <section hidden={tab!=='roadmap'} className="roadmapPage" aria-label="Раздел дорожной карты">
      {strategiesReady&&assistantVariants.length>0?<Roadmap key={'road-'+processRevision} process={p} variants={assistantVariants.map(v=>v.scenario)} context={ctx} selected={planChoice} onSelect={setPlanChoice} disabled={busy} llmEnabled={config.llm}/>:<section className="panel"><div className="panelHead"><h2>Дорожная карта внедрения</h2></div><div className="pad strategyEmpty"><h3>Стратегии ещё не рассчитаны</h3><p>Запустите анализ на вкладке «Обзор процесса», чтобы выбрать стратегию и сформировать план внедрения.</p><button className="primary" disabled={busy} onClick={()=>setTab('overview')}>Перейти к анализу</button></div></section>}
    </section>
    <ProcessChat key={'chat-'+processRevision} process={p} scenario={scenario} finance={resolveCost(costEstimate,finance[scenario.scenario_id])} alternatives={assistantVariants} active={tab==='assistant'} llmEnabled={config.llm}/>
    <details className="panel method"><summary>Методика анализа и расчёта</summary><p>Нагрузка — от 5 мин на экземпляр либо от 1 мин и 40 ч/мес. Очередь — от 30 мин, не короче работы, от 15% суммарного ожидания. Порог ошибок — 5%. Ошибки учитываются только при диагностике.</p><p>Правила выбирают технологию по типу действия, роли, описанию и политике контроля. Стартовые гипотезы сокращения работы — 25% для формальных операций и 20% для анализа документов или текста. Изменение очереди на 10% требует отдельной организационной гипотезы. Для LLM отбираются этапы с сигналом нагрузки или ошибок, где разрешён выбор технологии. Ручные и сервисные операции обрабатываются локально. Модель получает краткий маршрут и подробности отобранных этапов и формирует три независимых стратегии с абсолютными временами и обоснованиями. Все три проверяются сервером, затем KPI рассчитываются независимо от LLM. Проверенный ответ доступен повторно из кэша.</p><p>Цикл = работа + ожидание. Часы в месяц = объём × работа / 60. Стоимость = часы × ставка. Сокращение = As-Is − To-Be. Множитель всегда применяется к As-Is. Минуты роли «Сервис» учитываются в учебной модели на общих основаниях.</p></details>
    <footer><strong>AI Process Architect</strong><span>Hack iN Home 2026 · Независимый учебный прототип · {config.build||'Сборка не определена'}</span></footer></main></>;
}
createRoot(document.getElementById('root')!).render(<App/>);
