import {fmt} from './types';
import {COST_CATALOG,type estimateCost} from './costModel';

export interface Cost {investment:string;monthly:string;realization:string;difficulty:string}
export function resolveCost(estimate:Cost,overrides?:Partial<Cost>):Cost{return {investment:estimate.investment,monthly:estimate.monthly,realization:estimate.realization,difficulty:estimate.difficulty,...overrides};}
export function CostMethod(){return <details className="financeMethod"><summary>Как автоматически оцениваются затраты</summary><p>Учебная модель: базовая настройка один раз на технологию, интеграция и сопровождение на каждый этап. Ставка часа из процесса используется как условная ставка работ по внедрению и сопровождению; расходы на обработку зависят от объёма. Эти нормативы заданы для демонстрации, это не коммерческие предложения. Доля денежной реализации по умолчанию — 50%.</p><div className="tablewrap"><table><thead><tr><th>Технология</th><th>Настройка, ч</th><th>Интеграция, ч/этап</th><th>Сопровождение, ч/мес./этап</th><th>Переменные, ₽/операцию</th></tr></thead><tbody>{Object.entries(COST_CATALOG).map(([id,c])=><tr key={id}><td>{({template_automation:'Шаблоны',rules_api:'Правила/API',rpa:'RPA',classic_ml:'ML',ocr_llm_human_review:'OCR/LLM',llm_assistant:'LLM-ассистент',organization:'Организационные изменения'} as Record<string,string>)[id]}</td><td>{c.setup}</td><td>{c.integration}</td><td>{c.support}</td><td>{fmt(c.perCase)}</td></tr>)}</tbody></table></div><p>Фактические лицензии, разработка, инфраструктура и эффект уточняются на пилоте. Любую итоговую оценку можно заменить вручную.</p></details>;}
function nonnegative(s:string){if(s.trim()==='')return null;const v=Number(s);return Number.isFinite(v)&&v>=0?v:null;}
export function financial(gross:number|null,c:Cost){
  const investment=nonnegative(c.investment), monthly=nonnegative(c.monthly), realization=nonnegative(c.realization);
  const raw=gross!==null&&monthly!==null&&realization!==null&&realization<=100?gross*realization/100-monthly:null;
  const net=raw!==null&&Number.isFinite(raw)?raw:null;
  const year=net!==null&&investment!==null&&Number.isFinite(net*12-investment)?net*12-investment:null;
  // ROI is return on total costs over 12 months, not return divided by CAPEX alone.
  const total=investment!==null&&monthly!==null?investment+12*monthly:null;
  const roi=year!==null&&total!==null&&total>0&&Number.isFinite(year/total*100)?year/total*100:null;
  const payback=investment!==null&&net!==null&&net>0&&Number.isFinite(investment/net)?investment/net:null;
  return {investment,monthly,realization,net,year,roi,payback};
}
export const currency=(n:number|null)=>n===null?'—':fmt(n)+' ₽';
export function paybackLabel(f:ReturnType<typeof financial>){return f.net===null||f.investment===null?'—':f.net<=0?'Не окупается':f.payback===null?'—':fmt(f.payback)+' мес.';}
export function Finance({gross,cost,onChange,name,estimate,overridden,onReset}:{gross:number|null;cost:Cost;onChange:(k:keyof Cost,v:string)=>void;name:string;estimate:ReturnType<typeof estimateCost>;overridden:boolean;onReset:()=>void}){
  const f=financial(gross,cost), ready=f.net!==null&&f.investment!==null&&f.year!==null;
  const series=ready?Array.from({length:13},(_,m)=>f.net!*m-f.investment!):[];
  const low=Math.min(0,...series),high=Math.max(0,...series),span=high-low||1;
  const x=(m:number)=>67+m*38, y=(v:number)=>160-(v-low)/span*125;
  return <section className="panel financePanel" aria-label="Экономическая эффективность"><div className="panelHead"><div><h2>Окупаемость и экономическая эффективность</h2><p>{name} · расчётная модель на 12 месяцев</p></div></div><div className="pad financeGrid">
    <div className="form"><h3>Финансовые допущения</h3><p className="muted">Валовая оценка высвобождённого труда: <b>{currency(gross)}/мес.</b> Затраты рассчитаны автоматически по технологиям сценария и объёму. Можно уточнить их вручную. Ноль указывается явно, пустое поле означает отсутствие данных.</p>
      <label>Разовые инвестиции, ₽<input aria-label="Разовые инвестиции, ₽" type="number" min="0" step="any" placeholder="Разработка, внедрение, интеграция" value={cost.investment} onChange={e=>onChange('investment',e.target.value)}/></label>
      <label>Расходы на эксплуатацию, ₽/мес.<input aria-label="Расходы на эксплуатацию, ₽/мес." type="number" min="0" step="any" placeholder="API, лицензии, сопровождение" value={cost.monthly} onChange={e=>onChange('monthly',e.target.value)}/></label>
      <label>Доля денежной реализации эффекта, %<input aria-label="Доля денежной реализации эффекта, %" type="number" min="0" max="100" step="any" placeholder="0–100" value={cost.realization} onChange={e=>onChange('realization',e.target.value)}/></label>
      <button type="button" disabled={!overridden} onClick={onReset}>Восстановить автооценку</button><p className="micro">{overridden?'Есть ручные допущения':'Автоматическая оценка · учебные нормативы'}</p><p className="muted">Например, 100% — вся стоимость высвобождённого труда превращается в денежную экономию; 0% — только высвобождение ресурсов.</p>
      {(f.investment===null||f.monthly===null||f.realization===null||f.realization>100)&&<p className="status">Заполните неотрицательные затраты и долю от 0 до 100%, чтобы рассчитать все показатели.</p>}
    </div><div><div className="financeMetrics">
      <article><span>Чистый эффект в месяц</span><strong>{currency(f.net)}</strong></article>
      <article><span>Простой срок окупаемости</span><strong>{paybackLabel(f)}</strong></article>
      <article><span>Накопленный эффект за 12 мес.</span><strong>{currency(f.year)}</strong></article>
      <article><span>ROI за 12 месяцев</span><strong>{f.roi===null?'—':fmt(f.roi)+'%'}</strong></article></div>
      {ready&&<div className="financeChart"><h3>Накопленный денежный эффект</h3><svg viewBox="0 0 550 205" role="img" aria-label="График накопленного эффекта за 12 месяцев">
        <line x1="67" y1="22" x2="67" y2="160" stroke="#aebfb3"/><line x1="67" y1={y(0)} x2="523" y2={y(0)} stroke="#718479" strokeDasharray="5 4"/>
        <text x="62" y={y(high)+4} textAnchor="end" fontSize="10">{fmt(high/1000)} тыс.</text>{low!==high&&<text x="62" y={y(low)+4} textAnchor="end" fontSize="10">{fmt(low/1000)} тыс.</text>}
        {[0,3,6,9,12].map(m=><text key={m} x={x(m)} y="183" textAnchor="middle" fontSize="11">{m} мес.</text>)}
        <polyline points={series.map((v,m)=>`${x(m)},${y(v)}`).join(' ')} fill="none" stroke={f.net!>0?'#167a60':'#a4523e'} strokeWidth="3"/>
        {f.payback!==null&&f.payback<=12&&<circle cx={x(f.payback)} cy={y(0)} r="5" fill="#167a60"/>}
      </svg><p className="muted">Месяц 0 — инвестиции, затем постоянный месячный эффект. Пунктир — нулевая отметка.</p></div>}
    </div></div><div className="pad"><h3>Состав автоматической оценки</h3><p className="muted">Условная ставка работ: {fmt(estimate.rate)} ₽/ч · {fmt(estimate.volume)} операций/мес. {overridden?'Таблица показывает базовую автооценку до ручных правок.':''}</p>{estimate.rows.length?<div className="tablewrap"><table><thead><tr><th>Средство реализации</th><th>Этапов</th><th>Часы внедрения</th><th>Разовые затраты</th><th>Расходы/мес.</th></tr></thead><tbody>{estimate.rows.map(r=><tr key={r.id}><td>{r.label}</td><td>{r.count}</td><td>{r.hours}</td><td>{currency(r.investment)}</td><td>{currency(r.monthly)}</td></tr>)}</tbody></table></div>:<p>Нет новых технологий или изменений параметров — затраты на оптимизацию не предполагаются.</p>}</div><CostMethod/><details className="financeMethod"><summary>Формулы и ограничения оценки</summary><p>Чистый эффект = валовая оценка × доля денежной реализации / 100 − расходы в месяц. Срок окупаемости = инвестиции / положительный чистый эффект. Эффект за 12 месяцев = 12 × чистый эффект − инвестиции. ROI = эффект за 12 месяцев / (инвестиции + 12 × расходы) × 100%; при нулевых затратах ROI не определён.</p><p>Условная модель без дисконтирования, налогов и периода внедрения. Вся экономия и расходы — модельные или пользовательские гипотезы, а не гарантированный финансовый результат. При неположительном месячном эффекте окупаемость не наступает.</p></details></section>;
}
