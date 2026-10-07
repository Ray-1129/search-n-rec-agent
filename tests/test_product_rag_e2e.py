import unittest

from evaluation.product_rag_e2e import choose_sources, validate_answer, validate_grade


class ProductRagE2ETests(unittest.TestCase):
    def test_budget_stops_without_skipping(self):
        r = {'candidates': [{'tokens': 700}, {'tokens': 400}, {'tokens': 10}]}
        self.assertEqual(choose_sources(r), [{'tokens': 700}])
        self.assertEqual(len(choose_sources({'candidates': [{'tokens': 10}] * 8})), 4)

    def test_exact_quote_does_not_allow_other_source(self):
        raw = {'status': 'answered', 'claims': [{'text': 'steel', 'citations': [{'source_id': 'E2', 'quote': 'steel'}]}]}
        with self.assertRaises(ValueError):
            validate_answer(raw, [{'source_id': 'E1', 'text': 'steel'}])

    def test_answerable_refusal_never_passes(self):
        q = {'required_points': ['steel'], 'expected_behavior': 'answer'}
        g = {'point_checks': [{'point': 'steel', 'covered': True}], 'claim_checks': [],
             'behavior_correct': True, 'forbidden_inference': False}
        result = validate_grade(g, q, {'status': 'insufficient_evidence', 'claims': []})
        self.assertFalse(result['correct_complete'])
        self.assertEqual(result['human_review_status'], 'pending')

    def test_partial_answer_and_unsupported_claim_fail(self):
        q = {'required_points': ['steel', 'price'], 'expected_behavior': 'answer'}
        g = {'point_checks': [{'point': 'steel', 'covered': True}, {'point': 'price', 'covered': False}],
             'claim_checks': [{'index': 0, 'supported': True}], 'behavior_correct': True, 'forbidden_inference': False}
        answer = {'status': 'answered', 'claims': [{}]}
        self.assertFalse(validate_grade(g, q, answer)['correct_complete'])
        g['point_checks'][1]['covered'] = True
        g['claim_checks'][0]['supported'] = False
        self.assertFalse(validate_grade(g, q, answer)['correct_complete'])

    def test_judge_missing_points_or_bad_types_rejected(self):
        q = {'required_points': ['steel'], 'expected_behavior': 'answer'}
        g = {'point_checks': [], 'claim_checks': [], 'behavior_correct': True, 'forbidden_inference': False}
        with self.assertRaises(ValueError):
            validate_grade(g, q, {'status': 'insufficient_evidence', 'claims': []})
        g['point_checks'] = [{'point': 'steel', 'covered': 'true'}]
        with self.assertRaises(ValueError):
            validate_grade(g, q, {'status': 'insufficient_evidence', 'claims': []})


if __name__ == '__main__':
    unittest.main()
