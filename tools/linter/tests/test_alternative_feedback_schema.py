"""Alternative feedback is a closed array of identified, validated leaf records."""
import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


class AlternativeFeedbackSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[3] / 'schemas/submission.schema.json'
        cls.schema = json.loads(path.read_text())
        cls.validator = Draft202012Validator(cls.schema)

    def feedback(self):
        return {'type': 'short_answer', 'released': False, 'points_awarded': None, 'max_points': '2',
                'review_reason': 'Pending review', 'include_reference_answer': False, 'criteria': []}

    def document(self, alternatives):
        group = self.feedback()
        group['type'] = 'alternative_set'
        group['alternatives'] = alternatives
        return {'format_version': self.schema['properties']['format_version']['const'],
                'assessment_id': 'exam', 'submission_id': 'student-20261208T120000Z',
                'submitter': {'name': 'Student', 'username': 'student'}, 'attempt': 1,
                'submitted_at': '2026-12-08T12:00:00Z',
                'paper': {'commit': 'uncommitted', 'path': 'paper.json', 'sha256': 'a' * 64},
                'responses': [{'question_id': 'group', 'feedback': group}]}

    def test_identified_leaf_feedback_and_invalid_shapes(self):
        leaf = self.feedback()
        valid = [{'question_id': 'alternatives', 'feedback': leaf}]
        cases = [(valid, True), ({'alternatives': leaf}, False),
                 ([{'question_id': 'a', 'feedback': 'bad'}], False),
                 ([{'question_id': 'a', 'feedback': {}}], False),
                 ([{'question_id': 'a', 'feedback': leaf, 'extra': 1}], False),
                 ([{'question_id': 'a', 'feedback': dict(leaf, extra=True)}], False),
                 ([{'question_id': 'a', 'feedback': dict(leaf, alternatives=[])}], False),
                 ([{'question_id': 'a'}], False),
                 ([{'feedback': leaf}], False),
                 ([{'question_id': 'bad id', 'feedback': leaf}], False)]
        for alternatives, expected in cases:
            with self.subTest(alternatives=alternatives):
                errors = list(self.validator.iter_errors(self.document(copy.deepcopy(alternatives))))
                self.assertEqual(not errors, expected, [e.message for e in errors])
