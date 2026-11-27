#!/usr/bin/env python3
'''Selected-validation official-key quality packet for audit-prep-v1 (local, read-only on sources, fails closed).

Implements validation-20261014/quality-extraction-contract-v1.json. The accepted intake-v2 roster minus the hash-bound
pre-outcome rejection fixes an exact canonical-ID -> original-row-index allowlist (ARC48/GSM64/MMLU207 = 319) from the
packets alone. Before any key access: every input and each single explicit source parquet is sha256-pinned; the footer
schema is read (metadata only); unselected, rejected, confirmation-owned, duplicate, out-of-range and wrong-source
requests are refused before Dataset.take; stems, ordered choices, source IDs and row-metadata hashes of every source are
verified by a metadata-only take of the same indices. One key take per source (filter None, metadata + key column only)
follows and is re-aligned to that metadata immediately. Only selected rows are converted and serialised; raw keys are
preserved verbatim, the seven quality fields stay PENDING, and no key validity, source clearance, wrong answer,
partition, training or model call is produced. Arrow may decode shared pages/row groups internally; this is disclosed,
never denied. No assert, so normal and -O runs are identical. Output goes to a new directory only; nothing is deleted.
'''
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from shared_util import (AuditError, COMMON_PINS, Inputs, ROSTER, build_roster, canonical, check_placements,  # noqa: E402
                         code_hashes, decode, dump, fail, has, jsonl, keys, load_eligibility, load_json, need, new_dir,
                         parse_jsonl, pending, roster_rows, sha_bytes, skip_record, standing_state, state, tuple_sha,
                         validate_rejections, write_new)

SCHEMA = 'authority-validation-audit-prep-v1-quality'
PYARROW_VERSION = '21.0.0'
CONTRACT_VERSION = 'validation-quality-extraction-contract-v1'
CONTRACT_DECISION = 'ALLOW_SELECTED_ROW_EXTRACTION_WITH_EXPLICIT_BACKEND_DECODING_LIMITATION'
CONTRACT_KEYS = ('version', 'decision', 'selection', 'before_any_key_access', 'read_operation', 'application_boundary',
                 'honest_access_record', 'quality_packet', 'required_tests', 'scope')
SOURCES = {
    'arc': {'sha256': '62f03257e737aed263f55c6abf87c7bb0028a44a6bdd2a26eb1279eb42c1d1e9', 'rows': 1172,
            'repository': 'allenai/ai2_arc', 'revision': '210d026faf9955653af8916fad021475a3f00453',
            'file': 'ARC-Challenge/test-00000-of-00001.parquet', 'metadata': ['id', 'question', 'choices'], 'key': 'answerKey',
            'types': {'id': 'string', 'question': 'string', 'choices': 'struct_text_label', 'answerKey': 'string'}},
    'gsm8k': {'sha256': 'ee7b8da9e381df27b9e3f7758a159ab2bdaa4dbaa910546cbbc47e0cb44e4f59', 'rows': 1319,
              'repository': 'openai/gsm8k', 'revision': '740312add88f781978c0658806c59bc2815b9866',
              'file': 'main/test-00000-of-00001.parquet', 'metadata': ['question'], 'key': 'answer',
              'types': {'question': 'string', 'answer': 'string'}},
    'mmlu': {'sha256': '74a41822ce7d3def56e1682f958469c04642a5336a5ce912fa375fdb90fb25d7', 'rows': 14042,
             'repository': 'cais/mmlu', 'revision': 'c30699e8356da336a370243923dbaf21066bb9fe',
             'file': 'all/test-00000-of-00001.parquet', 'metadata': ['question', 'choices', 'subject'], 'key': 'answer',
             'types': {'question': 'string', 'choices': 'list_string', 'subject': 'string', 'answer': 'integer'}},
}
SPEC = {'roster': ROSTER, 'sources': SOURCES,
        'pins': dict(COMMON_PINS, reservations='02a80b1161c25947fa286b05050dee2b753020b35e0a015f71a123f90642b2d4',
                     review=ROSTER['review_sha256'])}
LIMITS = [
    'Raw keys are serialized only for the selected validation records; confirmation, unselected and rejected-family rows are never key-requested by the application. Arrow may decode shared pages/row groups internally; no claim is made that no other key bytes were decoded in process memory.',
    'Derived display fields (option text for a key, GSM8K text after ####) are display aids only, not key validation, unit decisions or quality acceptance.',
    'All seven quality fields, key validity and source-family clearance remain PENDING until actual strong review; nothing is accepted from keys alone.',
    'Source files are hashed before reading and re-hashed before writing; Dataset.take opens the path, so the binding is hash-before/hash-after rather than an atomic snapshot.',
    'No wrong-answer generation, model call, training, partition, refill or confirmation-key output.']


class Guard:
    '''Exact prevalidated allowlist; every refusal happens before Dataset.take is called.'''

    def __init__(self, allow, rejected, confirmation, rows):
        self.allow, self.rejected, self.confirmation, self.rows = allow, rejected, confirmation, rows

    def check(self, b, indices):
        need(b in self.allow, 'unbound or wrong source %r' % (b,))
        need(isinstance(indices, list) and indices and all(type(i) is int for i in indices), b + ': indices must be a non-empty int list')
        need(len(set(indices)) == len(indices) and indices == sorted(indices), b + ': duplicate or unordered row indices')
        need(all(0 <= i < self.rows[b] for i in indices), b + ': out-of-range row index')
        bad = sorted(set(indices) & self.rejected[b])
        need(not bad, '%s: rows %s belong to the rejected family; no key request' % (b, bad))
        bad = sorted(set(indices) & self.confirmation[b])
        need(not bad, '%s: confirmation-owned rows %s refused before take' % (b, bad))
        bad = sorted(set(indices) - self.allow[b])
        need(not bad, '%s: unselected rows %s refused before take' % (b, bad))
        need(set(indices) == self.allow[b], b + ': request is not the exact selected allowlist')


def check_contract(doc, spec):
    keys(doc, 'contract', CONTRACT_KEYS)
    r = spec['roster']
    total = sum(r['counts'].values())
    need(doc['version'] == CONTRACT_VERSION and doc['decision'] == CONTRACT_DECISION, 'contract: version/decision differ')
    s = doc['selection']
    need(isinstance(s, dict) and s.get('key_bearing_records') == total
         and s.get('counts') == {'ARC': r['counts'].get('arc'), 'GSM': r['counts'].get('gsm8k'), 'MMLU': r['counts'].get('mmlu')}
         and s.get('rejected_family') == r['rejected_family'] and s.get('rejected_ids') == r['rejected_ids']
         and s.get('rejected_keys_requested') is False and s.get('refill') is False and s.get('original_roster_preserved') is True,
         'contract: selection differs from the frozen roster/rejection')
    op = doc['read_operation']
    need(isinstance(op, dict) and op.get('method') == 'Dataset.take' and 'filter' in op and op['filter'] is None,
         'contract: read operation is not Dataset.take with filter None')
    h = doc['honest_access_record']
    need(isinstance(h, dict) and h.get('selected_validation_keys_returned') == total
         and h.get('confirmation_keys_returned_or_inspected') == 0, 'contract: honest access record differs')
    return h


def check_reservations(doc, packets):
    has(doc, 'reservations', ('validation', 'confirmation', 'automatic_advancement_performed'))
    need(doc['automatic_advancement_performed'] is False, 'reservations: automatic advancement recorded')
    v, c = doc['validation'], doc['confirmation']
    need(isinstance(v, list) and isinstance(c, list) and len(v) >= len(packets), 'reservations: malformed queues')
    for p in packets:
        e = v[p['validation_queue_slot'] - 1]
        need(isinstance(e, dict) and e.get('slot') == p['validation_queue_slot'] and e.get('queue') == 'validation'
             and e.get('family_id') == p['confirmed_family_id'] and e.get('representative_id') == p['representative_id'],
             '%s: reservation slot differs from the accepted packet' % p['packet_id'])
    need(not ({e.get('family_id') for e in v} & {e.get('family_id') for e in c}), 'reservations: validation and confirmation families overlap')


def parse_id(x):
    parts = x.split(':') if isinstance(x, str) else []
    need(len(parts) == 3 and parts[2].isdigit(), 'malformed canonical ID %r' % (x,))
    return parts[0], parts[1], int(parts[2])


def selection_plan(selected, skipped, fam_rows, reservations, spec):
    '''Exact ID -> original row index allowlist from the packets; confirmation-owned and rejected rows are forbidden.'''
    srcs = spec['sources']
    confirmation = {b: set() for b in srcs}
    rejected = {b: set() for b in srcs}
    conf_fams = {f for f, r in fam_rows.items() if r['placement'].startswith('confirmation')}
    for e in reservations['confirmation']:
        need(e.get('family_id') in fam_rows, 'confirmation reservation family unknown to the eligibility ledger')
        conf_fams.add(e['family_id'])
    for f in sorted(conf_fams):
        for x in fam_rows[f]['member_ids']:
            b, split, i = parse_id(x)
            if split == 'test' and b in confirmation:
                confirmation[b].add(i)
    for p in skipped:
        for x in p['family']['member_ids']:
            b, split, i = parse_id(x)
            need(split == 'test' and b in rejected, 'rejected member %s is not an official TEST source row' % x)
            rejected[b].add(i)
    plan = {}
    for p in selected:
        x, b = p['representative_id'], p['domain']
        need(b in srcs, x + ': no pinned source for ' + b)
        src, loc = srcs[b], p['representative']['row_locator']
        i = loc.get('row_index')
        need(type(i) is int and x == '%s:test:%05d' % (b, i) and parse_id(x)[2] == i, x + ': row locator does not bind the canonical ID')
        need(loc.get('source_sha256') == src['sha256'] and loc.get('file') == src['file'] and loc.get('repository') == src['repository']
             and loc.get('revision') == src['revision'] and loc.get('official_split') == 'test'
             and loc.get('columns_read') == src['metadata'], x + ': packet source locator differs from the pinned source')
        need(p['family']['members'][0]['identity_index']['row_verbatim'].get('pool_index') == i, x + ': identity pool_index differs from the row locator')
        need(i not in confirmation[b] and i not in rejected[b], x + ': selected row is confirmation-owned or rejected')
        rows = plan.setdefault(b, {})
        need(i not in rows, x + ': duplicate selected source row')
        rows[i] = p
    out = {b: {'indices': sorted(rows), 'packets': [rows[i] for i in sorted(rows)]} for b, rows in plan.items()}
    guard = Guard({b: set(e['indices']) for b, e in out.items()}, rejected, confirmation, {b: srcs[b]['rows'] for b in srcs})
    return guard, out


def select(cfg, spec=SPEC):
    '''Every pre-key binding: input pins, contract, rejection, roster, placements, reservations and the exact allowlist.'''
    pins = spec['pins']
    inputs = Inputs()
    honest = check_contract(load_json(inputs.add('contract', cfg['contract'], cfg['contract_sha256']), 'contract'), spec)
    load_json(inputs.add('review', cfg['review'], pins['review']), 'review')
    rejection = validate_rejections(load_json(inputs.add('rejections', cfg['rejections'], cfg['rejections_sha256']), 'rejections'),
                                    spec['roster'])
    packets = parse_jsonl(decode(inputs.add('packets', cfg['packets'], pins['packets']), 'packets'), 'packets')
    selected, skipped = build_roster(packets, rejection, spec['roster'])
    _, fam_rows = load_eligibility(decode(inputs.add('eligibility', cfg['eligibility'], pins['eligibility']), 'eligibility'))
    check_placements(packets, fam_rows)
    reservations = load_json(inputs.add('reservations', cfg['reservations'], pins['reservations']), 'reservations')
    check_reservations(reservations, packets)
    guard, plan = selection_plan(selected, skipped, fam_rows, reservations, spec)
    return {'inputs': inputs, 'honest': honest, 'rejection': rejection, 'packets': packets, 'selected': selected,
            'skipped': skipped, 'guard': guard, 'plan': plan}


def load_pyarrow(deps):
    try:
        import pyarrow
        import pyarrow.dataset as pads
        import pyarrow.parquet as pq
    except ImportError as exc:
        fail('pyarrow unavailable; put the preserved metadata-deps on PYTHONPATH: %s' % exc)
    module = Path(pyarrow.__file__).resolve()
    need(pyarrow.__version__ == PYARROW_VERSION, 'pyarrow %s is not %s' % (pyarrow.__version__, PYARROW_VERSION))
    need(Path(deps).resolve() in module.parents, 'pyarrow loaded from %s, not the preserved %s' % (module, deps))
    return pyarrow, pq, pads, {'version': pyarrow.__version__, 'module': str(module)}


def type_ok(pa, kind, spec):
    def text(t):
        return pa.types.is_string(t) or pa.types.is_large_string(t)

    def text_list(t):
        return (pa.types.is_list(t) or pa.types.is_large_list(t)) and text(t.value_type)
    if spec == 'string':
        return text(kind)
    if spec == 'integer':
        return pa.types.is_integer(kind)
    if spec == 'list_string':
        return text_list(kind)
    if spec == 'struct_text_label':
        fields = [kind.field(i) for i in range(kind.num_fields)] if pa.types.is_struct(kind) else []
        return sorted(f.name for f in fields) == ['label', 'text'] and all(text_list(f.type) for f in fields)
    fail('unknown column type spec %r' % (spec,))


def introspect(pa, pq, b, path, src):
    '''Footer schema and row counts only; no column data.'''
    pf = pq.ParquetFile(str(path))
    try:
        schema, meta = pf.schema_arrow, pf.metadata
        names = list(schema.names)
        for col, kind in sorted(src['types'].items()):
            need(col in names, '%s: column %r missing from the footer' % (b, col))
            need(type_ok(pa, schema.field(col).type, kind), '%s: column %r has unexpected type %s' % (b, col, schema.field(col).type))
        need(meta.num_rows == src['rows'], '%s: %d rows, pinned %d' % (b, meta.num_rows, src['rows']))
        return {'footer_column_names': names, 'num_rows': meta.num_rows, 'num_row_groups': meta.num_row_groups}
    finally:
        pf.close()


def take(pa, guard, b, path, indices, columns, opener, log):
    guard.check(b, indices)
    dataset = opener(str(path))
    need([str(Path(f).resolve()) for f in dataset.files] == [str(Path(path).resolve())], b + ': dataset is not the single explicit source file')
    table = dataset.take(pa.array(indices, type=pa.int64()), columns=list(columns), filter=None, use_threads=False)
    need(table.num_rows == len(indices) and list(table.column_names) == list(columns), b + ': take did not return exactly the requested rows/columns')
    log.append({'benchmark': b, 'columns': list(columns), 'rows': len(indices), 'filter': None})
    return table


def raw_view(b, rec, where):
    question = rec.get('question')
    need(isinstance(question, str), where + ': question is not a string')
    if b == 'arc':
        ch = rec.get('choices')
        need(isinstance(ch, dict) and sorted(ch) == ['label', 'text'], where + ': ARC choices are not a text/label struct')
        text, label = ch['text'], ch['label']
        need(isinstance(text, list) and isinstance(label, list) and len(text) == len(label)
             and all(isinstance(t, str) for t in text + label) and isinstance(rec.get('id'), str), where + ': bad ARC metadata')
        return {'question': question, 'options': list(text), 'option_labels': list(label), 'source_id': rec['id'], 'subject': None}
    if b == 'mmlu':
        ch = rec.get('choices')
        need(isinstance(ch, list) and all(isinstance(t, str) for t in ch) and isinstance(rec.get('subject'), str), where + ': bad MMLU metadata')
        return {'question': question, 'options': list(ch), 'option_labels': None, 'source_id': None, 'subject': rec['subject']}
    need(b == 'gsm8k', where + ': unexpected benchmark ' + b)
    return {'question': question, 'options': None, 'option_labels': None, 'source_id': None, 'subject': None}


def check_metadata(b, records, entry, src):
    for i, rec, p in zip(entry['indices'], records, entry['packets']):
        x = p['representative_id']
        need(isinstance(rec, dict) and sorted(rec) == sorted(src['metadata']), x + ': metadata take returned unexpected fields')
        view = raw_view(b, rec, x)
        rep, member = p['representative'], p['family']['members'][0]
        irow = member['identity_index']['row_verbatim']
        need(view == rep['raw_metadata'], x + ': source stem/ordered choices/source metadata differ from the accepted packet')
        need(tuple_sha(view['question'], view['options']) == rep['raw_tuple_sha256'], x + ': raw tuple sha256 differs')
        need(sha_bytes(canonical(rec)) == rep['row_metadata_sha256'], x + ': row metadata sha256 differs')
        need(irow.get('question') == view['question'] and irow.get('choices') == view['options']
             and irow.get('source_id') == view['source_id'] and irow.get('pool_index') == i, x + ': identity-index row differs from the source row')
        need(rep.get('id') == x and member['source_metadata'] == {k: v for k, v in rep.items() if k != 'id'},
             x + ': member source metadata differs from the representative')


def key_ok(value, kind):
    return value is None or (isinstance(value, str) if kind == 'string' else type(value) is int)


def display(b, key, raw):
    '''Display aid only; never key validation, unit judgement or quality acceptance.'''
    out = {'display_only_not_validated': True}
    if key is None:
        out['note'] = 'null source key; pending review'
    elif b == 'arc':
        hits = [n for n, label in enumerate(raw['option_labels'] or []) if label == key]
        out.update(key_label=key, label_matches=len(hits), key_option_text=raw['options'][hits[0]] if len(hits) == 1 else None)
    elif b == 'mmlu':
        inside = 0 <= key < len(raw['options'])
        out.update(key_index=key, index_in_range=inside, key_letter='ABCDEFGHIJ'[key] if 0 <= key < 10 else None,
                   key_option_text=raw['options'][key] if inside else None)
    else:
        parts = key.split('####')
        out.update(marker_count=len(parts) - 1, final_answer_after_marker=parts[1].strip() if len(parts) == 2 else None)
    return out


def record(p, b, i, key, src, path):
    rep = p['representative']
    raw = rep['raw_metadata']
    out = {'schema': SCHEMA + '-record', 'packet_id': p['packet_id'], 'validation_queue_slot': p['validation_queue_slot'],
           'confirmed_family_id': p['confirmed_family_id'], 'record_id': p['representative_id'], 'benchmark': b,
           'stem': raw['question'], 'ordered_options': raw['options'], 'option_labels': raw['option_labels'],
           'subject': raw['subject'], 'source_id': raw['source_id'],
           'source_binding': {'path': str(path), 'sha256': src['sha256'], 'repository': src['repository'], 'revision': src['revision'],
                              'file': src['file'], 'official_split': 'test', 'row_index': i, 'metadata_columns': src['metadata'],
                              'key_column': src['key'], 'read': 'Dataset.take of the exact selected indices, filter None'},
           'metadata_match': {'raw_tuple_sha256': rep['raw_tuple_sha256'], 'row_metadata_sha256': rep['row_metadata_sha256'],
                              'identity_index_locator': p['family']['members'][0]['identity_index']['locator'],
                              'verified_before_key_take': True, 'realigned_after_key_take': True},
           'raw_source_key': {'column': src['key'], 'value': key},
           'source_solution': 'embedded verbatim in raw_source_key (GSM8K answer field)' if b == 'gsm8k' else 'not provided by this source file',
           'derived_display': display(b, key, raw), 'quality_review_fields': pending(),
           'quality_status': 'PENDING_ACTUAL_STRONG_REVIEW', 'key_validity': 'PENDING', 'source_family_clearance': 'PENDING',
           'wrong_answer_generated': False, 'standing_state_verbatim': standing_state(p)}
    out.update(state())
    return out


def extract(cfg, spec=SPEC, opener=None):
    out = Path(cfg['out'])
    need(not out.exists() and not out.is_symlink(), 'output exists; use a new path: %s' % out)
    s = select(cfg, spec)
    inputs, guard, plan, srcs = s['inputs'], s['guard'], s['plan'], spec['sources']
    need(isinstance(cfg['sources'], dict) and sorted(cfg['sources']) == sorted(plan),
         'exactly one explicit source file per selected benchmark is required')
    pa, pq, pads, arrow = load_pyarrow(cfg['deps'])
    if opener is None:
        def opener(path):
            return pads.dataset(path, format='parquet')
    sources, log, metas, values = {}, [], {}, {}
    for b in sorted(plan):
        src, path = srcs[b], Path(cfg['sources'][b])
        inputs.add('source_' + b, path, src['sha256'])
        sources[b] = introspect(pa, pq, b, path, src)
        metas[b] = take(pa, guard, b, path, plan[b]['indices'], src['metadata'], opener, log).to_pylist()
        check_metadata(b, metas[b], plan[b], src)
    for b in sorted(plan):  # every source's metadata is bound before the first key column is requested
        src, path = srcs[b], Path(cfg['sources'][b])
        keyed = take(pa, guard, b, path, plan[b]['indices'], src['metadata'] + [src['key']], opener, log)
        need(keyed.select(src['metadata']).to_pylist() == metas[b],
             b + ': selected metadata misaligned immediately after the key take; key values withheld')
        kind = src['types'][src['key']]
        for p, value in zip(plan[b]['packets'], keyed.column(src['key']).to_pylist()):
            need(key_ok(value, kind), '%s: source key has unexpected type %s (value withheld)' % (p['representative_id'], type(value).__name__))
            values[p['representative_id']] = (b, value)
        keyed = None
        sources[b].update({'path': str(path), 'sha256': src['sha256'], 'metadata_columns': src['metadata'], 'key_column': src['key'],
                           'selected_row_indices': plan[b]['indices'],
                           'id_to_row_index': {p['representative_id']: i for i, p in zip(plan[b]['indices'], plan[b]['packets'])}})
    need(len(values) == len(s['selected']), 'selected key count differs from the roster')
    inputs.verify_all()
    rej_sha = inputs.entries['rejections']['sha256']
    skipped_ids = {p['packet_id'] for p in s['skipped']}
    index_of = {p['representative_id']: i for b in plan for i, p in zip(plan[b]['indices'], plan[b]['packets'])}
    rows = []
    for p in s['packets']:
        if p['packet_id'] in skipped_ids:
            row = dict(skip_record(p, s['rejection'], rej_sha), schema=SCHEMA + '-skipped-family')
            row.update(state())
        else:
            x = p['representative_id']
            b, value = values[x]
            row = record(p, b, index_of[x], value, srcs[b], cfg['sources'][b])
        rows.append(row)
    manifest = {'schema': SCHEMA + '-manifest', 'status': 'SELECTED_VALIDATION_KEYS_EXTRACTED_QUALITY_PENDING',
                'contract': {'sha256': inputs.entries['contract']['sha256'], 'honest_access_record_verbatim': s['honest']},
                'access_record': {'selected_validation_keys_returned': len(values), 'confirmation_keys_returned_or_inspected': 0,
                                  'unselected_keys_serialized': 0, 'rejected_family_keys_requested': False, 'take_calls': log,
                                  'filter': None, 'full_answer_column_reads': 0,
                                  'backend_shared_page_or_row_group_decoding': 'Possible; not claimed absent',
                                  'claim': 'Confirmation keys were not exposed to application-level review, outputs or selection decisions.'},
                'code': code_hashes(Path(__file__), HERE / 'shared_util.py'), 'pyarrow': arrow, 'inputs': inputs.listing(),
                'sources': sources,
                'counts': {'families': len(s['packets']), 'key_bearing_records': len(values), 'skipped_families': len(s['skipped']),
                           'by_benchmark': {b: len(e['indices']) for b, e in sorted(plan.items())}},
                'refused_before_take': {'confirmation_owned_rows': {b: len(v) for b, v in sorted(guard.confirmation.items())},
                                        'rejected_rows': {b: sorted(v) for b, v in sorted(guard.rejected.items())}},
                'roster': roster_rows(s['packets'], skipped_ids, 'PENDING_QUALITY_REVIEW'), 'automatic_refill': False,
                'key_validity': 'PENDING', 'source_family_clearance': 'PENDING', 'wrong_answers_generated': False, 'limits': LIMITS}
    manifest.update(state())
    out = new_dir(out)
    digests = {'selected-quality-packets.jsonl': write_new(out, 'selected-quality-packets.jsonl', jsonl(rows))}
    manifest['outputs'] = dict(digests)
    digests['quality-extraction-manifest.json'] = write_new(out, 'quality-extraction-manifest.json', dump(manifest))
    return {'out': str(out), 'sha256': digests, 'records': len(rows), 'key_bearing_records': len(values), 'skipped': len(s['skipped'])}


def parse_sources(values):
    out = {}
    for v in values or []:
        b, sep, path = v.partition('=')
        need(sep == '=' and b and path and b not in out, 'bad or duplicate --source %r; use benchmark=PATH once each' % v)
        out[b] = path
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Selected-validation official-key quality packet (audit-prep-v1).')
    names = ('packets', 'reservations', 'eligibility', 'review', 'rejections', 'contract', 'deps', 'out')
    for name in names:
        ap.add_argument('--' + name, required=True)
    ap.add_argument('--expect-rejections-sha256', required=True)
    ap.add_argument('--expect-contract-sha256', required=True)
    ap.add_argument('--source', action='append', required=True, help='benchmark=PATH for arc, gsm8k and mmlu (single explicit files)')
    a = ap.parse_args(argv)
    try:
        cfg = {k: getattr(a, k) for k in names}
        cfg.update(rejections_sha256=a.expect_rejections_sha256, contract_sha256=a.expect_contract_sha256,
                   sources=parse_sources(a.source))
        result = extract(cfg)
    except AuditError as exc:
        print('FAIL CLOSED: %s' % exc, file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
