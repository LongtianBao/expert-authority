#!/usr/bin/env python3
'''In-memory tests for build_intake.py: read only, no temporary directories, no writes and no cleanup.

Fixtures (assignment/index rows, families, statuses, policy, parquet bytes) are built in memory; parquet fixtures use pyarrow
in-memory buffers only. The actual-root class freezes and derives the real root read-only and never writes outputs. Run
normally and with -O; the code under test never relies on assert. Requires PYTHONPATH to include
validation-20261014/metadata-deps. Root: INTAKE_AUTHORITY_ROOT, else two levels above this file.
'''
import copy
import json
import os
import sys
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import build_intake as M  # noqa: E402

ROOT = Path(os.environ.get('INTAKE_AUTHORITY_ROOT', str(HERE.parent.parent))).resolve()
Q = chr(34)
NL = chr(10)
_STATE = {}
COV, QU, OFF = 'no_completed_bounded_retrieval_coverage', 'quality_unreviewed', 'official_test_never_training'
POLICY = {
    'schema': 'authority-independent-evaluation-intake-policy-v1', 'purpose': 'fixture', 'seed': 20261014,
    'allowed_official_split': 'test', 'allowed_benchmarks': ['arc', 'gsm8k', 'mmlu'], 'representative_rule': 'fixture',
    'ownership_hash_utf8': M.OWNER_TEMPLATE, 'ownership_rule': 'fixture', 'order_hash_utf8': M.ORDER_TEMPLATE, 'order_rule': 'fixture',
    'twenty_slot_pattern': ['arc'] * 3 + ['gsm8k'] * 4 + ['mmlu'] * 13,
    'candidate_validation_screening_ceiling': 800, 'candidate_confirmation_screening_ceiling': 4000,
    'first_validation_intake_packet_count': 320,
    'validation_max_domain_slots': {'arc': 120, 'gsm8k': 160, 'mmlu': 520},
    'confirmation_max_domain_slots': {'arc': 600, 'gsm8k': 800, 'mmlu': 2600},
    'first_packet_domain_counts': {'arc': 48, 'gsm8k': 64, 'mmlu': 208},
    'non_exclusion_reasons_retained': [OFF, QU, COV], 'family_predicate': 'fixture',
    'prior29_pending16_other10_excluded_by_exact_family_ids': True,
    'no_answer_columns_loaded': ['answer', 'answerKey', 'source_answer_key', 'source_answer_text', 'source_solution', 'source_final_answer'],
    'metadata_columns_by_benchmark': {'arc': ['id', 'question', 'choices'], 'gsm8k': ['question'], 'mmlu': ['question', 'choices', 'subject']},
    'no_threshold_or_no_link_clearance': True, 'new_cross_queue_lineage_rule': 'fixture', 'pre_outcome_rejection_rule': 'fixture',
    'shortage_rule': 'fixture', 'gold_quality_packet_authorized_in_this_builder': False, 'active_partition': None,
    'proposed_partition': None, 'training_eligible': False, 'training_enabled': False, 'approved_model_calls': 0}


def policy():
    return copy.deepcopy(POLICY)


def arow(x, own=(), inh=(), quality='unreviewed', exposure=None, followup=False, audit=False):
    bench, split = x.split(':')[0], x.split(':')[1]
    exp = {k: False for k in M.EXPOSURE_KEYS}
    exp.update(exposure or {})
    return {'active_partition': None, 'admission_state': 'unadmitted_blocked', 'audit_status': 'blocked', 'benchmark': bench,
            'confirmed_family_id': 'family-fixture', 'exposure': exp, 'family_inherited_reasons': sorted(inh), 'family_size': 1,
            'id': x, 'identity_index_pointer': {'line': 1, 'path': 'identity-index.jsonl'}, 'official_split': split,
            'old_provisional_family_candidate': None, 'original_component_id': 'component-' + x, 'own_reasons': sorted(own),
            'permanent_training_restriction': split == 'test', 'possible_uses_planning_only': [], 'proposed_partition': None,
            'quality_followup_pending': followup, 'quality_review': quality, 'raw_tuple_sha256': 'fixture',
            'restricted_use': {'audit_only_all_active': audit, 'never_training': split == 'test'}, 'scope_overlay': None,
            'training_eligible': False}


def irow(x, question='q', choices=None, source_id=None, partition='unassigned_blocked', exposed=False):
    bench, split, i = x.split(':')
    return {'id': x, 'benchmark': bench, 'official_split': split, 'pool_index': int(i), 'question': question, 'choices': choices,
            'source_id': source_id, 'question_hash': M.sha_bytes(M.norm(question).encode('utf-8')), 'template': '',
            'component_id': 'component-' + x, 'exposed_audit_only': exposed, 'training_eligible': False,
            'training_block_reason': 'fixture', 'partition': partition}


def empty_R():
    return {'explicit': {}, 'inv_flags': {}, 'endpoint_flags': {}, 'endpoint_raw': {}, 'annotations': {}, 'decisions': {},
            'context': {}, 'gold': {}, 'assign_path': 'fixture-assign', 'index_path': 'fixture-index'}


def status(rows, R=None, index_over=None, fid=None):
    members = sorted(r['id'] for r in rows)
    fid = fid or M.family_id(members)
    assign = {r['id']: (n, dict(r, confirmed_family_id=fid, family_size=len(members))) for n, r in enumerate(rows, 1)}
    index = {x: (n, (index_over or {}).get(x) or irow(x)) for n, x in enumerate(members, 1)}
    return M.family_status(fid, tuple(members), assign, index, R or empty_R(), policy())


def synthetic(n_arc, n_gsm, n_mmlu):
    out = {}
    for b, n in (('arc', n_arc), ('gsm8k', n_gsm), ('mmlu', n_mmlu)):
        for i in range(n):
            x = '%s:test:%05d' % (b, i)
            fid = M.family_id([x])
            out[fid] = {'family_id': fid, 'status': 'eligible', 'domain': b, 'representative_id': x, 'member_ids': [x],
                        'pending': [COV, QU], 'retained': [OFF]}
    return out


def parquet_bytes(columns):
    import pyarrow as pa
    import pyarrow.parquet as pq
    sink = pa.BufferOutputStream()
    pq.write_table(pa.table(columns), sink)
    return sink.getvalue().to_pybytes()


class TestStrictJson(unittest.TestCase):
    def test_duplicate_nonfinite_overflow_refused(self):
        for body in ('{' + Q + 'a' + Q + ':1,' + Q + 'a' + Q + ':2}', '[NaN]', '[Infinity]', '[-Infinity]', '[1e400]', '[' + '9' * 30 + ']'):
            with self.assertRaises(M.IntakeError):
                M.strict_loads(body, 'fixture')

    def test_jsonl_splits_on_newline_only(self):
        text = 'a' + chr(0x2028) + 'b' + chr(0x2029) + 'c'
        body = json.dumps({'q': text}, ensure_ascii=False) + NL + json.dumps({'q': 'd'}) + NL
        rows = M.parse_jsonl(body, 'fixture')
        self.assertEqual([r['q'] for r in rows], [text, 'd'])
        with self.assertRaises(M.IntakeError):
            M.parse_jsonl('{}' + NL + NL + '{}' + NL, 'fixture')


class TestPolicy(unittest.TestCase):
    def test_fixture_validates(self):
        self.assertEqual(M.validate_policy(policy())['seed'], 20261014)

    def test_mutations_refused(self):
        def seed(p): p['seed'] = 1
        def pattern(p): p['twenty_slot_pattern'][0] = 'mmlu'
        def cap(p): p['candidate_validation_screening_ceiling'] = 820
        def template(p): p['order_hash_utf8'] = 'x|{confirmed_family_id}'
        def gold(p): p['gold_quality_packet_authorized_in_this_builder'] = True
        def nonexcl(p): p['non_exclusion_reasons_retained'].append('quality_blocked_original')
        def answer(p): p['metadata_columns_by_benchmark']['mmlu'].append('answer')
        def key(p): p['metadata_columns_by_benchmark']['arc'].append('answerKey')
        def calls(p): p['approved_model_calls'] = 1
        for mutate in (seed, pattern, cap, template, gold, nonexcl, answer, key, calls):
            p = policy()
            mutate(p)
            with self.assertRaises(M.IntakeError, msg=mutate.__name__):
                M.validate_policy(p)


class TestFamilyPredicate(unittest.TestCase):
    def test_pending_only_family_is_eligible_and_pending_retained(self):
        st = status([arow('gsm8k:test:00001', own=(COV, OFF, QU))])
        self.assertEqual(st['status'], 'eligible')
        self.assertEqual(st['pending'], [COV, QU])
        self.assertEqual(st['retained'], [OFF])
        self.assertEqual(st['exclusions'], [])

    def test_one_blocked_member_excludes_whole_family(self):
        a, b = 'arc:test:00001', 'arc:train:00002'
        st = status([arow(a, own=(OFF,)), arow(b, own=('overall_B_pair_endpoint',))])
        self.assertEqual(st['status'], 'excluded')
        self.assertEqual(st['member_ids'], [a, b])
        self.assertEqual([e['record_id'] for e in st['exclusions']], [b])
        self.assertEqual(st['exclusions'][0]['code'], 'baseline_reason:overall_B_pair_endpoint')

    def test_unknown_reason_and_quality_fail_closed(self):
        st = status([arow('mmlu:test:00001', own=('brand_new_flag',))])
        self.assertEqual([e['code'] for e in st['exclusions']], ['unrecognized_reason_fail_closed:brand_new_flag'])
        st = status([arow('mmlu:test:00001', quality='mystery')])
        self.assertEqual(st['status'], 'excluded')
        for kwargs in ({'quality': 'blocked_original'}, {'followup': True}, {'audit': True}):
            self.assertEqual(status([arow('mmlu:test:00001', **kwargs)])['status'], 'excluded')

    def test_late_exposure_and_closure_inherited(self):
        a, b = 'arc:test:00003', 'arc:train:00004'
        st = status([arow(a), arow(b, exposure={'late_inherited_via_confirmed_A_closure': True})])
        self.assertIn('exposure_flag:late_inherited_via_confirmed_A_closure', [e['code'] for e in st['exclusions']])
        fid = M.family_id([a])
        R = empty_R()
        R['explicit'][fid] = [('inventory:late_exposure_confirmed_A_closure', {'path': 'fixture'})]
        self.assertEqual(status([arow(a)], R=R)['status'], 'excluded')

    def test_explicit_prior_families_partitions_and_ledger_blocks(self):
        a = 'gsm8k:test:00005'
        for code in ('explicit_prior29_planning_family', 'explicit_pending16_family', 'explicit_other10_family'):
            R = empty_R()
            R['explicit'][M.family_id([a])] = [(code, {'path': 'fixture'})]
            self.assertEqual(status([arow(a)], R=R)['exclusions'][0]['code'], code)
        st = status([arow(a)], index_over={a: irow(a, partition='development')})
        self.assertEqual(st['exclusions'][0]['code'], 'prior_identity_index_partition:development')
        R = empty_R()
        R['endpoint_flags'][a] = [('ledger_endpoint_block:overall_B_block_pairs', {'path': 'fixture'})]
        self.assertEqual(status([arow(a)], R=R)['status'], 'excluded')
        st = status([arow(a), arow('exposure:audit:00001')])
        self.assertIn('non_candidate_benchmark_member:exposure', [e['code'] for e in st['exclusions']])

    def test_quality_annotation_attached_pending_not_excluded(self):
        a = 'mmlu:test:00007'
        R = empty_R()
        R['annotations'][a] = [{'link': 'affected_record_ids', 'disposition_verbatim': 'pending_quality_concern'}]
        st = status([arow(a, own=(OFF,))], R=R)
        self.assertEqual(st['status'], 'eligible')
        self.assertIn('quality_annotation_pending_review', st['pending'])
        R['annotations'][a] = [{'link': 'prospective_hold_record_ids'}]
        self.assertIn('prospective_quality_hold_pending_review', status([arow(a)], R=R)['pending'])

    def test_representative_and_non_candidates(self):
        st = status([arow('mmlu:test:00009'), arow('arc:test:00005'), arow('arc:train:00001')])
        self.assertEqual((st['representative_id'], st['domain']), ('arc:test:00005', 'arc'))
        self.assertEqual(st['other_official_test_member_ids'], ['mmlu:test:00009'])
        self.assertEqual(status([arow('arc:train:00001')])['status'], 'not_candidate_no_allowed_official_test_member')


class TestGraphClosure(unittest.TestCase):
    def setUp(self):
        self.ids = ['gsm8k:test:00001', 'gsm8k:test:00002', 'gsm8k:test:00003']
        self.fid = M.family_id(self.ids)

    def assign(self, fid_of):
        out = {}
        for n, x in enumerate(sorted(fid_of), 1):
            size = sum(1 for y in fid_of if fid_of[y] == fid_of[x])
            out[x] = (n, dict(arow(x), confirmed_family_id=fid_of[x], family_size=size))
        return out

    def graph(self, pairs, nodes):
        return {'edges': [{'edge_id': 'e%d' % i, 'endpoints': list(p), 'kind': 'k', 'evidence': {}} for i, p in enumerate(pairs)],
                'edges_by_kind': {}, 'nodes': nodes}

    def test_transitive_closure_accepted(self):
        a, b, c = self.ids
        assign = self.assign({x: self.fid for x in self.ids})
        ref = {'edges': 2, 'families': 1, 'nodes': 3, 'graph_changed': False}
        self.assertEqual(M.build_families(assign, self.graph([(a, b), (b, c)], 3), ref), {self.fid: tuple(self.ids)})

    def test_broken_or_spanning_closure_refused(self):
        a, b, c = self.ids
        assign = self.assign({x: self.fid for x in self.ids})
        with self.assertRaises(M.IntakeError):
            M.build_families(assign, self.graph([(a, b)], 3), {'edges': 1, 'families': 1, 'nodes': 3, 'graph_changed': False})
        d = 'gsm8k:test:00004'
        fid_of = {x: self.fid for x in self.ids}
        fid_of[d] = M.family_id([d])
        with self.assertRaises(M.IntakeError):
            M.build_families(self.assign(fid_of), self.graph([(a, b), (b, c), (c, d)], 4),
                             {'edges': 3, 'families': 2, 'nodes': 4, 'graph_changed': False})
        wrong = self.assign({x: 'family-wrong' for x in self.ids})
        with self.assertRaises(M.IntakeError):
            M.build_families(wrong, self.graph([(a, b), (b, c)], 3), {'edges': 2, 'families': 1, 'nodes': 3, 'graph_changed': False})


class TestMetadata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyarrow
        import pyarrow.parquet
        cls.pa, cls.pq = pyarrow, pyarrow.parquet
        cls.mmlu = parquet_bytes({'question': ['Q zero', 'Q one'], 'subject': ['s', 't'], 'choices': [['a', 'b'], ['c', 'd']], 'answer': [0, 1]})
        cls.arc = parquet_bytes({'id': ['Src_1'], 'question': ['Arc q'],
                                 'choices': cls.pa.array([{'text': ['x', 'y'], 'label': ['A', 'B']}]), 'answerKey': ['A']})
        cls.gsm = parquet_bytes({'question': ['How many?'], 'answer': ['4 #### 4']})

    def fixture(self, bench, rows):
        index, assign = {}, {}
        for n, (x, q, ch, sid) in enumerate(rows, 1):
            index[x] = (n, irow(x, question=q, choices=ch, source_id=sid))
            assign[x] = (n, dict(arow(x), raw_tuple_sha256=M.tuple_sha(q, ch)))
        src = {'benchmark': bench, 'split': 'test', 'path': 'mem://' + bench, 'sha256': 'fixture', 'records': len(rows),
               'repository': 'r', 'revision': 'v', 'file': 'f'}
        return src, index, assign

    def test_answer_columns_never_read(self):
        names, rows = M.read_metadata(self.pa, self.pq, self.mmlu, 'mmlu', policy(), 'fixture')
        self.assertIn('answer', names)
        self.assertTrue(all(sorted(r) == ['choices', 'question', 'subject'] for r in rows))
        names, rows = M.read_metadata(self.pa, self.pq, self.arc, 'arc', policy(), 'fixture')
        self.assertNotIn('answerKey', rows[0])
        _, rows = M.read_metadata(self.pa, self.pq, self.gsm, 'gsm8k', policy(), 'fixture')
        self.assertEqual(rows, [{'question': 'How many?'}])
        p = policy()
        p['metadata_columns_by_benchmark']['gsm8k'].append('answer')
        with self.assertRaises(M.IntakeError):
            M.read_metadata(self.pa, self.pq, self.gsm, 'gsm8k', p, 'fixture')

    def test_exact_index_match_and_mismatch(self):
        rows = [('mmlu:test:00000', 'Q zero', ['a', 'b'], None), ('mmlu:test:00001', 'Q one', ['c', 'd'], None)]
        src, index, assign = self.fixture('mmlu', rows)
        raw, report = M.verify_sources(self.pa, self.pq, [(src, self.mmlu)], index, assign, policy())
        self.assertEqual(raw['mmlu:test:00001']['raw_metadata']['subject'], 't')
        self.assertEqual(report[0]['answer_columns_read'], [])
        for mutate in (lambda r: r.update(question='Q other'), lambda r: r.update(choices=['b', 'a']), lambda r: r.update(pool_index=5)):
            bad = copy.deepcopy(index)
            mutate(bad['mmlu:test:00000'][1])
            with self.assertRaises(M.IntakeError):
                M.verify_sources(self.pa, self.pq, [(src, self.mmlu)], bad, assign, policy())
        src, index, assign = self.fixture('arc', [('arc:test:00000', 'Arc q', ['x', 'y'], 'Src_1')])
        raw, _ = M.verify_sources(self.pa, self.pq, [(src, self.arc)], index, assign, policy())
        self.assertEqual(raw['arc:test:00000']['raw_metadata']['option_labels'], ['A', 'B'])
        bad = copy.deepcopy(index)
        bad['arc:test:00000'][1]['source_id'] = 'Src_2'
        with self.assertRaises(M.IntakeError):
            M.verify_sources(self.pa, self.pq, [(src, self.arc)], bad, assign, policy())


class TestReservations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.statuses = synthetic(1400, 1700, 5000)
        cls.owned = M.build_ledger(cls.statuses, policy())
        cls.res = M.reserve(cls.owned, policy())

    def test_caps_mix_first320_and_disjoint(self):
        res = self.res
        self.assertEqual((len(res['validation']), len(res['confirmation'])), (800, 4000))
        self.assertEqual(dict(Counter(e['domain'] for e in res['validation'][:320])), {'arc': 48, 'gsm8k': 64, 'mmlu': 208})
        self.assertEqual([e['domain'] for e in res['validation'][:20]], POLICY['twenty_slot_pattern'])
        v = {e['family_id'] for e in res['validation']}
        c = {e['family_id'] for e in res['confirmation']}
        self.assertFalse(v & c)

    def test_ownership_and_order_frozen(self):
        for b in M.BENCHMARKS:
            for q in M.QUEUES:
                lst = self.owned[b][q]
                self.assertEqual([e['order_sha256'] for e in lst], sorted(e['order_sha256'] for e in lst))
                for e in lst:
                    self.assertEqual(M.ownership(POLICY, b, e['family_id'])[2], q)
                    self.assertEqual(e['ownership_mod6'] == 0, q == 'validation')

    def test_repeatable_regardless_of_input_order(self):
        again = M.build_ledger(dict(reversed(list(self.statuses.items()))), policy())
        self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(self.owned, sort_keys=True))
        self.assertEqual(json.dumps(M.reserve(again, policy()), sort_keys=True), json.dumps(self.res, sort_keys=True))

    def test_shortage_explicit_no_backfill(self):
        owned = M.build_ledger(synthetic(500, 1700, 5000), policy())
        with self.assertRaises(M.ShortageError) as cm:
            M.reserve(owned, policy())
        self.assertIn('confirmation/arc', str(cm.exception))

    def test_refill_own_order_only(self):
        e = M.next_in_owned_order(self.owned, 'arc', 'validation', 120)
        self.assertIs(e, self.owned['arc']['validation'][120])
        self.assertEqual((e['owner_queue'], e['domain']), ('validation', 'arc'))
        self.assertIsNone(M.next_in_owned_order(self.owned, 'arc', 'validation', len(self.owned['arc']['validation'])))
        first = self.owned['arc']['validation'][0]['family_id']
        self.assertEqual(M.next_in_owned_order(self.owned, 'arc', 'validation', 0, [first])['rank_in_owned_order'], 2)

    def test_cross_queue_lineage_quarantines_both_without_reshuffle(self):
        fams = {fid: tuple(st['member_ids']) for fid, st in self.statuses.items()}
        before = copy.deepcopy(fams)
        v, c = self.res['validation'][0]['family_id'], self.res['confirmation'][0]['family_id']
        out, records, q = M.apply_lineage_quarantine(self.res, self.owned, [{'left_family_id': v, 'right_family_id': c, 'evidence': {'path': 'fixture'}}], fams)
        self.assertEqual(q, sorted([v, c]))
        self.assertEqual(out['validation'][0]['status'], 'quarantined_cross_queue_lineage')
        self.assertEqual(out['confirmation'][0]['status'], 'quarantined_cross_queue_lineage')
        for name in M.QUEUES:
            self.assertEqual([e['family_id'] for e in out[name]], [e['family_id'] for e in self.res[name]])
        self.assertEqual(fams, before)
        self.assertFalse(records[0]['family_merge'])
        same = [{'left_family_id': self.res['validation'][1]['family_id'], 'right_family_id': self.res['validation'][2]['family_id'], 'evidence': {'path': 'fixture'}}]
        _, records, q = M.apply_lineage_quarantine(self.res, self.owned, same, fams)
        self.assertEqual((q, records[0]['action']), ([], 'not_cross_queue_recorded_pending_review'))
        with self.assertRaises(M.IntakeError):
            M.apply_lineage_quarantine(self.res, self.owned, [{'left_family_id': 'family-none', 'right_family_id': v, 'evidence': {'p': 1}}], fams)


class TestFrozenAndOutputs(unittest.TestCase):
    def test_hash_drift_refused(self):
        store = {Path('/mem/a'): b'one', Path('/mem/b'): b'two'}
        fz = M.Frozen(Path('/mem'), reader=lambda p: store[p])
        fz.add('a', 'role', Path('/mem/a'))
        with self.assertRaises(M.IntakeError):
            fz.add('b', 'role', Path('/mem/b'), expected='0' * 64)
        fz.seal()
        with self.assertRaises(M.IntakeError):
            fz.add('c', 'role', Path('/mem/b'))
        with self.assertRaises(M.IntakeError):
            fz.read('b')
        store[Path('/mem/a')] = b'changed'
        with self.assertRaises(M.IntakeError):
            fz.read('a')
        with self.assertRaises(M.IntakeError):
            fz.verify_all()

    def test_existing_output_refused_without_reading(self):
        self.assertEqual(M.main(['--authority-root', str(HERE), '--out-dir', str(HERE)]), 2)

    def test_forbidden_output_keys(self):
        with self.assertRaises(M.IntakeError):
            M.forbid_keys({'a': [{'answerKey': 'A'}]}, {'answerKey'})


class TestActualRoot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ROOT / M.D_DIR / 'identity-index.jsonl').is_file():
            raise unittest.SkipTest('actual authority root unavailable')
        if not _STATE:
            ctx = M.prepare(ROOT)
            _STATE['ctx'] = ctx
            _STATE['result'] = M.compute(ctx)
        cls.ctx, cls.result = _STATE['ctx'], _STATE['result']

    def test_first_packets_mix_flags_and_metadata(self):
        packets = self.result['packets']
        self.assertEqual(dict(Counter(p['domain'] for p in packets)), {'arc': 48, 'gsm8k': 64, 'mmlu': 208})
        for p in packets:
            self.assertEqual(p['restrictions']['exclusions'], [])
            self.assertIn(OFF, p['restrictions']['retained'])
            self.assertEqual(set(p['quality_review_fields'].values()), {'PENDING'})
            self.assertEqual((p['approved'], p['active_partition'], p['proposed_partition'], p['training_eligible'], p['model_calls'], p['gold_loaded']),
                             (False, None, None, False, 0, False))
            self.assertTrue(p['representative_id'].startswith(p['domain'] + ':test:'))
            self.assertEqual(p['representative_id'], min(x for x in p['family']['member_ids'] if ':test:' in x and not x.startswith('exposure')))
            rep = [m for m in p['family']['members'] if m['id'] == p['representative_id']][0]
            self.assertEqual(rep['identity_index']['row_verbatim']['question'], p['representative']['raw_metadata']['question'])
            self.assertEqual(rep['identity_index']['row_verbatim']['choices'], p['representative']['raw_metadata']['options'])

    def test_queues_disjoint_caps_and_exclusions_preserved(self):
        res = self.result['docs']['reservations.json']
        self.assertEqual((len(res['validation']), len(res['confirmation'])), (800, 4000))
        self.assertFalse({e['family_id'] for e in res['validation']} & {e['family_id'] for e in res['confirmation']})
        self.assertNotIn('question', json.dumps(res['confirmation'][0], sort_keys=True))
        rows = self.result['eligibility']
        self.assertEqual(sum(len(r['member_ids']) for r in rows), 25197)
        for r in rows:
            if r['status'] == 'excluded':
                self.assertTrue(r['exclusions'] and all(e['provenance'] for e in r['exclusions']))
        explicit = self.result['docs']['summary.json']['explicit_excluded_families']
        self.assertEqual(len(explicit['explicit_prior29_planning_family']), 29)
        self.assertEqual(len(explicit['explicit_pending16_family']), 15)
        self.assertEqual(len(explicit['explicit_other10_family']), 10)
        status_of = {r['family_id']: r['status'] for r in rows}
        for fids in explicit.values():
            self.assertTrue(all(status_of[f] != 'eligible' for f in fids))

    def test_render_deterministic_and_no_answer_keys(self):
        bodies = M.render(self.result)
        self.assertEqual(bodies, M.render(M.compute(self.ctx)))
        forbidden = set(POLICY['no_answer_columns_loaded'])
        for name, body in bodies.items():
            if name.endswith('.jsonl'):
                for row in M.parse_jsonl(body, name):
                    M.forbid_keys(row, forbidden)
            elif name.endswith('.json'):
                M.forbid_keys(M.strict_loads(body, name), forbidden)
        self.assertEqual(M.strict_loads(bodies['retrieval-request.json'], 'r')['submitted'], False)


if __name__ == '__main__':
    unittest.main()
