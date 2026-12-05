import unittest
from copy import deepcopy
from backend.analysis import analyze
from backend.model import DATA, compare, empty, read_json
from backend.strategies import generate, evaluate_all
from backend.app import strategies, strategies_evaluate
from fastapi import HTTPException


class Strategies(unittest.TestCase):
    def setUp(self):
        self.p = read_json(DATA / 'processes/P001.json')
        self.recs = [r['override'] for r in analyze(self.p)]
        self.current = empty(self.p)

    def generate(self, p=None, current=None, recs=None):
        p = self.p if p is None else p
        return generate(p, self.recs if recs is None else recs, empty(p) if current is None else current)

    def test_four_valid_strategies_and_topology(self):
        results = self.generate()
        self.assertEqual([s['scenario_id'] for s in results], ['conservative','balanced','maximum','custom'])
        baseline = compare(self.p, self.current)
        for s in results:
            r = compare(self.p,s)
            self.assertEqual(r['edges'],baseline['edges'])
            self.assertEqual([x['step_id'] for x in r['steps']], [x['step_id'] for x in self.p['steps']])

    def test_conservative_only_simple_tech_and_no_queue_reduction(self):
        s = self.generate()[0]
        self.assertTrue(all(o['technology'] in ('none','manual','rules_api','template_automation') for o in s['step_overrides']))
        r = compare(self.p,s)
        self.assertEqual(r['before']['waiting_minutes'],r['after']['waiting_minutes'])
        self.assertGreater(r['delta']['active_minutes'],0)

    def test_balanced_matches_recommendations(self):
        self.assertEqual(self.generate()[1]['step_overrides'],self.recs)

    def test_local_maximum_does_not_invent_improvements(self):
        variants = self.generate()
        b,m = (compare(self.p,s) for s in variants[1:3])
        self.assertAlmostEqual(m['delta']['active_minutes'],b['delta']['active_minutes'])
        self.assertAlmostEqual(m['delta']['waiting_minutes'],b['delta']['waiting_minutes'])
        self.assertEqual([o['technology'] for o in variants[1]['step_overrides']], [o['technology'] for o in variants[2]['step_overrides']])

    def test_optimized_process_has_no_forced_improvement(self):
        p = read_json(DATA/'processes/P003.json')
        for s in self.generate(p,recs=[r['override'] for r in analyze(p)]):
            self.assertEqual(compare(p,s)['delta']['cycle_minutes'],0)

    def test_manual_policy_and_human_control_preserved(self):
        for s in self.generate():
            result = compare(self.p,s)
            by_id = {o['step_id']:o for o in s['step_overrides']}
            for old,new in zip(self.p['steps'],result['steps']):
                o = by_id.get(old['step_id'],{})
                if old['automation_policy']=='manual_only':
                    self.assertEqual(old['processing_min'],new['processing_min'])
                    self.assertIn(o.get('technology','none'),('none','manual'))
                if old['automation_policy']=='human_review' and o.get('technology','none') not in ('none','manual'):
                    self.assertTrue(o['human_control'].strip())

    def test_invalid_recommendation_is_rejected(self):
        recs = deepcopy(self.recs)
        manual = next(s for s in self.p['steps'] if s['automation_policy']=='manual_only')
        next(o for o in recs if o['step_id']==manual['step_id'])['technology']='rules_api'
        with self.assertRaises(HTTPException):
            strategies({'process':self.p,'current':self.current,'recommended':recs})

    def test_common_context_and_user_scenario(self):
        user = read_json(DATA/'scenario_P001_to_be.json')
        variants = self.generate(current=user)
        self.assertEqual(variants[-1]['step_overrides'],user['step_overrides'])
        result = evaluate_all(self.p,variants,{'monthly_volume':2000,'hourly_cost_rub':1500})
        self.assertTrue(all(r['result']['context']=={'monthly_volume':2000,'hourly_cost_rub':1500} for r in result))
        self.assertAlmostEqual(result[-1]['result']['delta']['monthly_labor_cost_rub'],1300000)
        self.assertEqual(result[-1]['result']['after']['cycle_minutes'],248)

    def test_duplicate_slot_rejected(self):
        v = self.generate()[0]
        with self.assertRaises(HTTPException):
            strategies_evaluate({'process':self.p,'scenarios':[v,v],'context':{'monthly_volume':1000,'hourly_cost_rub':1200}})

    def test_generation_is_deterministic_and_does_not_mutate_inputs(self):
        before=deepcopy((self.p,self.recs,self.current))
        self.assertEqual(self.generate(),self.generate())
        self.assertEqual((self.p,self.recs,self.current),before)

    def test_no_assumption_is_not_invented_for_new_technology(self):
        recs=deepcopy(self.recs)
        o=next(x for x in recs if x['technology']=='rules_api')
        o['technology']='classic_ml'
        o.pop('processing_factor',None);o.pop('processing_assumption',None)
        for s in self.generate(recs=recs)[1:3]:
            change=next(x for x in s['step_overrides'] if x['step_id']==o['step_id'])
            self.assertNotIn('processing_factor',change)
            self.assertNotIn('processing_min',change)

if __name__ == '__main__':
    unittest.main()
