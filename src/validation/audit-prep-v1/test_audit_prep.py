#!/usr/bin/env python3
'''Synthetic tests for audit-prep-v1 (shared_util.py, prepare_quality.py, retrieve_views.py).

Environment
  AUDIT_PREP_TEST_DIR    required NEW directory (must not exist). Synthetic fixtures and outputs are written there and
                         left in place: no TemporaryDirectory, unlink or rmtree.
  AUDIT_PREP_TEST_SCOPE  all (default) | quality | retrieval. A requested scope whose dependency is missing fails.
  AUDIT_PREP_DEPS        preserved metadata-deps directory (pyarrow 21.0.0); required for the quality scope.
  AUDIT_PREP_ROOT        optional project-overview root: adds metadata-only checks of the real accepted roster,
                         contract, reservations and window map (no parquet, keys or vectors); skipped visibly if unset.
Only synthetic keys are used. No network, model or encoder.
'''
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import shared_util as U  # noqa: E402
import prepare_quality as PQ  # noqa: E402
import retrieve_views as RV  # noqa: E402

SCOPE = os.environ.get('AUDIT_PREP_TEST_SCOPE', 'all')
QUALITY = SCOPE in ('all', 'quality')
RETRIEVAL = SCOPE in ('all', 'retrieval')
ROOT = os.environ.get('AUDIT_PREP_ROOT')
BASE = [None]
COUNT = [0]
DIM = 8
HOLD = {'reason': 'synthetic reviewer lineage hold retained', 'status': 'pending_lineage_resolution'}
Q_ID, P2_ID, P3_ID, G_ID = 'mmlu:test:00000', 'mmlu:test:00001', 'mmlu:test:00002', 'gsm8k:test:00000'
T1_ID, T2_ID, A1_ID = 'arc:train:00000', 'arc:train:00001', 'arc:test:00001'


def setUpModule():
    raw = os.environ.get('AUDIT_PREP_TEST_DIR')
    if not raw:
        raise RuntimeError('set AUDIT_PREP_TEST_DIR to a new directory')
    base = Path(raw)
    if base.exists():
        raise RuntimeError('AUDIT_PREP_TEST_DIR exists; use a new path (nothing is deleted)')
    os.mkdir(base)
    BASE[0] = base


def fresh(name):
    COUNT[0] += 1
    path = BASE[0] / ('%03d-%s' % (COUNT[0], name))
    os.mkdir(path)
    return path


def write(path, data):
    with open(path, 'xb') as handle:
        handle.write(data if isinstance(data, bytes) else data.encode('utf-8'))
    return U.sha_bytes(Path(path).read_bytes())


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').split(U.NL) if line]


def drive(flags, func, world, out, deps=None):
    '''Run a driver in a fresh interpreter (normal or -O) so both modes are exercised end to end.'''
    code = 'import sys; sys.path.insert(0, %r); import test_audit_prep as T; T.%s(%r, %r)' % (str(HERE), func, str(world), str(out))
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (deps, str(HERE)) if p))
    proc = subprocess.run([sys.executable] + flags + ['-c', code], env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        raise AssertionError('driver %s failed: %s' % (' '.join(flags) or 'normal', proc.stderr[-3000:]))


def drive_quality(world, out):
    w = json.loads(Path(world).read_text(encoding='utf-8'))
    PQ.extract(dict(w['cfg'], out=out), w['spec'])


def drive_retrieval(world, out):
    w = json.loads(Path(world).read_text(encoding='utf-8'))
    RV.run_retrieval(dict(w['cfg'], out=out), w['spec'], WordTokenizer)


def owned_family(domain, tag):
    for n in range(100000):
        fid = 'family-%s-%d' % (tag, n)
        if U.owner_bucket(domain, fid)[1] == 0:
            return fid
    raise RuntimeError('no validation-owned synthetic family id')


def index_row(x, question, choices, source_id=None):
    b, split, num = x.split(':')
    return {'id': x, 'benchmark': b, 'official_split': split, 'pool_index': int(num), 'question': question, 'choices': choices,
            'source_id': source_id, 'question_hash': U.sha_text(' '.join(re.findall('[a-z0-9]+', question.lower()))),
            'template': 'synthetic', 'component_id': 'component-' + x, 'exposed_audit_only': False, 'training_eligible': False,
            'training_block_reason': 'synthetic fixture', 'partition': 'unassigned_blocked'}


def raw_metadata(row, labels=None, subject=None):
    return {'question': row['question'], 'options': row['choices'], 'option_labels': labels, 'source_id': row['source_id'],
            'subject': subject}


def member(row, line, raw, locator, meta_sha, links=(), windows=0, truncated=False):
    src = {'raw_metadata': raw, 'raw_tuple_sha256': U.tuple_sha(raw['question'], raw['options']), 'row_locator': locator,
           'row_metadata_sha256': meta_sha}
    return {'assignment': {}, 'benchmark': row['benchmark'], 'existing_links': list(links), 'global_quality_decisions': [],
            'id': row['id'], 'identity_index': {'locator': {'line': line, 'path': 'identity-index.jsonl'}, 'row_verbatim': row},
            'ledger_endpoint_block_verbatim': {'cohort_member': False}, 'official_split': row['official_split'],
            'prior_gold_review_decision_refs': [], 'quality_annotations': [], 'quality_context_evidence': [],
            'retrieval_rows': {'full_window_views': windows, 'question_encoding_truncated': truncated, 'semantic_top5_row_present': True},
            'source_metadata': src}


def packet(slot, domain, fid, members, hold=None):
    rep = min(m['id'] for m in members)
    src = [m for m in members if m['id'] == rep][0]['source_metadata']
    own, bucket = U.owner_bucket(domain, fid)
    return {'schema': U.PACKET_SCHEMA, 'packet_id': 'intake-v2-validation-%03d' % slot, 'validation_queue_slot': slot,
            'domain': domain, 'confirmed_family_id': fid, 'owner_queue': 'validation', 'ownership_sha256': own,
            'ownership_mod6': bucket, 'order_sha256': U.sha_text(U.ORDER_TEMPLATE.format(family=fid)), 'representative_id': rep,
            'representative': dict(src, id=rep),
            'family': {'member_ids': [m['id'] for m in members], 'members': members, 'size': len(members),
                       'non_test_member_ids': [], 'other_official_test_member_ids': []},
            'approved': False, 'gold_loaded': False, 'answer_or_key_text_present': False, 'wrong_answer_or_rationale_present': False,
            'active_partition': None, 'proposed_partition': None, 'training_enabled': False, 'training_eligible': False,
            'model_calls': 0, 'quality_review_fields': U.pending(),
            'restrictions': {'exclusions': [], 'pending': ['no_completed_bounded_retrieval_coverage', 'quality_unreviewed'],
                             'retained': ['official_test_never_training']},
            'lineage_hold': hold, 'quarantine': None, 'retrieval_status': 'PENDING_selected_query_retrieval',
            'review_receipt_refs': [], 'rank_in_owned_order': slot, 'reservation_status': 'prospective_candidate_reservation'}


def elig_row(fid, domain, ids, placement):
    return {'domain': domain, 'exclusions': [], 'family_id': fid, 'member_benchmarks': sorted({x.split(':')[0] for x in ids}),
            'member_ids': ids, 'non_test_member_ids': [x for x in ids if ':train:' in x], 'other_official_test_member_ids': [],
            'pending': [], 'placement': placement, 'representative_id': min(ids), 'retained': [], 'status': 'eligible'}


def rejection_doc(roster):
    return {'schema': U.REJECTION_SCHEMA,
            'source_review': {'path': roster['review_path'], 'sha256': roster['review_sha256'], 'pointer': '/next_stage_clarifications/1'},
            'rejections': [{'family_id': roster['rejected_family'], 'member_ids': roster['rejected_ids'],
                            'packet_id': roster['rejected_packet_id'], 'reservation_slot': roster['rejected_slot'],
                            'disposition': roster['rejected_disposition'], 'reason': 'synthetic normative family',
                            'key_values_read': False, 'replacement': None, 'original_reservation_preserved': True}],
            'scope': 'synthetic', 'model_calls': 0, 'training_enabled': False}


def contract_doc(roster):
    counts = roster['counts']
    total = sum(counts.values())
    return {'version': PQ.CONTRACT_VERSION, 'decision': PQ.CONTRACT_DECISION,
            'selection': {'key_bearing_records': total,
                          'counts': {'ARC': counts.get('arc'), 'GSM': counts.get('gsm8k'), 'MMLU': counts.get('mmlu')},
                          'rejected_family': roster['rejected_family'], 'rejected_ids': roster['rejected_ids'],
                          'rejected_keys_requested': False, 'refill': False, 'original_roster_preserved': True},
            'before_any_key_access': [], 'read_operation': {'method': 'Dataset.take', 'filter': None}, 'application_boundary': [],
            'honest_access_record': {'selected_validation_keys_returned': total, 'confirmation_keys_returned_or_inspected': 0},
            'quality_packet': [], 'required_tests': [], 'scope': 'synthetic'}


class Recorder:
    '''Wraps the real pyarrow dataset opener; records every take column list and can corrupt the key take.'''

    def __init__(self, pads, mutate=None):
        self.pads, self.mutate, self.calls = pads, mutate, []

    def __call__(self, path):
        return _Recorded(self.pads.dataset(path, format='parquet'), self)


class _Recorded:
    def __init__(self, real, owner):
        self.real, self.owner = real, owner

    @property
    def files(self):
        return self.real.files

    def take(self, indices, columns=None, filter=None, use_threads=True):
        self.owner.calls.append(list(columns))
        table = self.real.take(indices, columns=columns, filter=filter, use_threads=use_threads)
        if self.owner.mutate and ('answer' in columns or 'answerKey' in columns):
            table = self.owner.mutate(table)
        return table


def need_arrow(case):
    if not QUALITY:
        case.skipTest('quality scope not requested')
    deps = os.environ.get('AUDIT_PREP_DEPS')
    if not deps:
        case.fail('AUDIT_PREP_DEPS (preserved metadata-deps) is required for the quality scope')
    try:
        import pyarrow
        import pyarrow.dataset as pads
        import pyarrow.parquet as pq
    except ImportError as exc:
        case.fail('pyarrow unavailable for the quality scope: %s' % exc)
    return pyarrow, pq, pads, deps


def quality_world(pa, pq, root, deps, selected_keys=None, tamper=None):
    '''Single-row-group synthetic sources: selected keys plus distinctive unselected/confirmation/rejected sentinels.'''
    keys = {'arc': 'B', 'gsm8k': 'SELECTED_GSM_SOLUTION 6 * 7 = 42 #### 42', 'mmlu': 2}
    keys.update(selected_keys or {})
    arc = [('Mercury_0', 'Which arc zero?', ['x', 'y'], ['A', 'B'], 'SENTINEL_UNSEL_ARC_0'),
           ('Mercury_1', 'Which gas do plants absorb?', ['oxygen', 'carbon dioxide', 'neon'], ['A', 'B', 'C'], keys['arc']),
           ('Mercury_2', 'Which arc two?', ['p', 'q'], ['A', 'B'], 'SENTINEL_UNSEL_ARC_2')]
    gsm = [('Gsm zero?', 'SENTINEL_UNSEL_GSM_0 #### 90000000001'), ('Gsm one?', 'SENTINEL_UNSEL_GSM_1 #### 90000000002'),
           ('What is six sevens?', keys['gsm8k'])]
    mmlu = [('Mmlu zero?', ['a0', 'b0', 'c0', 'd0'], 'algebra', keys['mmlu']),
            ('Mmlu one (confirmation-owned)?', ['a1', 'b1', 'c1', 'd1'], 'algebra', 77777777771),
            ('Mmlu two (unselected)?', ['a2', 'b2', 'c2', 'd2'], 'algebra', 77777777772),
            ('Is lying wrong?', ['Wrong', 'Not wrong'], 'moral_scenarios', 77777777773),
            ('Is cheating wrong?', ['Wrong', 'Not wrong'], 'moral_scenarios', 77777777774)]
    paths = {b: root / ('%s-test.parquet' % b) for b in ('arc', 'gsm8k', 'mmlu')}
    pq.write_table(pa.table({'id': [r[0] for r in arc], 'question': [r[1] for r in arc],
                             'choices': [{'text': r[2], 'label': r[3]} for r in arc], 'answerKey': [r[4] for r in arc]}), str(paths['arc']))
    pq.write_table(pa.table({'question': [r[0] for r in gsm], 'answer': [r[1] for r in gsm]}), str(paths['gsm8k']))
    pq.write_table(pa.table({'question': [r[0] for r in mmlu], 'subject': [r[2] for r in mmlu], 'choices': [r[1] for r in mmlu],
                             'answer': pa.array([r[3] for r in mmlu], type=pa.int64())}), str(paths['mmlu']))
    sources = {}
    for b, rows in (('arc', arc), ('gsm8k', gsm), ('mmlu', mmlu)):
        sources[b] = dict(PQ.SOURCES[b], sha256=U.sha_bytes(paths[b].read_bytes()), rows=len(rows), repository='synthetic/' + b,
                          revision='rev0', file=b + '.parquet')

    def locator(b, i):
        s = sources[b]
        return {'columns_read': s['metadata'], 'file': s['file'], 'official_split': 'test', 'repository': s['repository'],
                'revision': s['revision'], 'row_index': i, 'source_path': str(paths[b]), 'source_sha256': s['sha256']}

    def make(b, i, line):
        if b == 'arc':
            r = arc[i]
            row = index_row('arc:test:%05d' % i, r[1], r[2], r[0])
            rec, raw = {'id': r[0], 'question': r[1], 'choices': {'text': r[2], 'label': r[3]}}, raw_metadata(row, labels=r[3])
        elif b == 'gsm8k':
            row = index_row('gsm8k:test:%05d' % i, gsm[i][0], None)
            rec, raw = {'question': gsm[i][0]}, raw_metadata(row)
        else:
            r = mmlu[i]
            row = index_row('mmlu:test:%05d' % i, r[0], r[1])
            rec, raw = {'question': r[0], 'choices': r[1], 'subject': r[2]}, raw_metadata(row, subject=r[2])
        return member(row, line, raw, locator(b, i), U.sha_bytes(U.canonical(rec)))

    fams = {'arc': owned_family('arc', 'qa'), 'gsm8k': owned_family('gsm8k', 'qg'), 'mmlu': owned_family('mmlu', 'qm'),
            'rej': owned_family('mmlu', 'qr')}
    packets = [packet(1, 'arc', fams['arc'], [make('arc', 1, 11)]), packet(2, 'gsm8k', fams['gsm8k'], [make('gsm8k', 2, 22)]),
               packet(3, 'mmlu', fams['mmlu'], [make('mmlu', 0, 30)], hold=HOLD),
               packet(4, 'mmlu', fams['rej'], [make('mmlu', 3, 33), make('mmlu', 4, 34)])]
    if tamper:
        tamper(packets)
    elig = [elig_row(fams['arc'], 'arc', ['arc:test:00001'], 'validation_reserved'),
            elig_row(fams['gsm8k'], 'gsm8k', ['gsm8k:test:00002'], 'validation_reserved'),
            elig_row(fams['mmlu'], 'mmlu', ['mmlu:test:00000'], 'validation_reserved'),
            elig_row(fams['rej'], 'mmlu', ['mmlu:test:00003', 'mmlu:test:00004'], 'validation_reserved'),
            elig_row('family-conf-arc', 'arc', ['arc:test:00000'], 'confirmation_owned_unreserved'),
            elig_row('family-unsel-arc', 'arc', ['arc:test:00002'], 'validation_owned_unreserved'),
            elig_row('family-conf-mmlu', 'mmlu', ['mmlu:test:00001'], 'confirmation_reserved'),
            elig_row('family-unsel-mmlu', 'mmlu', ['mmlu:test:00002'], 'validation_owned_unreserved'),
            elig_row('family-gsm-other', 'gsm8k', ['gsm8k:test:00000', 'gsm8k:test:00001'], 'validation_owned_unreserved')]
    reservations = {'validation': [{'slot': p['validation_queue_slot'], 'queue': 'validation', 'family_id': p['confirmed_family_id'],
                                    'representative_id': p['representative_id']} for p in packets],
                    'confirmation': [{'slot': 1, 'queue': 'confirmation', 'family_id': 'family-conf-mmlu',
                                      'representative_id': 'mmlu:test:00001'}],
                    'automatic_advancement_performed': False}
    review_sha = write(root / 'review.json', '{"synthetic": "review"}')
    roster = dict(U.ROSTER, packets=4, counts={'arc': 1, 'gsm8k': 1, 'mmlu': 1}, rejected_family=fams['rej'],
                  rejected_ids=['mmlu:test:00003', 'mmlu:test:00004'], rejected_packet_id='intake-v2-validation-004',
                  rejected_slot=4, review_path='synthetic/review.json', review_sha256=review_sha)
    pins = {'packets': write(root / 'packets.jsonl', U.jsonl(packets)), 'eligibility': write(root / 'eligibility.jsonl', U.jsonl(elig)),
            'reservations': write(root / 'reservations.json', U.dump(reservations)), 'review': review_sha}
    cfg = {'packets': str(root / 'packets.jsonl'), 'reservations': str(root / 'reservations.json'),
           'eligibility': str(root / 'eligibility.jsonl'), 'review': str(root / 'review.json'),
           'rejections': str(root / 'rejections.json'),
           'rejections_sha256': write(root / 'rejections.json', U.dump(rejection_doc(roster))),
           'contract': str(root / 'contract.json'), 'contract_sha256': write(root / 'contract.json', U.dump(contract_doc(roster))),
           'deps': deps, 'sources': {b: str(p) for b, p in paths.items()}}
    spec = {'roster': roster, 'sources': sources, 'pins': pins}
    write(root / 'world.json', json.dumps({'cfg': cfg, 'spec': spec}))
    return cfg, spec


class StrictJsonAndWrites(unittest.TestCase):
    def test_duplicate_nonfinite_overflow_refused(self):
        for text in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', '{"a":-Infinity}', '{"a":1e999}', '{"a":%d}' % (2 ** 63)):
            with self.assertRaises(U.AuditError):
                U.strict_loads(text, 'case')
        self.assertEqual(U.strict_loads('{"a":[1,2.5]}', 'ok'), {'a': [1, 2.5]})

    def test_jsonl_splits_on_newline_only(self):
        body = '{"q":"a' + chr(0x2028) + 'b"}' + U.NL + '{"q":"c' + chr(0x2029) + 'd"}' + U.NL
        self.assertEqual([r['q'] for r in U.parse_jsonl(body, 'case')], ['a' + chr(0x2028) + 'b', 'c' + chr(0x2029) + 'd'])
        with self.assertRaises(U.AuditError):
            U.parse_jsonl('{"a":1}' + U.NL + U.NL + '{"a":2}' + U.NL, 'case')

    def test_exclusive_writes_never_overwrite(self):
        d = fresh('exclusive')
        U.write_new(d, 'f.json', b'first')
        with self.assertRaises(FileExistsError):
            U.write_new(d, 'f.json', b'second')
        self.assertEqual((d / 'f.json').read_bytes(), b'first')
        with self.assertRaises(U.AuditError):
            U.new_dir(d)


class QualityExtraction(unittest.TestCase):
    def world(self, name, **kw):
        pa, pq, pads, deps = need_arrow(self)
        root = fresh(name)
        cfg, spec = quality_world(pa, pq, root, deps, **kw)
        return pa, pq, pads, root, cfg, spec

    def test_only_selected_keys_returned_and_serialized(self):
        pa, pq, pads, root, cfg, spec = self.world('q-sentinel')
        for path in cfg['sources'].values():
            self.assertEqual(pq.ParquetFile(path).metadata.num_row_groups, 1)
        rec = Recorder(pads)
        result = PQ.extract(dict(cfg, out=str(root / 'out')), spec, opener=rec)
        self.assertEqual((result['key_bearing_records'], result['skipped']), (3, 1))
        blob = b''.join((root / 'out' / n).read_bytes() for n in U.QUALITY_OUTPUTS)
        for sentinel in (b'SENTINEL_UNSEL', b'77777777771', b'77777777772', b'77777777773', b'77777777774',
                         b'90000000001', b'90000000002'):
            self.assertNotIn(sentinel, blob)
        rows = read_jsonl(root / 'out' / 'selected-quality-packets.jsonl')
        keys = {r['packet_id']: r.get('raw_source_key') for r in rows}
        self.assertEqual(keys['intake-v2-validation-001'], {'column': 'answerKey', 'value': 'B'})
        self.assertEqual(keys['intake-v2-validation-002'], {'column': 'answer', 'value': 'SELECTED_GSM_SOLUTION 6 * 7 = 42 #### 42'})
        self.assertEqual(keys['intake-v2-validation-003'], {'column': 'answer', 'value': 2})
        self.assertIsNone(keys['intake-v2-validation-004'])
        self.assertEqual(rows[0]['derived_display']['key_option_text'], 'carbon dioxide')
        meta = [['id', 'question', 'choices'], ['question'], ['question', 'choices', 'subject']]
        self.assertEqual(rec.calls, meta + [meta[0] + ['answerKey'], meta[1] + ['answer'], meta[2] + ['answer']])
        manifest = json.loads((root / 'out' / 'quality-extraction-manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['sources']['mmlu']['selected_row_indices'], [0])
        self.assertEqual(manifest['access_record']['confirmation_keys_returned_or_inspected'], 0)
        self.assertEqual(manifest['access_record']['backend_shared_page_or_row_group_decoding'], 'Possible; not claimed absent')

    def test_wrong_source_and_locator_refused_before_take(self):
        pa, pq, pads, root, cfg, spec = self.world('q-wrong-source')
        rec = Recorder(pads)
        bad = dict(cfg, out=str(root / 'out'), sources=dict(cfg['sources'], arc=cfg['sources']['gsm8k']))
        with self.assertRaisesRegex(U.AuditError, 'source_arc'):
            PQ.extract(bad, spec, opener=rec)
        self.assertEqual(rec.calls, [])
        self.assertFalse((root / 'out').exists())

        def wrong_locator(packets):
            packets[0]['representative']['row_locator']['source_sha256'] = 'f' * 64
        _, _, _, root2, cfg2, spec2 = self.world('q-wrong-locator', tamper=wrong_locator)
        with self.assertRaisesRegex(U.AuditError, 'source locator'):
            PQ.extract(dict(cfg2, out=str(root2 / 'out')), spec2, opener=rec)
        self.assertEqual(rec.calls, [])

    def test_unselected_confirmation_and_rejected_requests_refused_before_take(self):
        pa, pq, pads, root, cfg, spec = self.world('q-guard')
        guard = PQ.select(cfg, spec)['guard']
        self.assertEqual(guard.allow, {'arc': {1}, 'gsm8k': {2}, 'mmlu': {0}})
        rec = Recorder(pads)
        cases = [('mmlu', [0, 1], 'confirmation-owned'), ('arc', [0, 1], 'confirmation-owned'), ('mmlu', [0, 2], 'unselected'),
                 ('mmlu', [0, 3], 'rejected family'), ('mmlu', [0, 0], 'duplicate'), ('mmlu', [0, 9], 'out-of-range'),
                 ('gsm8k', [1, 2], 'unselected'), ('wrong', [0], 'unbound')]
        for b, idx, pattern in cases:
            with self.assertRaisesRegex(U.AuditError, pattern):
                PQ.take(pa, guard, b, cfg['sources'].get(b, cfg['sources']['mmlu']), idx, ['question'], rec, [])
        self.assertEqual(rec.calls, [])

    def test_metadata_mismatch_fails_before_any_key_take(self):
        def wrong_stem(packets):
            packets[2]['representative']['raw_metadata']['question'] = 'A different stem?'
        pa, pq, pads, root, cfg, spec = self.world('q-meta', tamper=wrong_stem)
        rec = Recorder(pads)
        with self.assertRaisesRegex(U.AuditError, 'mmlu:test:00000'):
            PQ.extract(dict(cfg, out=str(root / 'out')), spec, opener=rec)
        self.assertTrue(rec.calls and all('answer' not in c and 'answerKey' not in c for c in rec.calls))
        self.assertFalse((root / 'out').exists())

        def wrong_index(packets):
            packets[0]['representative']['row_locator']['row_index'] = 2
        _, _, _, root2, cfg2, spec2 = self.world('q-rowbind', tamper=wrong_index)
        rec2 = Recorder(pads)
        with self.assertRaisesRegex(U.AuditError, 'does not bind'):
            PQ.extract(dict(cfg2, out=str(root2 / 'out')), spec2, opener=rec2)
        self.assertEqual(rec2.calls, [])

    def test_post_take_misalignment_withholds_key_values(self):
        pa, pq, pads, root, cfg, spec = self.world('q-align', selected_keys={'arc': 'C'})

        def mutate(table):
            i = table.column_names.index('question')
            return table.set_column(i, 'question', pa.array(['tampered'] * table.num_rows))
        with self.assertRaises(U.AuditError) as caught:
            PQ.extract(dict(cfg, out=str(root / 'out')), spec, opener=Recorder(pads, mutate=mutate))
        message = str(caught.exception)
        self.assertIn('key values withheld', message)
        for value in ('SELECTED_GSM_SOLUTION', 'neon', 'carbon dioxide'):
            self.assertNotIn(value, message)
        self.assertFalse((root / 'out').exists())

    def test_roster_rejection_and_no_refill(self):
        pa, pq, pads, root, cfg, spec = self.world('q-roster')
        packets = read_jsonl(cfg['packets'])
        doc = json.loads(Path(cfg['rejections']).read_text(encoding='utf-8'))
        rejection = U.validate_rejections(doc, spec['roster'])
        for field, value in (('replacement', 'mmlu:test:00002'), ('key_values_read', True),
                             ('original_reservation_preserved', False), ('reservation_slot', 3)):
            bad = json.loads(json.dumps(doc))
            bad['rejections'][0][field] = value
            with self.assertRaises(U.AuditError):
                U.validate_rejections(bad, spec['roster'])
        with self.assertRaisesRegex(U.AuditError, 'exactly once'):
            U.build_roster(packets[:3], rejection, dict(spec['roster'], packets=3))
        with self.assertRaisesRegex(U.AuditError, 'counts'):
            U.build_roster(packets, rejection, dict(spec['roster'], counts={'arc': 1, 'gsm8k': 1, 'mmlu': 2}))
        PQ.extract(dict(cfg, out=str(root / 'out')), spec)
        rows = read_jsonl(root / 'out' / 'selected-quality-packets.jsonl')
        skip = rows[3]
        self.assertEqual((skip['status'], skip['member_ids'], skip['key_requested'], skip['key_fields_present'], skip['replacement'],
                          skip['refill']), ('REJECTED_PRE_OUTCOME_SKIPPED', ['mmlu:test:00003', 'mmlu:test:00004'], False, False, None, False))
        self.assertNotIn('raw_source_key', skip)
        self.assertEqual(skip['rejection_receipt']['sha256'], cfg['rejections_sha256'])
        manifest = json.loads((root / 'out' / 'quality-extraction-manifest.json').read_text(encoding='utf-8'))
        self.assertEqual([r['status'] for r in manifest['roster']], ['PENDING_QUALITY_REVIEW'] * 3 + ['REJECTED_PRE_OUTCOME_SKIPPED'])
        self.assertFalse(manifest['automatic_refill'])

    def test_selection_bound_before_and_independent_of_key_values(self):
        _, _, _, r1, c1, s1 = self.world('q-keys-a')
        _, _, _, r2, c2, s2 = self.world('q-keys-b', selected_keys={'arc': 'A', 'gsm8k': 'OTHER #### 7', 'mmlu': 3})
        bound = []
        for root, cfg, spec in ((r1, c1, s1), (r2, c2, s2)):
            sel = PQ.select(cfg, spec)
            bound.append(({b: sorted(v) for b, v in sel['guard'].allow.items()}, [p['packet_id'] for p in sel['selected']]))
            PQ.extract(dict(cfg, out=str(root / 'out')), spec)
        self.assertEqual(bound[0], bound[1])
        man = [json.loads((r / 'out' / 'quality-extraction-manifest.json').read_text(encoding='utf-8')) for r in (r1, r2)]
        for key in ('roster', 'refused_before_take', 'counts'):
            self.assertEqual(man[0][key], man[1][key])
        for b in ('arc', 'gsm8k', 'mmlu'):
            self.assertEqual(man[0]['sources'][b]['id_to_row_index'], man[1]['sources'][b]['id_to_row_index'])

    def test_pending_state_and_standing_holds_retained(self):
        pa, pq, pads, root, cfg, spec = self.world('q-pending')
        PQ.extract(dict(cfg, out=str(root / 'out')), spec)
        rows = read_jsonl(root / 'out' / 'selected-quality-packets.jsonl')
        for r in rows[:3]:
            self.assertEqual(r['quality_review_fields'], U.pending())
            self.assertEqual((r['key_validity'], r['source_family_clearance'], r['quality_status']),
                             ('PENDING', 'PENDING', 'PENDING_ACTUAL_STRONG_REVIEW'))
            self.assertEqual((r['approved'], r['active_partition'], r['proposed_partition'], r['training_enabled'], r['model_calls'],
                              r['wrong_answer_generated']), (False, None, None, False, 0, False))
            self.assertTrue(r['derived_display']['display_only_not_validated'])
        self.assertEqual(rows[2]['standing_state_verbatim']['lineage_hold'], HOLD)
        self.assertEqual(rows[2]['ordered_options'], ['a0', 'b0', 'c0', 'd0'])

    def test_normal_and_optimized_identical_and_no_overwrite(self):
        pa, pq, pads, root, cfg, spec = self.world('q-modes')
        outs = []
        for flags in ([], ['-O']):
            out = root / ('out' + ''.join(flags))
            drive(flags, 'drive_quality', root / 'world.json', out, cfg['deps'])
            outs.append(out)
        for name in U.QUALITY_OUTPUTS:
            self.assertEqual((outs[0] / name).read_bytes(), (outs[1] / name).read_bytes())
        before = (outs[0] / U.QUALITY_OUTPUTS[0]).read_bytes()
        with self.assertRaisesRegex(U.AuditError, 'output exists'):
            PQ.extract(dict(cfg, out=str(outs[0])), spec)
        self.assertEqual((outs[0] / U.QUALITY_OUTPUTS[0]).read_bytes(), before)

    def test_contract_and_pins_enforced(self):
        pa, pq, pads, root, cfg, spec = self.world('q-contract')
        contract = json.loads(Path(cfg['contract']).read_text(encoding='utf-8'))
        contract['selection']['counts']['MMLU'] = 2
        bad_sha = write(root / 'contract-bad.json', U.dump(contract))
        with self.assertRaisesRegex(U.AuditError, 'contract: selection'):
            PQ.extract(dict(cfg, contract=str(root / 'contract-bad.json'), contract_sha256=bad_sha, out=str(root / 'o1')), spec)
        with self.assertRaisesRegex(U.AuditError, 'contract: sha256'):
            PQ.extract(dict(cfg, contract_sha256='0' * 64, out=str(root / 'o2')), spec)
        with self.assertRaisesRegex(U.AuditError, 'packets: sha256'):
            PQ.extract(dict(cfg, out=str(root / 'o3')), dict(spec, pins=dict(spec['pins'], packets='0' * 64)))


class WordTokenizer:
    '''Synthetic whitespace tokenizer standing in for the frozen tokenizer in tests only.'''
    info = {'library': 'synthetic-whitespace-test-tokenizer'}

    def __init__(self, data=None):
        self.pattern = re.compile('[^ ' + U.NL + ']+')

    def encode(self, text):
        found = list(self.pattern.finditer(text))
        return list(range(len(found))), [(m.start(), m.end()) for m in found]

    def counts(self, texts):
        return [len(self.encode(t)[0]) for t in texts]


def unit(*axes):
    v = [0.0] * DIM
    for a in axes:
        v[a] = 1.0
    norm = len(axes) ** 0.5
    return [x / norm for x in v]


def retrieval_world():
    '''Q is a long 400-token query with two scenarios; its suffix window alone reaches TRAIN T1; P2/P3 tie exactly.'''
    q_text = ('Scenario 1 | alpha beta gamma. Scenario 2 | delta epsilon. Which of these is wrong? '
              + ' '.join('f%d' % i for i in range(381)))
    p2_text = ' '.join('g%d' % i for i in range(297))
    rows = [index_row(T1_ID, 'Plants absorb carbon dioxide.', ['true', 'false']), index_row(T2_ID, 'Unrelated train item.', ['x', 'y']),
            index_row(Q_ID, q_text, ['yes', 'no']), index_row(P2_ID, p2_text, ['b', 'a']),
            index_row(P3_ID, 'Short protected item.', ['c', 'd']), index_row(G_ID, 'How many apples remain?', None),
            index_row('mmlu:test:00003', 'Is it wrong to lie?', ['Wrong', 'Not wrong']),
            index_row('mmlu:test:00004', 'Is it wrong to cheat?', ['Wrong', 'Not wrong']),
            index_row(A1_ID, 'Plants absorb which gas?', ['oxygen', 'carbon dioxide'])]
    real_map = [{'parent_id': Q_ID, 'kind': 'fulltext_window', 'token_start': 0, 'token_end': 254, 'original_token_count': 400},
                {'parent_id': Q_ID, 'kind': 'fulltext_window', 'token_start': 146, 'token_end': 400, 'original_token_count': 400},
                {'parent_id': Q_ID, 'kind': 'fulltext_window', 'token_start': 160, 'token_end': 400, 'original_token_count': 400},
                {'parent_id': Q_ID, 'kind': 'scenario_window', 'scenario': 0, 'token_start': 0, 'token_end': 3, 'original_token_count': 3},
                {'parent_id': Q_ID, 'kind': 'scenario_window', 'scenario': 1, 'token_start': 0, 'token_end': 2, 'original_token_count': 2},
                {'parent_id': P2_ID, 'kind': 'fulltext_window', 'token_start': 0, 'token_end': 254, 'original_token_count': 300},
                {'parent_id': P2_ID, 'kind': 'fulltext_window', 'token_start': 46, 'token_end': 300, 'original_token_count': 300}]
    syn_map = [{'parent_id': 'audit_fixture:long:A', 'kind': 'fulltext_window', 'token_start': 0, 'token_end': 254, 'original_token_count': 300},
               {'parent_id': 'audit_fixture:long:B', 'kind': 'scenario_window', 'scenario': 0, 'token_start': 0, 'token_end': 5,
                'original_token_count': 5}]
    fams = {'q': owned_family('mmlu', 'rq'), 'g': owned_family('gsm8k', 'rg'), 'rej': owned_family('mmlu', 'rr')}
    link = {'counterpart_family_id': 'family-t2', 'counterpart_id': T2_ID, 'counterpart_placement': 'not_candidate_no_allowed_official_test_member',
            'cross_owner_queue': False, 'kind': 'ledger_pair', 'lineage_status': 'existing_candidate_evidence_pending_review',
            'locator': {'path': 'ledger.json', 'pointer': '/pairs/0'},
            'row': {'pair_key': T2_ID + '--' + Q_ID, 'endpoints': [Q_ID, T2_ID], 'live_classes': ['C'],
                    'observation_sources': [{'classification': 'C', 'source': {'path': 'review.json', 'sha256': 'ab' * 32}}]},
            'within_family': False}

    def mem(i, windows=0, truncated=False, links=()):
        row = rows[i]
        return member(row, i + 1, raw_metadata(row, subject='synthetic'), {'row_index': row['pool_index'], 'source_sha256': 'synthetic'},
                      'synthetic', links, windows, truncated)
    packets = [packet(1, 'mmlu', fams['q'], [mem(2, 5, True, [link])], hold=HOLD), packet(2, 'gsm8k', fams['g'], [mem(5)]),
               packet(3, 'mmlu', fams['rej'], [mem(6), mem(7)])]
    elig = [elig_row(fams['q'], 'mmlu', [Q_ID], 'validation_reserved'), elig_row(fams['g'], 'gsm8k', [G_ID], 'validation_reserved'),
            elig_row(fams['rej'], 'mmlu', ['mmlu:test:00003', 'mmlu:test:00004'], 'validation_reserved'),
            elig_row('family-t1', 'arc', [A1_ID, T1_ID], 'excluded'),
            elig_row('family-t2', 'arc', [T2_ID], 'not_candidate_no_allowed_official_test_member'),
            elig_row('family-p2', 'mmlu', [P2_ID], 'confirmation_reserved'),
            elig_row('family-p3', 'mmlu', [P3_ID], 'validation_owned_unreserved')]
    roster = dict(U.ROSTER, packets=3, counts={'mmlu': 1, 'gsm8k': 1}, rejected_family=fams['rej'],
                  rejected_ids=['mmlu:test:00003', 'mmlu:test:00004'], rejected_packet_id='intake-v2-validation-003', rejected_slot=3,
                  review_path='synthetic/review.json', review_sha256='c' * 64)
    sources = [{'benchmark': 'mmlu', 'split': 'test', 'repository': 'synthetic/mmlu', 'revision': 'rev0', 'file': 'mmlu.parquet',
                'path': 'synthetic', 'sha256': 'e' * 64, 'records': 5},
               {'benchmark': 'arc', 'split': 'train', 'repository': 'synthetic/arc', 'revision': 'rev0', 'file': 'arc-train.parquet',
                'path': 'synthetic', 'sha256': 'd' * 64, 'records': 2}]
    return {'rows': rows, 'map': real_map + syn_map, 'packets': packets, 'elig': elig, 'roster': roster, 'sources': sources,
            'base': [unit(1), unit(7), unit(0), unit(3), unit(5), unit(4), unit(6), unit(6), unit(6, 7)],
            'windows': [unit(0), unit(1), unit(2, 5), unit(0), unit(0), unit(3), unit(2), unit(0), unit(0)],
            'flags': [{'parent_id': Q_ID, 'segment': 2, 'text': '', 'status': 'empty_or_underspecified; manualsourcecheckrequired'}],
            'anchors': [{'id': 'audit_fixture:long:A', 'question': 'synthetic anchor A', 'choices': None},
                        {'id': 'audit_fixture:long:B', 'question': 'synthetic anchor B', 'choices': None}],
            'anchor_windows': {'audit_fixture:long:A': 1, 'audit_fixture:long:B': 1}, 'n_protected': 7}


def write_retrieval_world(root, w, np):
    pins = {'index': write(root / 'identity-index.jsonl', U.jsonl(w['rows'])),
            'window_map': write(root / 'full-window-map.json', U.dump(w['map'])),
            'packets': write(root / 'packets.jsonl', U.jsonl(w['packets'])),
            'eligibility': write(root / 'eligibility.jsonl', U.jsonl(w['elig'])),
            'anchors': write(root / 'anchors.json', U.dump(w['anchors'])), 'sources': write(root / 'sources.json', U.dump(w['sources'])),
            'tokenizer': write(root / 'tokenizer.json', '{"synthetic": "whitespace"}')}
    write(root / 'flags.json', U.dump(w['flags']))
    rej_sha = write(root / 'rejections.json', U.dump(rejection_doc(w['roster'])))
    for name in ('base', 'windows'):
        arr = np.array(w[name], dtype=np.float32) if isinstance(w[name], list) else w[name]
        with open(root / (name + '.npy'), 'xb') as handle:
            np.save(handle, arr)
        pins[name] = U.sha_bytes((root / (name + '.npy')).read_bytes())
    spec = dict(RV.SPEC, roster=w['roster'], n_index=len(w['rows']), n_protected=w['n_protected'], n_windows=len(w['map']), dim=DIM,
                top_k=4, anchor_windows=w['anchor_windows'], pins=pins)
    cfg = {'index': str(root / 'identity-index.jsonl'), 'window_map': str(root / 'full-window-map.json'),
           'flags': str(root / 'flags.json'), 'anchors': str(root / 'anchors.json'), 'tokenizer': str(root / 'tokenizer.json'),
           'packets': str(root / 'packets.jsonl'), 'eligibility': str(root / 'eligibility.jsonl'),
           'rejections': str(root / 'rejections.json'), 'sources': str(root / 'sources.json'),
           'base': str(root / 'base.npy'), 'windows': str(root / 'windows.npy')}
    return cfg, spec, rej_sha


def plan_world(root, w, np):
    cfg, spec, rej_sha = write_retrieval_world(root, w, np)
    RV.plan_request(dict(cfg, out=str(root / 'plan'), rejections_sha256=rej_sha, verify_coverage=True), spec, WordTokenizer)
    req = root / 'plan' / 'retrieval-request-manifest.json'
    return dict(cfg, request=str(req), request_sha256=U.sha_bytes(req.read_bytes()), local_cpu=True), spec


class Retrieval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not RETRIEVAL:
            return
        import numpy as np
        cls.np = np
        cls.root = fresh('r-main')
        cls.cfg, cls.spec = plan_world(cls.root, retrieval_world(), np)
        RV.run_retrieval(dict(cls.cfg, out=str(cls.root / 'run')), cls.spec, WordTokenizer)
        cls.rows = {r['query_id']: r for r in read_jsonl(cls.root / 'run' / 'retrieval-review-packets.jsonl')}
        cls.manifest = json.loads((cls.root / 'run' / 'retrieval-manifest.json').read_text(encoding='utf-8'))
        write(cls.root / 'world.json', json.dumps({'cfg': cls.cfg, 'spec': cls.spec}))

    def setUp(self):
        if not RETRIEVAL:
            self.skipTest('retrieval scope not requested')

    def plan_fails(self, name, mutate, pattern):
        w = retrieval_world()
        mutate(w)
        root = fresh(name)
        cfg, spec, rej_sha = write_retrieval_world(root, w, self.np)
        with self.assertRaisesRegex(U.AuditError, pattern):
            RV.plan_request(dict(cfg, out=str(root / 'plan'), rejections_sha256=rej_sha, verify_coverage=True), spec, WordTokenizer)
        self.assertFalse((root / 'plan').exists())

    def run_fails(self, name, mutate, pattern, after_plan=None):
        w = retrieval_world()
        mutate(w)
        root = fresh(name)
        cfg, spec = plan_world(root, w, self.np)
        if after_plan:
            cfg = after_plan(root, cfg)
        with self.assertRaisesRegex(U.AuditError, pattern):
            RV.run_retrieval(dict(cfg, out=str(root / 'run')), spec, WordTokenizer)
        self.assertTrue((root / 'run' / 'failure.json').exists())
        self.assertFalse((root / 'run' / 'retrieval-review-packets.jsonl').exists())

    def test_train_reference_included_and_long_suffix_window_only_winner(self):
        self.assertEqual(WordTokenizer().counts([RV.serialize(self.rows[Q_ID]['query']['id'] and retrieval_world()['rows'][2]['question'], ['yes', 'no'])]), [400])
        q = self.rows[Q_ID]
        top = q['top_candidates'][0]
        self.assertEqual((top['parent_id'], top['endpoint']['train'], top['similarity']), (T1_ID, True, 1.0))
        qv = q['query_views'][top['winning_query_view']]
        self.assertEqual((qv['kind'], qv['token_interval']), ('fulltext_window', [146, 400]))
        self.assertTrue(qv['text_span'].startswith('f130') and qv['text_span'].endswith('yes'))
        self.assertNotEqual(top['winning_query_view'], 0)
        rv = top['winning_reference_view']
        self.assertEqual((rv['matrix'], rv['row'], rv['historical_protected_view_index']), (RV.BASE_MATRIX, 0, None))
        self.assertEqual(q['reference_population']['train_rows_included'], 2)

    def test_max_over_query_and_reference_views_dedup_and_canonical_ties(self):
        top = self.rows[Q_ID]['top_candidates']
        ids = [c['parent_id'] for c in top]
        self.assertEqual(ids, [T1_ID, P2_ID, P3_ID, A1_ID])
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(top[1]['similarity'], top[2]['similarity'])
        self.assertEqual(self.rows[Q_ID]['query_views'][top[1]['winning_query_view']]['token_interval'], [160, 400])
        rv = top[1]['winning_reference_view']
        self.assertEqual((rv['matrix'], rv['row'], rv['token_interval'], rv['historical_protected_view_index']),
                         (RV.WINDOW_MATRIX, 6, [46, 300], 15))
        self.assertTrue(rv['text_span'].startswith('g46'))
        self.assertEqual(top[3]['similarity'], 0.0)

    def test_self_exclusion_and_other_family_members_kept(self):
        q = self.rows[Q_ID]
        self.assertNotIn(Q_ID, [c['parent_id'] for c in q['top_candidates'] + q['known_link_candidates']])
        self.assertEqual(q['self_exclusion'], {'parent_id': Q_ID, 'excluded_reference_views': 6})
        np = self.np
        ref = np.array([unit(0), unit(0), unit(1)], dtype=np.float32)
        uniq, inverse = np.unique(ref, axis=0, return_inverse=True)
        ranked = RV.rank_query(np, uniq.astype(np.float64), inverse.reshape(-1), np.array([0, 1, 2]), ref[:1].astype(np.float64), 0)
        self.assertEqual([c for c, _, _, _ in ranked], [1, 2])
        self.assertEqual(ranked[0][1], 1.0)

    def test_synthetic_windows_separate_and_unscored(self):
        inv = self.manifest['synthetic_inventory']
        self.assertEqual([(s['window_map_index'], s['historical_protected_view_index'], s['scored'], s['real_family']) for s in inv],
                         [(7, 16, False, False), (8, 17, False, False)])
        for row in self.rows.values():
            for c in row['top_candidates'] + row['known_link_candidates']:
                self.assertFalse(c['parent_id'].startswith('audit_fixture'))
        self.assertEqual(self.manifest['reference_population']['reference_views'], 16)
        self.assertEqual(self.manifest['reference_population']['synthetic_windows_scored'], 0)

    def test_known_links_prior_judgments_family_content_and_standing_state(self):
        q = self.rows[Q_ID]
        extra = q['known_link_candidates']
        self.assertEqual([(c['parent_id'], c['rank'], c['full_rank']) for c in extra], [(T2_ID, None, 5)])
        pj = extra[0]['prior_pair_judgments'][0]
        self.assertTrue(pj['pair_key_exact'])
        self.assertFalse(pj['automatic_clearance'])
        self.assertTrue(pj['reuse'].startswith('NOT_APPLIED'))
        t1 = q['top_candidates'][0]
        self.assertFalse(t1['within_query_confirmed_family'])
        self.assertEqual([(m['id'], m['ordered_options']) for m in t1['other_family_member_content']], [(A1_ID, ['oxygen', 'carbon dioxide'])])
        self.assertIn(U.sha_text('Plants absorb which gas?'), q['stems'])
        self.assertEqual(t1['endpoint']['family_placement'], 'excluded')
        self.assertEqual(q['top_candidates'][1]['endpoint']['family_placement'], 'confirmation_reserved')
        self.assertEqual(q['standing_state_verbatim']['lineage_hold'], HOLD)
        self.assertEqual(len(q['known_links_verbatim']), 1)
        self.assertEqual(q['query']['source_extraction_flags'][0]['segment'], 2)
        self.assertEqual((q['source_family_clearance'], q['quality_review_fields'], q['approved'], q['model_calls'],
                          q['training_enabled'], q['active_partition'], q['similarity_threshold']),
                         ('PENDING', U.pending(), False, 0, False, None, None))

    def test_coverage_recorded_explicitly_per_query(self):
        self.assertEqual(self.rows[Q_ID]['coverage'], {
            'whole_text_token_count': 400, 'base_payload_interval': [0, 254], 'base_truncated': True,
            'whole_text_coverage': 'fulltext_window_union', 'fulltext_intervals': [[0, 254], [146, 400], [160, 400]],
            'scenarios': [{'scenario': 0, 'token_count': 3, 'intervals': [[0, 3]], 'complete': True},
                          {'scenario': 1, 'token_count': 2, 'intervals': [[0, 2]], 'complete': True}], 'complete': True})
        g = self.rows[G_ID]['coverage']
        self.assertEqual((g['whole_text_coverage'], g['base_truncated'], g['fulltext_intervals']), ('whole_record_base_payload', False, []))
        self.assertTrue(all(s['coverage_complete'] for s in self.manifest['queries']))
        self.assertEqual([v['kind'] for v in self.rows[Q_ID]['query_views']],
                         ['whole_record_base'] + ['fulltext_window'] * 3 + ['scenario_window'] * 2)

    def test_rejected_family_skipped_without_refill(self):
        self.assertEqual(sorted(self.rows), [G_ID, Q_ID])
        self.assertEqual([r['status'] for r in self.manifest['roster']],
                         ['PENDING_SELECTED_QUERY_RETRIEVAL'] * 2 + ['REJECTED_PRE_OUTCOME_SKIPPED'])
        skip = self.manifest['skipped'][0]
        self.assertEqual((skip['member_ids'], skip['retrieval_queried'], skip['replacement'], skip['refill']),
                         (['mmlu:test:00003', 'mmlu:test:00004'], False, None, False))

    def test_unknown_and_synthetic_endpoints_fail_closed(self):
        def set_parent(k, pid):
            def mutate(w):
                w['map'][k]['parent_id'] = pid
            return mutate
        self.plan_fails('r-anchor-in-real', set_parent(0, 'audit_fixture:long:A'), 'unknown or non-protected real parent')
        self.plan_fails('r-unknown-real', set_parent(0, 'mmlu:test:99999'), 'unknown or non-protected real parent')
        self.plan_fails('r-train-parent', set_parent(0, T1_ID), 'unknown or non-protected real parent')
        self.plan_fails('r-unknown-synthetic', set_parent(7, 'audit_fixture:long:C'), 'unknown endpoint')

        def bad_flag(w):
            w['flags'][0]['parent_id'] = 'mmlu:test:99999'
        self.plan_fails('r-bad-flag', bad_flag, 'unknown endpoint')

        def bad_link(w):
            w['packets'][0]['family']['members'][0]['existing_links'][0]['counterpart_id'] = 'arc:train:99999'
        self.run_fails('r-bad-link', bad_link, 'unknown endpoint')

    def test_missing_shifted_or_miscounted_cached_views_fail(self):
        def drop(w):
            del w['map'][2]

        def swap(w):
            w['map'][0], w['map'][1] = w['map'][1], w['map'][0]

        def shrink(w):
            w['map'][1]['token_end'] = 399

        def recount(w):
            w['packets'][0]['family']['members'][0]['retrieval_rows']['full_window_views'] = 4

        def untruncate(w):
            w['packets'][0]['family']['members'][0]['retrieval_rows']['question_encoding_truncated'] = False

        def reline(w):
            w['packets'][0]['family']['members'][0]['identity_index']['locator']['line'] = 2
        for name, mutate, pattern in (('r-drop', drop, 'reconstruction'), ('r-swap', swap, 'reconstruction'),
                                      ('r-interval', shrink, 'reconstruction'), ('r-count', recount, 'window count'),
                                      ('r-trunc', untruncate, 'truncation flag'), ('r-line', reline, 'identity row/locator')):
            self.plan_fails(name, mutate, pattern)

    def test_coverage_function_refuses_gaps(self):
        def w(s, e, n, kind='fulltext_window', sc=None):
            out = {'parent_id': 'x', 'kind': kind, 'token_start': s, 'token_end': e, 'original_token_count': n}
            if kind == 'scenario_window':
                out['scenario'] = sc
            return out
        for n, scenes, windows in ((400, [], [w(0, 254, 400), w(300, 400, 400)]), (100, [], [w(0, 100, 100)]), (300, [], []),
                                   (10, [(0, 5)], []), (10, [], [w(0, 3, 3, 'scenario_window', 0)]),
                                   (10, [(0, 5)], [w(0, 4, 5, 'scenario_window', 0)])):
            with self.assertRaises(U.AuditError):
                RV.coverage('x', n, scenes, windows)
        self.assertTrue(RV.coverage('x', 300, [(0, 5)], [w(0, 254, 300), w(46, 300, 300), w(0, 5, 5, 'scenario_window', 0)])['complete'])

    def test_npy_cache_validation(self):
        np = self.np

        def nan(w):
            w['base'] = np.array(w['base'], dtype=np.float32)
            w['base'][3, 0] = np.nan

        def shape(w):
            w['windows'] = w['windows'][:-1]

        def f64(w):
            w['base'] = np.array(w['base'], dtype=np.float64)

        def pickled(w):
            w['base'] = np.array([{'not': 'numeric'}], dtype=object)

        def scaled(w):
            w['base'] = [[2 * x for x in v] for v in w['base']]
        for name, mutate, pattern in (('r-nan', nan, 'non-finite'), ('r-shape', shape, 'shape'), ('r-f64', f64, 'float32'),
                                      ('r-pickle', pickled, 'plain numeric'), ('r-norm', scaled, 'unit-normalised')):
            self.run_fails(name, mutate, pattern)

        def swap_file(root, cfg):
            other = root / 'other-base.npy'
            with open(other, 'xb') as handle:
                np.save(handle, np.array(retrieval_world()['base'], dtype=np.float32)[::-1].copy())
            return dict(cfg, base=str(other))
        self.run_fails('r-sha', lambda w: None, 'base: sha256', after_plan=swap_file)

    def test_request_code_pins_and_staging_bound(self):
        root = fresh('r-request')
        cfg, spec = plan_world(root, retrieval_world(), self.np)
        with self.assertRaisesRegex(U.AuditError, 'request: sha256'):
            RV.run_retrieval(dict(cfg, request_sha256='0' * 64, out=str(root / 'o1')), spec, WordTokenizer)
        req = json.loads(Path(cfg['request']).read_text(encoding='utf-8'))
        edits = (('code', lambda r: r['code'].update({'retrieve_views.py': '0' * 64}), 'running code differs'),
                 ('pins', lambda r: r['pins'].update({'index': '0' * 64}), 'pin for index'),
                 ('queries', lambda r: r['queries'][0].update({'query_views': 1}), 'query views differ'))
        for name, edit, pattern in edits:
            bad = json.loads(json.dumps(req))
            edit(bad)
            sha = write(root / ('request-%s.json' % name), U.dump(bad))
            with self.assertRaisesRegex(U.AuditError, pattern):
                RV.run_retrieval(dict(cfg, request=str(root / ('request-%s.json' % name)), request_sha256=sha,
                                      out=str(root / ('o-' + name))), spec, WordTokenizer)
        write(root / 'selected-quality-packets.jsonl', Path(cfg['packets']).read_bytes())
        with self.assertRaisesRegex(U.AuditError, 'never retrieval inputs'):
            RV.run_retrieval(dict(cfg, packets=str(root / 'selected-quality-packets.jsonl'), out=str(root / 'o-staged')), spec, WordTokenizer)
        self.assertFalse((root / 'o-staged').exists())
        if not os.environ.get('SLURM_JOB_ID'):
            with self.assertRaisesRegex(U.AuditError, 'compute allocation'):
                RV.run_retrieval(dict(cfg, local_cpu=False, out=str(root / 'o-login')), spec, WordTokenizer)

    def test_deterministic_normal_optimized_and_no_overwrite(self):
        outs = []
        for flags in ([], ['-O']):
            out = self.root / ('drive' + ''.join(flags))
            drive(flags, 'drive_retrieval', self.root / 'world.json', out, os.environ.get('AUDIT_PREP_DEPS'))
            outs.append(out)
        for name in ('retrieval-review-packets.jsonl', 'retrieval-manifest.json'):
            first = (outs[0] / name).read_bytes()
            self.assertEqual(first, (outs[1] / name).read_bytes())
            self.assertEqual(first, (self.root / 'run' / name).read_bytes())
        before = (outs[0] / 'retrieval-manifest.json').read_bytes()
        with self.assertRaisesRegex(U.AuditError, 'output exists'):
            RV.run_retrieval(dict(self.cfg, out=str(outs[0])), self.spec, WordTokenizer)
        self.assertEqual((outs[0] / 'retrieval-manifest.json').read_bytes(), before)


class RealArtifacts(unittest.TestCase):
    '''Metadata-only checks of the real accepted artifacts; no parquet, key or vector is read.'''

    def setUp(self):
        if not ROOT:
            self.skipTest('AUDIT_PREP_ROOT unset; real metadata-only checks not run')
        self.V = Path(ROOT) / 'projects' / 'authority' / 'validation-20261014'
        self.D = Path(ROOT) / 'projects' / 'authority' / 'development-20261013'
        self.run_dir = self.V / 'intake-v2' / 'run-normal'

    def roster(self, inputs):
        inputs.add('review', self.V / 'intake-v2' / 'scientific-review.json', U.ROSTER['review_sha256'])
        rejection = U.validate_rejections(U.load_json(inputs.add('rejections', self.V / 'pre-outcome-rejections-v1.json', None, observe=True), 'rejections'))
        packets = U.parse_jsonl(U.decode(inputs.add('packets', self.run_dir / 'validation-intake-packets.jsonl', U.COMMON_PINS['packets']), 'packets'), 'packets')
        selected, skipped = U.build_roster(packets, rejection)
        return packets, selected, skipped

    def index_and_map(self, inputs):
        rows, pos, protected = RV.load_index(U.decode(inputs.add('index', self.D / 'identity-index.jsonl', RV.SPEC['pins']['index']), 'index'), RV.SPEC)
        wmap = U.load_json(inputs.add('map', self.D / 'collected' / '2149574' / 'full-window-map.json', RV.SPEC['pins']['window_map']), 'map')
        n_real = RV.check_map(wmap, rows, pos, RV.SPEC)
        by = {}
        for k, w in enumerate(wmap[:n_real]):
            by.setdefault(w['parent_id'], []).append(k)
        return rows, pos, protected, wmap, n_real, by

    def test_real_roster_skip_contract_reservations_and_allowlist(self):
        inputs = U.Inputs()
        packets, selected, skipped = self.roster(inputs)
        self.assertEqual(len(selected), 319)
        self.assertEqual(len({p['confirmed_family_id'] for p in packets}), 320)
        self.assertEqual([p['packet_id'] for p in skipped], ['intake-v2-validation-094'])
        self.assertEqual(sorted(skipped[0]['family']['member_ids']), ['mmlu:test:09100', 'mmlu:test:09165'])
        _, fam_rows = U.load_eligibility(U.decode(inputs.add('eligibility', self.run_dir / 'family-eligibility.jsonl', U.COMMON_PINS['eligibility']), 'e'))
        U.check_placements(packets, fam_rows)
        PQ.check_contract(U.load_json((self.V / 'quality-extraction-contract-v1.json').read_bytes(), 'contract'), PQ.SPEC)
        reservations = U.load_json(inputs.add('reservations', self.run_dir / 'reservations.json', PQ.SPEC['pins']['reservations']), 'r')
        PQ.check_reservations(reservations, packets)
        guard, plan = PQ.selection_plan(selected, skipped, fam_rows, reservations, PQ.SPEC)
        self.assertEqual({b: len(e['indices']) for b, e in plan.items()}, {'arc': 48, 'gsm8k': 64, 'mmlu': 207})
        self.assertEqual(guard.rejected['mmlu'], {9100, 9165})
        for b in plan:
            self.assertFalse(guard.allow[b] & guard.confirmation[b])
        inputs.verify_all()

    def test_real_window_map_and_packet_view_counts(self):
        inputs = U.Inputs()
        packets, selected, _ = self.roster(inputs)
        rows, pos, protected, wmap, n_real, by = self.index_and_map(inputs)
        self.assertEqual(n_real, 4833)
        for p in selected:
            RV.bind_query(p, rows, pos, by, None)
        self.assertEqual(sum(1 for p in packets if by.get(p['representative_id'])), 30)
        self.assertEqual(sum(1 for p in selected if by.get(p['representative_id'])), 29)
        self.assertEqual(sum(1 for p in selected if p['family']['members'][0]['retrieval_rows']['question_encoding_truncated']), 11)

    def test_real_tokenizer_reconstructs_every_real_window(self):
        try:
            import tokenizers  # noqa: F401
        except ImportError:
            self.skipTest('tokenizers not installed in this interpreter; reconstruction runs in the CPU job')
        inputs = U.Inputs()
        packets, selected, _ = self.roster(inputs)
        rows, pos, protected, wmap, n_real, by = self.index_and_map(inputs)
        tok = RV.FrozenTokenizer(inputs.add('tokenizer', self.D / 'encoder' / 'tokenizer.json', RV.SPEC['pins']['tokenizer']))
        lengths = RV.reconstruct(rows, protected, wmap[:n_real], tok)
        for p in selected:
            x = p['representative_id']
            RV.bind_query(p, rows, pos, by, lengths)
            self.assertTrue(RV.coverage(x, lengths[x][0], lengths[x][1], [wmap[k] for k in by.get(x, [])])['complete'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
