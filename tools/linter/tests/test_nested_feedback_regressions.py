"""Regression tests for nested alternative feedback validation."""
import unittest

from lint_assessment.rules import submission as rules
from .test_alternative_feedback_semantics import case


def valid_case():
    bundle, submission, feedback = case()
    for item in feedback['alternatives']:
        item['feedback']['criteria'][0]['criterion_id'] = item['question_id'] + '_c1'
    return bundle, submission, feedback


class NestedFeedbackEndToEndTests(unittest.TestCase):
    def test_nested_feedback_mutations_rejected_by_linter(self):
        import copy
        from lint_assessment.document import Bundle
        from lint_assessment.lint import lint_submission
        from .test_e2e import FIXTURES, DESIGN, load
        from lint_assessment.spec import latest_spec, latest_submission_spec, load_schemas, read_text

        bundle = Bundle(load(FIXTURES, 'bundle.json'))
        submission = load(FIXTURES, 'submission.json')
        feedback = submission['responses'][0]['feedback']
        feedback['alternatives'] = []
        maxima = {alt['id']: alt['points'] for alt in bundle.raw['assessment']['sections'][0]['questions'][0]['alternatives']}
        for score in feedback['criteria']:
            criterion = {k: v for k, v in score.items() if k != 'alternative_id'}
            feedback['alternatives'].append({'question_id': score['alternative_id'], 'feedback': {
                'type': 'short_answer', 'released': True, 'points_awarded': score['points_awarded'], 'max_points': maxima[score['alternative_id']],
                'review_reason': None, 'include_reference_answer': False, 'criteria': [criterion]}})
        schemas = load_schemas(read_text(latest_spec(DESIGN)), read_text(latest_submission_spec(DESIGN)))
        self.assertEqual([d.message for d in lint_submission(bundle, submission, schemas).diagnostics], [])
        for change in ('criterion', 'review', 'partition', 'outer'):
            with self.subTest(change=change):
                altered = copy.deepcopy(submission)
                f = altered['responses'][0]['feedback']
                if change == 'criterion':
                    f['alternatives'][0]['feedback']['criteria'][0]['criterion_id'] = 'invented'
                elif change == 'review':
                    f['alternatives'][0]['feedback'].update(points_awarded=None, review_reason='review', criteria=[])
                elif change == 'partition':
                    del f['alternatives']
                    f['counted_alternative_ids'] = f['counted_alternative_ids'][1:]
                else:
                    f['criteria'][0]['points_awarded'] = '0'
                diagnostics = lint_submission(bundle, altered, schemas).diagnostics
                self.assertTrue(any(d.severity == 'error' and d.rule != 'schema' for d in diagnostics))


class NestedFeedbackRegressionTests(unittest.TestCase):
    def test_rejects_invented_nested_criterion(self):
        bundle, submission, feedback = valid_case()
        feedback['alternatives'][0]['feedback']['criteria'][0]['criterion_id'] = 'invented'
        diagnostics = list(rules.alternative_feedback(bundle, submission))
        self.assertTrue(any('criterion' in d.message for d in diagnostics))

    def test_nested_criterion_order_and_weight(self):
        bundle, submission, feedback = valid_case()
        key = bundle.raw['answer_key']['qg_a1']['criteria']
        key[0]['points'] = '1/2'
        key.append({'id': 'second', 'description': 'd', 'points': '3/2'})
        criteria = feedback['alternatives'][0]['feedback']['criteria']
        criteria.append({'criterion_id': 'second', 'points_awarded': '0', 'evidence': '', 'justification': 'reason'})
        criteria.reverse()
        diagnostics = list(rules.alternative_feedback(bundle, submission))
        self.assertTrue(any('order' in d.message for d in diagnostics))
        self.assertTrue(any('weight' in d.message for d in diagnostics))

    def test_null_counted_leaf_rejects_numeric_group(self):
        bundle, submission, feedback = valid_case()
        leaf = feedback['alternatives'][0]['feedback']
        leaf.update(points_awarded=None, review_reason='review', criteria=[])
        diagnostics = list(rules.alternative_feedback(bundle, submission))
        self.assertTrue(any('review' in d.message for d in diagnostics))

    def test_partition_checked_without_nested_feedback(self):
        bundle, submission, feedback = valid_case()
        del feedback['alternatives']
        feedback['counted_alternative_ids'] = ['qg_a2']
        diagnostics = list(rules.alternative_feedback(bundle, submission))
        self.assertTrue(any('partition' in d.message for d in diagnostics))

    def test_outer_criteria_arithmetic_checked_with_nested_feedback(self):
        from fractions import Fraction
        from lint_assessment.projection import result
        from lint_assessment.rules import report
        bundle, submission, feedback = valid_case()
        feedback['criteria'] = [{'alternative_id': 'qg_a1', 'criterion_id': 'qg_a1_c1', 'points_awarded': '1'}]
        projected = result(submission['responses'][0])
        diagnostics = list(report._result_arithmetic(bundle, {}, next(bundle.questions()), projected, '$', Fraction(3)))
        self.assertTrue(any('awards' in d.message for d in diagnostics))
