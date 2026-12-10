"""Tagged feedback is closed and agrees with its bundle question."""
import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator
from lint_assessment.rules import submission as rules
from .test_alternative_feedback_semantics import case


class TaggedFeedbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads((Path(__file__).resolve().parents[3] / 'schemas/submission.schema.json').read_text())
        cls.validator = Draft202012Validator(cls.schema)

    def valid(self, feedback):
        schema = {'$schema': self.schema['$schema'], '$defs': self.schema['$defs'], '$ref': '#/$defs/feedback'}
        return Draft202012Validator(schema).is_valid(feedback)

    def base(self, kind):
        value = {'type': kind, 'released': False, 'points_awarded': None, 'max_points': '2',
                 'review_reason': 'Pending', 'include_reference_answer': False}
        if kind in ('short_answer', 'essay', 'alternative_set'):
            value['criteria'] = []
        return value

    def test_variants_and_cross_variant_fields(self):
        for kind, forbidden in [('single_choice', 'reference_answer'),
                                ('multiple_select', 'reference_answer'),
                                ('short_answer', 'correct'),
                                ('essay', 'correct'),
                                ('alternative_set', 'correct')]:
            with self.subTest(kind=kind):
                value = self.base(kind)
                self.assertTrue(self.valid(value))
                self.assertFalse(self.valid(dict(value, unknown=True)))
                self.assertFalse(self.valid(dict(value, **{forbidden: [] if forbidden == 'criteria' else True})))
        self.assertFalse(self.valid({k: v for k, v in self.base('choice').items() if k != 'type'}))
        self.assertFalse(self.valid(self.base('bogus')))

    def test_reviewed_written_and_group_criteria_must_be_empty(self):
        criterion = {'criterion_id': 'c', 'points_awarded': '1', 'evidence': '', 'justification': 'x'}
        for kind in ('short_answer', 'essay', 'alternative_set'):
            block = self.base(kind)
            del block['criteria']
            self.assertFalse(self.valid(block), kind)
            block['criteria'] = []
            self.assertTrue(self.valid(block), kind)
            block['criteria'] = [criterion]
            self.assertFalse(self.valid(block), kind)

    def test_schema_restricts_overall_feedback_to_written_questions(self):
        for kind in ('single_choice', 'multiple_select', 'alternative_set', 'short_answer', 'essay'):
            value = self.base(kind)
            value['overall_feedback'] = 'comment'
            self.assertEqual(self.valid(value), kind in ('short_answer', 'essay'), kind)

    def test_graded_choice_requires_verdict_fields_review_does_not(self):
        for kind in ('single_choice', 'multiple_select'):
            reviewed = self.base(kind)
            self.assertTrue(self.valid(reviewed))
            reviewed['criteria'] = []
            self.assertTrue(self.valid(reviewed))
            reviewed['criteria'] = [{'criterion_id': 'c'}]
            self.assertFalse(self.valid(reviewed))
            graded = self.base(kind)
            graded.update(points_awarded='1', review_reason=None, correct=True,
                          correct_option_ids=['a'], selected_option_ids=['a'])
            self.assertTrue(self.valid(graded))
            for field in ('correct', 'correct_option_ids', 'selected_option_ids'):
                bad = copy.deepcopy(graded); del bad[field]
                self.assertFalse(self.valid(bad), (kind, field))
            graded['criteria'] = []
            self.assertTrue(self.valid(graded))

    def test_review_state_and_criterion_closure(self):
        for kind in ('single_choice', 'multiple_select', 'short_answer', 'essay', 'alternative_set'):
            with self.subTest(kind=kind):
                value = self.base(kind)
                self.assertTrue(self.valid(value))
                value['points_awarded'], value['review_reason'] = '1', None
                if kind in ('single_choice', 'multiple_select'):
                    value.update(correct=True, correct_option_ids=['a'], selected_option_ids=['a'])
                self.assertTrue(self.valid(value))
                value['points_awarded'] = 1
                self.assertFalse(self.valid(value))
        criterion = {'criterion_id': 'c', 'points_awarded': '1', 'evidence': '', 'justification': 'ok'}
        for kind in ('short_answer', 'essay', 'alternative_set'):
            value = self.base(kind)
            value['points_awarded'], value['review_reason'] = '1', None
            value['criteria'] = [copy.deepcopy(criterion)]
            self.assertTrue(self.valid(value), kind)
            value['criteria'][0]['unknown'] = True
            self.assertFalse(self.valid(value), kind)

    def test_each_variant_accepts_only_its_own_fields(self):
        options = {'single_choice': {'correct_option_ids': ['a'], 'correct': True,
                                     'selected_option_ids': ['a'], 'explanation': 'x'},
                   'multiple_select': {'correct_option_ids': ['a'], 'correct': True,
                                       'selected_option_ids': ['a'], 'explanation': 'x'},
                   'short_answer': {'reference_answer': 'x', 'criteria': []},
                   'essay': {'reference_answer': 'x', 'criteria': []},
                   'alternative_set': {'alternatives': [], 'counted_alternative_ids': [],
                                       'ignored_alternative_ids': [], 'uncapped_awarded_points': '3'}}
        for kind, fields in options.items():
            with self.subTest(kind=kind):
                value = self.base(kind) | fields
                self.assertTrue(self.valid(value))
                for other in ('bogus', None):
                    bad = copy.deepcopy(value); bad['type'] = other
                    self.assertFalse(self.valid(bad))
                for forbidden in ({'alternatives': []} if kind != 'alternative_set' else {'reference_answer': 'x'}):
                    bad = copy.deepcopy(value)
                    bad[forbidden] = [] if forbidden == 'alternatives' else 'x'
                    self.assertFalse(self.valid(bad))

    def test_nested_leaf_is_closed_and_never_a_group(self):
        group = self.base('alternative_set')
        self.assertTrue(self.valid(group))  # Alternative details may be omitted.
        leaf = self.base('essay')
        group['alternatives'] = [{'question_id': 'a', 'feedback': leaf}]
        self.assertTrue(self.valid(group))
        leaf['type'] = 'alternative_set'
        self.assertFalse(self.valid(group))
        leaf['type'] = 'essay'
        leaf['extra'] = 1
        self.assertFalse(self.valid(group))

    def test_embedded_schema_matches_external(self):
        import re
        spec = (Path(__file__).resolve().parents[3] / 'specs/submission-format-spec.md').read_text()
        blocks = re.findall(r'```json\n(.*?)\n```', spec, re.S)
        schemas = [json.loads(block) for block in blocks if '"Assessment Submission v' in block]
        self.assertEqual(schemas, [self.schema])

    def test_real_fixture_types_and_mismatches_through_linter(self):
        from lint_assessment.document import Bundle
        from lint_assessment.lint import lint_submission
        from lint_assessment.spec import latest_spec, latest_submission_spec, load_schemas, read_text
        from .test_e2e import FIXTURES, DESIGN, load
        schemas = load_schemas(read_text(latest_spec(DESIGN)), read_text(latest_submission_spec(DESIGN)))
        seen = set()
        for folder in ('.', 'polphi', 'think'):
            directory = str(Path(FIXTURES) / folder)
            bundle = Bundle(load(directory, 'bundle.json'))
            document = load(directory, 'submission.json')
            self.assertFalse(lint_submission(bundle, document, schemas).errors)
            for index, entry in enumerate(document['responses']):
                kind = entry['feedback']['type']
                if kind in seen:
                    continue
                seen.add(kind)
                changed = copy.deepcopy(document)
                changed['responses'][index]['feedback']['type'] = 'single_choice' if kind != 'single_choice' else 'essay'
                diagnostics = lint_submission(bundle, changed, schemas).diagnostics
                self.assertTrue(any(d.rule == 'submission' and d.path == f'$.responses[{index}].feedback.type' for d in diagnostics), kind)
        self.assertEqual(seen, {'single_choice', 'short_answer', 'essay', 'alternative_set'})

    def test_nested_tag_mismatch_reaches_public_linter(self):
        from lint_assessment.document import Bundle
        from lint_assessment.lint import lint_submission
        from lint_assessment.spec import latest_spec, latest_submission_spec, load_schemas, read_text
        from .test_e2e import FIXTURES, DESIGN, load
        bundle = Bundle(load(FIXTURES, 'bundle.json'))
        document = load(FIXTURES, 'submission.json')
        group = document['responses'][0]['feedback']
        alternatives = bundle.raw['assessment']['sections'][0]['questions'][0]['alternatives']
        maxima = {alt['id']: alt['points'] for alt in alternatives}
        group['alternatives'] = []
        for score in group['criteria']:
            criterion = {k: v for k, v in score.items() if k != 'alternative_id'}
            group['alternatives'].append({'question_id': score['alternative_id'], 'feedback': {
                'type': 'short_answer', 'released': True,
                'points_awarded': score['points_awarded'], 'max_points': maxima[score['alternative_id']],
                'review_reason': None, 'include_reference_answer': False, 'criteria': [criterion]}})
        schemas = load_schemas(read_text(latest_spec(DESIGN)), read_text(latest_submission_spec(DESIGN)))
        self.assertFalse(lint_submission(bundle, document, schemas).errors)
        group['alternatives'][0]['feedback']['type'] = 'essay'
        diagnostics = lint_submission(bundle, document, schemas).diagnostics
        self.assertFalse(any(d.rule == 'schema' for d in diagnostics))
        self.assertTrue(any(d.path == '$.responses[0].feedback.alternatives[0].feedback.type' for d in diagnostics))

    def test_choice_tags_match_individual_question_types(self):
        from .test_submission import bundle, conforming
        for kind in ('single_choice', 'multiple_select'):
            with self.subTest(kind=kind):
                paper = bundle()
                paper.raw['assessment']['sections'][0]['questions'][0]['type'] = kind
                document = conforming()
                document['responses'][0]['feedback']['type'] = kind
                self.assertFalse(list(rules.feedback(paper, document)))
                document['responses'][0]['feedback']['type'] = 'multiple_select' if kind == 'single_choice' else 'single_choice'
                self.assertTrue(any(d.path == '$.responses[0].feedback.type' for d in rules.feedback(paper, document)))

    def test_overall_feedback_is_written_only(self):
        from .test_submission import bundle, conforming
        document = conforming()
        for index in (0, 2):
            document['responses'][index]['feedback']['overall_feedback'] = 'Not permitted here'
            self.assertTrue(any(d.path == f'$.responses[{index}].feedback.overall_feedback' for d in rules.feedback(bundle(), document)))
            del document['responses'][index]['feedback']['overall_feedback']
        document['responses'][1]['feedback']['overall_feedback'] = 'Permitted for written answers'
        self.assertFalse(list(rules.feedback(bundle(), document)))

    def test_semantic_mismatch_at_both_levels(self):
        bundle, submission, feedback = case()
        feedback['type'] = 'alternative_set'
        for member in feedback['alternatives']:
            member['feedback']['type'] = 'short_answer'
        self.assertFalse(list(rules.feedback(bundle, submission)))
        self.assertFalse(list(rules.alternative_feedback(bundle, submission)))
        feedback['type'] = 'essay'
        self.assertTrue(any(d.path.endswith('.feedback.type') for d in rules.feedback(bundle, submission)))
        feedback['type'] = 'alternative_set'
        feedback['alternatives'][0]['feedback']['type'] = 'essay'
        self.assertTrue(any(d.path.endswith('.feedback.type') for d in rules.alternative_feedback(bundle, submission)))
