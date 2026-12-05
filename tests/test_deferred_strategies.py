import unittest
from unittest.mock import patch
from backend.app import analysis
from backend.model import DATA, read_json

class DeferredStrategies(unittest.TestCase):
    def test_import_does_not_generate_strategies(self):
        p=read_json(sorted((DATA/'processes').glob('*.json'))[0])
        with patch('backend.app.generate_from_reviews') as generate:
            r=analysis({'process':p,'prepare_strategies':False})
            generate.assert_not_called()
        self.assertEqual(r['strategies'],[])
        self.assertEqual(r['strategy_reviews'],{})
        self.assertEqual(r['result']['before']['cycle_minutes'],313)
        self.assertEqual(len(r['recommendations']),6)

    def test_explicit_local_analysis_generates_strategies(self):
        p=read_json(sorted((DATA/'processes').glob('*.json'))[0])
        r=analysis({'process':p})
        self.assertEqual(len(r['strategies']),4)
