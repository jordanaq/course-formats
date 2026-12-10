"""Nested feedback participates in group integrity and arithmetic."""
import unittest

from lint_assessment.document import Bundle
from lint_assessment.rules import submission as rules
from . import support


def case():
    group = support.group(points='4', choose_n=2, alternatives=('2', '2'))
    bundle = Bundle(support.bundle([group], support.key_for(('qg_a1', 'qg_a2'))))
    def leaf(award):
        return {'type': 'short_answer', 'released': False, 'points_awarded': award, 'max_points': '2',
                'review_reason': None, 'include_reference_answer': False,
                'criteria': [{'criterion_id': 'c', 'points_awarded': award,
                              'evidence': '', 'justification': 'reason'}]}
    feedback = {'type': 'alternative_set', 'released': False, 'points_awarded': '3', 'max_points': '4',
                'review_reason': None, 'include_reference_answer': False,
                'counted_alternative_ids': ['qg_a1', 'qg_a2'],
                'ignored_alternative_ids': [],
                'alternatives': [{'question_id': 'qg_a1', 'feedback': leaf('1')},
                                 {'question_id': 'qg_a2', 'feedback': leaf('2')}]}
    entry = {'question_id': 'qg', 'feedback': feedback, 'response': {
        'type': 'alternative_set', 'alternatives': [
            {'question_id': 'qg_a1', 'response': {'type': 'short_answer', 'text': 'x'}},
            {'question_id': 'qg_a2', 'response': {'type': 'short_answer', 'text': 'y'}}]}}
    for item in feedback['alternatives']:
        item['feedback']['criteria'][0]['criterion_id'] = item['question_id'] + '_c1'
    return bundle, {'responses': [entry]}, feedback


class AlternativeFeedbackSemanticTests(unittest.TestCase):
    def test_group_awards_use_nested_feedback(self):
        bundle, submission, feedback = case()
        self.assertEqual(list(rules.alternative_feedback(bundle, submission)), [])
        feedback['points_awarded'] = '4'
        self.assertTrue(list(rules.alternative_feedback(bundle, submission)))

    def test_duplicate_unknown_and_missing_feedback_ids(self):
        for change in ('duplicate', 'unknown', 'missing'):
            bundle, submission, feedback = case()
            if change == 'duplicate':
                feedback['alternatives'][1]['question_id'] = 'qg_a1'
            elif change == 'unknown':
                feedback['alternatives'][1]['question_id'] = 'other'
            else:
                feedback['alternatives'].pop()
            with self.subTest(change=change):
                self.assertTrue(list(rules.alternative_feedback(bundle, submission)))

    def test_partition_rejects_counting_unanswered_alternative(self):
        bundle, submission, _ = case()
        submission['responses'][0]['response']['alternatives'][1]['response']['text'] = ''
        self.assertTrue(list(rules.alternative_feedback(bundle, submission)))

    def test_choice_alternative_award_is_recomputed(self):
        bundle, submission, feedback = case()
        question = bundle.raw['assessment']['sections'][0]['questions'][0]['alternatives'][0]
        question['type'] = 'single_choice'
        question['options'] = [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}]
        bundle.raw['answer_key']['qg_a1'] = {'method': 'choice', 'correct_option_ids': ['a']}
        submission['responses'][0]['response']['alternatives'][0]['response'] = {
            'type': 'single_choice', 'selected_option_id': 'b'}
        feedback['alternatives'][0]['feedback'].pop('criteria')
        feedback['alternatives'][0]['feedback']['type'] = 'single_choice'
        self.assertTrue(list(rules.alternative_feedback(bundle, submission)))

    def test_wrong_leaf_max_and_criterion_sum(self):
        for field, value in [('max_points', '3'), ('points_awarded', '2')]:
            bundle, submission, feedback = case()
            feedback['alternatives'][0]['feedback'][field] = value
            with self.subTest(field=field):
                self.assertTrue(list(rules.alternative_feedback(bundle, submission)))
