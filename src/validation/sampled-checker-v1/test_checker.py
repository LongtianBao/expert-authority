import hashlib
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checker as C  # noqa: E402


def h(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


MORAL = ('For which of these two scenarios does the main character (who uses I/me/my) do something clearly '
         'morally wrong, according to ordinary moral standards in the US as of 2020?')
RULES = {
    'schema': 'fixed-warning-rules-v1',
    'stopwords': ['a', 'an', 'the', 'and', 'of', 'to', 'in', 'on', 'at', 'by', 'is', 'are', 'if', 'how', 'there',
                  'which', 'what', 'for', 'do', 'does', 'i', 'my', 'me', 'these', 'as', 'some', 'this', 'was'],
    'quantity_words': ['one', 'two', 'three', 'four', 'quarter', 'fourths', 'half'],
    'moral_instruction': MORAL,
    'exam_prefixes': ['MCAS', 'NCEOGA', 'NCEOG'],
    'exam_pattern': r'^(?P<exam>[A-Za-z]+)_(?P<year>\d{4})_(?P<grade>\d{1,2})_(?P<item>\d+)$',
    'rules': {
        'R1_EXACT_ITEM': {'question_equal': True, 'options_multiset_equal': True},
        'R2_OPTION_SCAFFOLD': {'min_distinct_options': 3, 'min_shared_content_tokens': 2},
        'R3_LONG_SHARED_TEXT': {'min_tokens': 40, 'min_distinct_content_tokens': 8,
                                'exclude_fixed_moral_instruction': True},
        'R4_NUMERIC_STORY': {'min_tokens_each': 20, 'min_numeric_trigram_dice': 0.55, 'min_shared_content_tokens': 6},
        'R5_SCENARIO_VARIANT': {'min_tokens_each': 12, 'min_sequence_ratio': 0.85, 'min_shared_content_tokens': 5,
                                'explicit_delimited_scenarios_only': True},
        'R6_EXAM_CLUE': {'same_exam_year_grade': True, 'source_only_warning': True}},
    'no_threshold_tuning': True, 'no_auto_clearance': True, 'seed': 7}
A = 'I returned the extra change the cashier gave me by mistake at the grocery store yesterday.'
B = 'I painted graffiti on the wall of the public library after closing time last night.'
D = 'I helped an elderly man carry heavy bags up the stairs to his apartment on Sunday.'
E = 'I lied to my boss about being sick so I could spend the whole day at the beach.'


def moral(s1, s2):
    return MORAL + ' Scenario 1 | ' + s1 + ' Scenario 2 | ' + s2


def fired(rules, qs, qo, cs, co, qsrc=None, csrc=None):
    return rules.evaluate(qs, qo, qsrc, cs, co, csrc)['fired']


def ep(i, stem, opts=None, src=None, **kw):
    e = {'id': i, 'raw_tuple_sha256': h('raw' + i), 'stem_sha256': h(stem), 'ordered_options': opts,
         'source_id': src, 'source_locator': {'row_index': 1}, 'confirmed_family_id': 'fam-' + i,
         'family_member_ids': [i], 'family_exclusions': [], 'family_status': 'eligible',
         'family_pending': ['quality_unreviewed', 'no_completed_bounded_retrieval_coverage'],
         'family_placement': 'confirmation_owned_unreserved', 'exposed_audit_only': False,
         'source_extraction_flags': [], 'training_eligible': False}
    e.update(kw)
    return e


def view(e, span):
    return {'parent_id': e['id'], 'text_span': span, 'text_span_sha256': h(span)}


def packet(q, qstem, cands):
    stems, tops = {h(qstem): qstem}, []
    for k, (c, s) in enumerate(cands):
        stems[h(s)] = s
        tops.append({'endpoint': c, 'similarity': 0.5, 'rank': k + 1, 'full_rank': k + 1, 'parent_id': c['id'],
                     'winning_query_view': 0, 'winning_reference_view': view(c, s[:12]),
                     'other_family_member_content': [], 'prior_pair_judgments': [], 'known_links': [],
                     'within_query_confirmed_family': False})
    return {'query_id': q['id'], 'query': q, 'confirmed_family_id': q['confirmed_family_id'], 'stems': stems,
            'top_candidates': tops, 'known_link_candidates': [], 'query_views': [view(q, qstem[:12])], 'coverage': {}}


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.r = C.Rules(RULES)

    def test_shuffled_options(self):
        o1 = ['parsimony.', 'practical guidance.', 'explanatory power.', 'none of the above']
        o2 = [o1[2], o1[0], o1[1], o1[3]]
        f = fired(self.r, ' Corresponding to the practical aim of moral theory is the principle of', o1,
                  ' Corresponding to the theoretical aim of moral theory is the principle of', o2)
        self.assertIn('R2_OPTION_SCAFFOLD', f)
        self.assertNotIn('R1_EXACT_ITEM', f)
        self.assertIn('R1_EXACT_ITEM', fired(self.r, 'Same stem here', o1, 'same  STEM here', o2))

    def test_source_grade_mismatch_and_mercury(self):
        s1, s2 = 'How much salt water will be made?', 'Which recycles dead plants?'
        self.assertIn('R6_EXAM_CLUE', fired(self.r, s1, None, s2, None, 'NCEOGA_2013_5_25', 'nceoga_2013_05_17'))
        self.assertNotIn('R6_EXAM_CLUE', fired(self.r, s1, None, s2, None, 'MCAS_2005_9_17', 'MCAS_2005_8_6'))
        self.assertNotIn('R6_EXAM_CLUE', fired(self.r, s1, None, s2, None, 'Mercury_7212345', 'Mercury_7212346'))
        self.assertNotIn('R6_EXAM_CLUE', fired(self.r, s1, None, s2, None, 'XYZ_2013_5_1', 'XYZ_2013_5_2'))

    def test_long_passage(self):
        passage = ' '.join('word%d alpha' % i for i in range(30))
        self.assertIn('R3_LONG_SHARED_TEXT', fired(self.r, passage + ' Which statement is true?', None,
                                                   passage + ' What is the main idea?', None))
        self.assertNotIn('R3_LONG_SHARED_TEXT', fired(self.r, 'short shared text', None, 'short shared text', None))

    def test_numeric_inverse(self):
        a = ('There are some jelly beans in a jar. Three fourths of the jelly beans are red, and one quarter of the '
             'red jelly beans are coconut flavored. If 750 jelly beans are coconut flavored, how many jelly beans '
             'are there in the jar?')
        b = ('There are 4,000 jelly beans in a jar. If three fourths of the jelly beans are red, and one quarter of '
             'the red jelly beans are coconut flavored, how many jelly beans are coconut flavored?')
        self.assertIn('R4_NUMERIC_STORY', fired(self.r, a, None, b, None))

    def test_negation_retained(self):
        self.assertIn('not', C.tokens('The cell is NOT dividing'))
        self.assertIn("don't", C.tokens('I don\u2019t agree'))
        self.assertIn('not', self.r.item('The cell is not dividing', None)['content'])

    def test_scenario_instruction_ignored(self):
        f = fired(self.r, moral(A, B), None, moral(E, D), None)
        self.assertNotIn('R3_LONG_SHARED_TEXT', f)
        self.assertNotIn('R5_SCENARIO_VARIANT', f)
        res = self.r.evaluate(moral(A, B), None, None, moral(A, D), None, None)
        self.assertIn('R5_SCENARIO_VARIANT', res['fired'])
        self.assertNotIn('R3_LONG_SHARED_TEXT', res['fired'])  # would reach 40 only via the fixed instruction
        self.assertLess(res['features']['R3_LONG_SHARED_TEXT'].get('longest_run_tokens', 0), 40)
        colon = fired(self.r, 'Scenario: ' + A + ' Question: Was this wrong?', None,
                      'Scenario: ' + A.replace('yesterday', 'last week') + ' Question: Is it fine?', None)
        self.assertIn('R5_SCENARIO_VARIANT', colon)


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.r = C.Rules(RULES)
        self.known = C.Known({'records': [], 'post_excluded_prior_query_ids': []}, '/')
        self.qs, self.cs = 'Which gas do plants absorb from the air?', 'Which gas do animals exhale into the air?'
        self.q = ep('q:1', self.qs, ['oxygen', 'carbon dioxide', 'nitrogen', 'helium'])
        self.c = ep('c:1', self.cs, ['helium', 'nitrogen', 'oxygen', 'carbon dioxide'])

    def run_one(self, pk, known=None, held=()):
        return C.process([pk], self.r, known or self.known, frozenset(held))[0]

    def test_valid_options_span_and_generic_pending_not_hold(self):
        pk = packet(self.q, self.qs, [(self.c, self.cs)])
        pk['query_views'].append(view(self.q, 'Options: carbon dioxide; helium'))
        r = self.run_one(pk)[0]
        self.assertEqual(r['status'], 'FLAG_NEW')
        self.assertEqual(r['known_hold']['reasons'], [])

    def test_missing_parent_and_text_hash_failures(self):
        def bad(mutate):
            pk = packet(self.q, self.qs, [(self.c, self.cs)])
            mutate(pk)
            with self.assertRaises(C.InputError):
                self.run_one(pk)
        bad(lambda pk: pk['query_views'][0].update(parent_id='other'))
        bad(lambda pk: pk['top_candidates'][0]['winning_reference_view'].update(parent_id='other'))
        bad(lambda pk: pk['top_candidates'][0].update(parent_id='other'))
        bad(lambda pk: pk['query_views'][0].update(text_span_sha256=h('x')))
        bad(lambda pk: pk['stems'].pop(h(self.cs)))
        bad(lambda pk: pk['stems'].update({h(self.qs): self.qs + ' tampered'}))
        bad(lambda pk: pk['query_views'][0].update(text_span='absent text', text_span_sha256=h('absent text')))
        bad(lambda pk: pk['top_candidates'][0].update(winning_query_view=5))

    def test_known_hold_preserved_with_separate_features(self):
        rec = {'pair': ['c:1', 'q:1'], 'raw_tuple_sha256': [h('stale'), self.q['raw_tuple_sha256']],
               'overall_class': 'A', 'provenance': {'path': '/x/review.json', 'sha256': h('p'), 'pointer': '/a/0'}}
        known = C.Known({'records': [rec], 'post_excluded_prior_query_ids': []}, '/')
        r = self.run_one(packet(self.q, self.qs, [(self.c, self.cs)]), known)[0]
        self.assertEqual(r['status'], 'HOLD_KNOWN')
        self.assertEqual([x['reason'] for x in r['known_hold']['reasons']], ['known_pair'])
        self.assertEqual(r['known_hold']['reasons'][0]['raw_hash_check'], 'mismatch')
        self.assertTrue(r['known_hold']['warnings'][0]['incomplete'])
        self.assertIn('R2_OPTION_SCAFFOLD', r['rule_features']['fired'])
        self.assertNotIn('overall_class', json.dumps(r))
        cases = ((dict(exposed_audit_only=True), (), 'exposed_audit_only'),
                 (dict(family_exclusions=[{'code': 'x', 'provenance': 'y'}]), (), 'family_exclusions'),
                 (dict(source_extraction_flags=['truncated_stem']), (), 'adverse_source_extraction_flags'),
                 ({}, ('fam-c:1',), 'held_family_overlay'),
                 (dict(confirmed_family_id='fam-q:1'), (), 'same_confirmed_family'))
        for kw, held, reason in cases:
            c = ep('c:1', self.cs, self.c['ordered_options'], **kw)
            r = self.run_one(packet(self.q, self.qs, [(c, self.cs)]), held=held)[0]
            self.assertEqual(r['status'], 'HOLD_KNOWN')
            self.assertIn(reason, [x['reason'] for x in r['known_hold']['reasons']])

    def test_zero_automatic_clearance(self):
        other = 'Unrelated volcano question?'
        recs = self.run_one(packet(self.q, self.qs, [(self.c, self.cs), (ep('c:2', other), other)]))
        for r in recs:
            self.assertIn(r['status'], C.STATUSES)
            self.assertEqual((r['source_family_clearance'], r['admitted'], r['training'], r['active'], r['proposed']),
                             ('PENDING', 0, False, None, None))
        self.assertEqual(recs[1]['status'], 'LOW_SIGNAL')


class StrictJsonTests(unittest.TestCase):
    def test_rejections_and_u2028(self):
        for bad in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":1e999}', '[Infinity]'):
            with self.assertRaises(C.InputError):
                C.strict_loads(bad, 't')
        rows = C.parse_jsonl('{"t":"x\u2028y"}\n{"t":2}\n', 't')
        self.assertEqual(rows[0]['t'], 'x\u2028y')
        with self.assertRaises(C.InputError):
            C.parse_jsonl('{"t":1}\n\n{"t":2}\n', 't')


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


class EndToEndTests(unittest.TestCase):
    def test_pinned_deterministic_run(self):
        d = tempfile.mkdtemp(prefix='checker-test-')  # left in place by design (no cleanup code)

        def put(name, obj):
            data = obj if isinstance(obj, bytes) else json.dumps(obj).encode('utf-8')
            with open(os.path.join(d, name), 'xb') as f:
                f.write(data)
            return {'path': os.path.join(d, name), 'sha256': hashlib.sha256(data).hexdigest()}
        pks = []
        for i in range(4):
            qs, c1s, c2s = 'Which gas do plants absorb in case %d?' % i, 'Which gas do animals exhale in case %d?' % i, \
                'Volcano lava cooling rate %d' % i
            pks.append(packet(ep('q:%d' % i, qs, ['oxygen', 'carbon dioxide', 'nitrogen']), qs,
                              [(ep('a:%d' % i, c1s, ['nitrogen', 'oxygen', 'carbon dioxide']), c1s),
                               (ep('b:%d' % i, c2s), c2s)]))
        prov = put('review.json', b'{}')
        cal_eps = [{'endpoint': ep('arc:x', 'Salt water mass?', src='NCEOGA_2013_5_25'), 'full_question': 'Salt water mass?'},
                   {'endpoint': ep('arc:y', 'Decomposers?', src='NCEOGA_2013_5_17'), 'full_question': 'Decomposers?'}]
        retrieval = put('retrieval.jsonl', ''.join(json.dumps(p) + '\n' for p in pks).encode('utf-8'))
        man = {'retrieval': retrieval, 'holds_overlay': put('holds.json', {C.HOLD_FIELD: []}),
               'known_relations': put('known.json', {'records': [{'pair': ['q:0', 'a:0'], 'raw_tuple_sha256': [],
                                                                  'overall_class': 'B',
                                                                  'provenance': dict(prov, pointer='/0')}],
                                                     'post_excluded_prior_query_ids': ['q:3']}),
               'rules': put('rules.json', RULES),
               'calibration': put('cal.json', {'records': [{'sample_id': 'calibration-04', 'endpoints': cal_eps}]}),
               'expected_queries': 4, 'post_seed': 7, 'post_per_status': 6, 'post_exclude_prior_query_ids': True,
               'post_distinct_query_families': True, 'no_tuning_on_postaudit': True}
        mpath = put('manifest.json', man)['path']
        outs = [os.path.join(d, 'out%d' % k) for k in range(2)]
        for o in outs:
            self.assertEqual(C.main(['--manifest', mpath, '--out', o]), 0)
        for name in ('pairs.jsonl', 'summary.json', 'calibration-results.json', 'post-sample.json'):
            with open(os.path.join(outs[0], name), 'rb') as f1, open(os.path.join(outs[1], name), 'rb') as f2:
                self.assertEqual(f1.read(), f2.read())
        self.assertEqual(C.main(['--manifest', mpath, '--out', outs[0]]), 2)
        summary = load(os.path.join(outs[0], 'summary.json'))
        self.assertEqual(summary['status_counts'], {'HOLD_KNOWN': 1, 'FLAG_NEW': 3, 'LOW_SIGNAL': 4})
        self.assertEqual(summary['automatic_clearances'], 0)
        post = load(os.path.join(outs[0], 'post-sample.json'))
        fams = [s['query_endpoint']['confirmed_family_id'] for s in post['samples']]
        self.assertEqual(len(fams), len(set(fams)))
        self.assertNotIn('q:3', [s['query_id'] for s in post['samples']])
        self.assertEqual(post['selection']['shortfall'], {'FLAG_NEW': 4, 'LOW_SIGNAL': 5})
        cal = load(os.path.join(outs[0], 'calibration-results.json'))
        self.assertEqual(cal['records'][0]['missing_expected_rules'], [])
        with open(retrieval['path'], 'ab') as f:
            f.write(b' ')
        self.assertEqual(C.main(['--manifest', mpath, '--out', os.path.join(d, 'out-bad')]), 2)


if __name__ == '__main__':
    unittest.main()
