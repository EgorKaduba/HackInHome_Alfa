import {technology,sourceLabel,type Process,type Review} from './types';

type Props = {
  process: Process;
  review: Review;
  localChoices: Map<string,string>;
  busy: boolean;
  applied: boolean;
  onApply: () => void;
  onStrategies: () => void;
};

export function ReviewPanel({process,review,localChoices,busy,applied,onApply,onStrategies}:Props){
  if(review.note) return <section className="reviewFallback" role="status">
    <h3>Ответ ИИ не использован</h3><p>{review.note}</p>
  </section>;
  if(review.cache_status==='skipped')return <section className="panel pad" role="status"><h3>Достаточно локальных правил</h3><p>Запрос к модели не потребовался. Ручные и сервисные операции, этапы ниже порогов нагрузки и ошибок, а также отдельные очереди обработаны локально.</p></section>;
  if(!review.mode.startsWith('LLM · ')) return null;
  const rows=review.recommendations;
  const modelRows=rows.filter(r=>r.source==='llm');
  const changed=modelRows.filter(({override:o})=>localChoices.get(o.step_id)!==o.technology).length;
  const names=new Map(process.steps.map(s=>[s.step_id,s.name]));
  return <section className="panel reviewPanel" aria-label="Результат ИИ-анализа">
    <div className="panelHead"><div>
      <h2>Результат ИИ-анализа</h2><p>Три стратегии сформированы. Ниже — сбалансированный вариант.</p>
      <p>Этапов от ИИ — {modelRows.length} из {rows.length}. {changed ? `Модель изменила выбор технологии для ${changed}.` : 'На рассмотренных этапах выбор технологии совпал с правилами.'}</p>
      {review.cache_status==='hit'&&<p><b>Из кэша.</b> Использован проверенный ответ для этого процесса и модели.</p>}
      {review.cache_status==='shared'&&<p>Использован ответ на одновременно запущенный анализ этого процесса.</p>}
    </div></div>
    <ol>{rows.map((row,i)=>{const o=row.override;return <li key={o.step_id}>
      <span className="reviewNo">{i+1}</span><div><strong>{names.get(o.step_id)}</strong>
      <p className="decision">{localChoices.get(o.step_id)!==o.technology&&<>{technology[localChoices.get(o.step_id)??'none']} → </>}{technology[o.technology]}</p>
      <p>{o.rationale}</p><small>{sourceLabel(review,row)}</small></div></li>;})}</ol>
    <div className="reviewAction"><button className="primary" disabled={busy} onClick={onStrategies}>Сравнить три стратегии</button><button className="primary" disabled={busy} onClick={onApply}>{applied?'Посмотреть эффект':'Применить сбалансированный To-Be'}</button>
      <small>{applied?'Эти рекомендации уже включены в сценарий.':'Расчёт использует временные допущения предложений. Их можно отредактировать в To-Be.'}</small></div>
  </section>;
}
