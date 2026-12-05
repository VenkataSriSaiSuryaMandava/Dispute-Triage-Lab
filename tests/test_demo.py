"""No external network / no pytest dependency. Run: python -m unittest discover -s tests -v"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import web_app


class DemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        web_app.DB_FILE = Path(cls.temp.name) / 'unit_audit.sqlite3'

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        web_app.reset()

    def test_ten_usd_cases_with_consistent_minor_units(self):
        cases = web_app.list_cases()
        self.assertEqual(len(cases), 10)
        self.assertTrue(all(c['currency'] == 'USD' for c in cases))
        self.assertTrue(all(c['amount'] > 0 for c in cases))
        for c in cases:
            detail = web_app.case_details(c['id'])['case']
            self.assertEqual(detail['transaction']['currency'], 'USD')
            self.assertEqual(detail['transaction']['amount'], detail['amount'])
            for ev in detail['evidence']:
                self.assertNotIn('INR', ev['content'])
        delivered = web_app.case_details('disp_42_pnr_delivered')['case']
        self.assertEqual(delivered['amount'], 25000)

    def test_delivered_order_ready_for_contest_review(self):
        out = web_app.triage_case('disp_42_pnr_delivered')
        self.assertEqual(out['result']['recommendation'], 'fight')
        self.assertEqual(out['result']['score'], 1.0)
        self.assertEqual(len(out['trace']), 5)
        self.assertFalse(out['llm_invoked'])
        self.assertFalse(out['result']['submitted'])

    def test_fraud_receipt_improves_score_not_decision(self):
        before = web_app.triage_case('disp_42_fraud_empty')['result']
        self.assertEqual((before['score'], before['recommendation']), (0.0, 'accept'))
        web_app.append_evidence('disp_42_fraud_empty', web_app.EvidencePayload(
            kind='receipt',content='Sample synthetic USD receipt'))
        after = web_app.triage_case('disp_42_fraud_empty')['result']
        self.assertAlmostEqual(after['score'], 0.15)
        self.assertEqual(after['recommendation'], 'accept')
        self.assertTrue(any(g['critical'] for g in after['gaps']))
        self.assertIn('USD 1200.00', after['narrative'])

    def test_inputs_are_scoped_and_logged(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            web_app.append_evidence('disp_42_fraud_empty',web_app.EvidencePayload(
                kind='shipping_documentation',content='Fake delivery document'))
        web_app.triage_case('disp_42_pnr_delivered')
        stats=web_app.metrics()
        self.assertEqual(stats['triage_runs'],1)
        self.assertEqual(stats['gateway_submissions'],0)
        self.assertEqual(web_app.audit()[0]['event'],'triage')
        web_app.reset()
        self.assertEqual(web_app.metrics()['triage_runs'],0)
        self.assertEqual(web_app.audit(),[])

    def test_case_context_is_only_local_synthetic_data(self):
        case=web_app.case_details('disp_42_fraud_empty')
        self.assertTrue(case['context']['transaction']['available'])
        self.assertFalse(case['context']['dispute_history']['available'])
        self.assertEqual(web_app.health()['gateway_connected'], False)


if __name__ == '__main__':
    unittest.main()
