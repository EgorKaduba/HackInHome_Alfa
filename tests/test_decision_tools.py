import io
import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app import app
from backend import assistant, llm
from backend.model import DATA, read_json, empty, compare
from backend.strategies import generate_from_reviews, local_reviews
from backend.analysis import analyze


class DecisionToolsTest(unittest.TestCase):
    def setUp(self):
        self.process=read_json(next((DATA/'processes').glob('*P001*.json')))
        self.variants=generate_from_reviews(self.process,local_reviews(analyze(self.process)),empty(self.process))
        self.scenario=self.variants[1]
        self.client=TestClient(app)

    def test_decision_routes_and_build_match(self):
        from backend.app import BUILD
        from launcher import BUILD as launcher_build
        cfg=self.client.get('/api/config').json()
        self.assertEqual(cfg['build'], BUILD)
        self.assertEqual(launcher_build, BUILD)
        self.assertEqual(cfg['features'], {'chat':True,'roadmap':True})
        paths=self.client.get('/openapi.json').json()['paths']
        for path in ('/api/assistant/chat','/api/assistant/roadmap'):
            self.assertIn('post',paths[path])
        self.assertEqual(self.client.get('/').headers.get('cache-control'),'no-store')

    def test_chat_context_is_recomputed_and_includes_alternatives(self):
        captured=[]
        def mock(messages,schema=None):
            captured.extend(messages)
            return 'Контрольный ответ.'
        finance={'investment':'100','monthly':'20','realization':'50'}
        with patch.object(assistant,'provider',mock):
            r=self.client.post('/api/assistant/chat',json={'process':self.process,'scenario':self.scenario,'question':'Какие узкие места?',
                'alternatives':[{'scenario':v,'finance':finance} for v in self.variants], 'finance':finance,'history':[{'role':'user','content':'Уточните'}]})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['answer'],'Контрольный ответ.')
        ctx=json.loads(captured[1]['content'].split(': ',1)[1])
        self.assertEqual(ctx['current']['kpi_after'],compare(self.process,self.scenario)['after'])
        self.assertEqual(len(ctx['alternatives']),4)
        self.assertEqual(ctx['current']['finance_hypotheses']['monthly_expense'],20)
        self.assertEqual(captured[-2]['content'],'Уточните')

    def test_chat_plain_text_even_if_model_returns_markdown(self):
        raw = "**Главное узкое место**\n\n- **s5**: 120 мин (49%).\n\n| Стратегия | ROI |\n|---|---:|\n| **Сбалансированная** | 220% |\n| Максимальная | 255% |\n\n### Формула\n10 * 2 = 20"
        with patch.object(assistant, 'provider', return_value=raw) as provider:
            r=self.client.post('/api/assistant/chat',json={'process':self.process,'scenario':self.scenario,'question':'Какая стратегия?'})
        self.assertEqual(r.status_code,200,r.text)
        answer=r.json()['answer']
        self.assertIn('Главное узкое место',answer)
        self.assertIn('• s5: 120 мин (49%).',answer)
        self.assertIn('• Стратегия: Сбалансированная; ROI: 220%',answer)
        self.assertIn('• Стратегия: Максимальная; ROI: 255%',answer)
        self.assertNotIn('**',answer)
        self.assertNotIn('|',answer)
        self.assertNotIn('###',answer)
        self.assertIn('10 * 2 = 20',answer)
        self.assertIn('Не используй Markdown',provider.call_args.args[0][0]['content'])

    def test_plain_chat_preserves_unformatted_content(self):
        raw='Этап s_1: 15 мин.\n\n1. Проверить API.\n2. Согласовать изменения.'
        self.assertEqual(assistant.plain_chat_text(raw),raw)

    def test_chat_offline_is_labelled(self):
        with patch.object(assistant,'provider',side_effect=TimeoutError):
            r=self.client.post('/api/assistant/chat',json={'process':self.process,'scenario':self.scenario,'question':'Почему?'})
        self.assertEqual(r.status_code,200)
        self.assertIn('не ответ ИИ',r.json()['source'])
        self.assertIn('313',r.json()['answer'])

    def test_chat_invalid_scenario_does_not_call_provider(self):
        bad={**self.scenario,'process_id':'wrong'}
        with patch.object(assistant,'provider') as provider:
            r=self.client.post('/api/assistant/chat',json={'process':self.process,'scenario':bad,'question':'?'})
        self.assertEqual(r.status_code,422)
        provider.assert_not_called()

    def test_roadmap_hours_and_dependencies(self):
        p=assistant.roadmap_base(self.process,self.scenario,40)
        self.assertGreater(len(p['tasks']),2)
        self.assertEqual(sum(t['hours'] for t in p['tasks']),p['total_hours'])
        self.assertAlmostEqual(p['weeks'],p['total_hours']/40,places=2)
        for a,b in zip(p['tasks'],p['tasks'][1:]):
            self.assertEqual(b['depends_on'],[a['id']]);self.assertEqual(a['end_week'],b['start_week'])
        self.assertEqual(assistant.roadmap_base(self.process,self.scenario,20)['weeks'],round(p['total_hours']/20,2))

    def test_roadmap_no_change_skips_provider(self):
        with patch.object(assistant,'provider') as provider:
            p=assistant.roadmap({'process':self.process,'scenario':empty(self.process),'use_llm':True})
        self.assertEqual(p['tasks'],[]);self.assertEqual(p['weeks'],0);provider.assert_not_called()

    def test_roadmap_uses_provider_without_changing_schedule(self):
        base=assistant.roadmap_base(self.process,self.scenario,40)
        raw=json.dumps({'details':[{'id':t['id'],'risk':'Проверить предпосылки','pilot_check':'Проверка на синтетических данных'} for t in base['tasks']]})
        with patch.object(assistant,'provider',return_value=raw) as provider:
            r=self.client.post('/api/assistant/roadmap',json={'process':self.process,'scenario':self.scenario,'capacity':40,'use_llm':True})
        self.assertEqual(r.status_code,200,r.text);provider.assert_called_once()
        p=r.json();self.assertTrue(p['source'].startswith('LLM'))
        for a,b in zip(base['tasks'],p['tasks']):
            self.assertEqual(a,{k:b[k] for k in a});self.assertTrue(b['risk'])

    def test_roadmap_invalid_enrichment_falls_back(self):
        with patch.object(assistant,'provider',return_value='{"details":[]}'):
            p=assistant.roadmap({'process':self.process,'scenario':self.scenario,'use_llm':True})
        self.assertTrue(p['tasks']);self.assertIn('ИИ-уточнения не получены',p['note'])

    def test_roadmap_invalid_capacity(self):
        r=self.client.post('/api/assistant/roadmap',json={'process':self.process,'scenario':self.scenario,'capacity':0})
        self.assertEqual(r.status_code,422)

    def test_provider_reuses_groq_transport_and_schema(self):
        captured=[]
        def mock(request,timeout):
            captured.append((request,timeout))
            return io.BytesIO(b'{"choices":[{"finish_reason":"stop","message":{"content":"ok"}}]}')
        with patch.object(llm,'config',return_value=(llm.GROQ_BASE,llm.GROQ_MODEL)),patch.object(llm,'configured',return_value=True),patch.object(llm,'api_key',return_value='synthetic-key'),patch.object(llm,'urlopen',side_effect=mock):
            self.assertEqual(assistant.provider([{'role':'user','content':'hello'}],{'type':'object'}),'ok')
        req,t=captured[0];self.assertEqual(req.full_url,llm.GROQ_BASE+'/chat/completions');self.assertEqual(t,9)
        body=json.loads(req.data);self.assertEqual(body['response_format']['json_schema']['strict'],True);self.assertEqual(body['reasoning_effort'],'low')

if __name__=='__main__':unittest.main()
