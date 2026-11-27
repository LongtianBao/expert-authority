'''Shared fail-closed helpers for audit-prep-v1.

Strict JSON (duplicate keys, non-finite and overflowing numbers refused; JSONL split on the literal newline only),
sha256-pinned inputs re-verified before any output, the frozen 320-family validation roster with its single hash-bound
pre-outcome rejection (skipped, never refilled), and exclusive new-directory/new-file writes. No network, model,
cleanup or deletion. Validation never uses assert, so normal and python -O runs behave identically.
'''
import hashlib
import json
import math
import os
from collections import Counter
from pathlib import Path

NL = chr(10)
INT_LIMIT = 2 ** 63
PACKET_SCHEMA = 'authority-independent-eval-intake-v2-validation-candidate-packet'
REJECTION_SCHEMA = 'validation-pre-outcome-quality-rejections-v1'
OWNER_TEMPLATE = 'authority-independent-eval-owner-v1|20261014|{benchmark}|{family}'
ORDER_TEMPLATE = 'authority-independent-eval-v1|20261014|{family}'
QUALITY_FIELDS = ('ambiguity_missing_premise', 'independently_recomputed_verified_key', 'normative_vs_factual',
                  'rationale_validity_if_available', 'source_asset_family_closure', 'unique_objective_answer', 'units_rounding')
QUALITY_OUTPUTS = ('selected-quality-packets.jsonl', 'quality-extraction-manifest.json')
ROSTER = {
    'packets': 320,
    'counts': {'arc': 48, 'gsm8k': 64, 'mmlu': 207},
    'rejected_family': 'family-19e4c022fb1a1f35a2c6072e',
    'rejected_ids': ['mmlu:test:09100', 'mmlu:test:09165'],
    'rejected_packet_id': 'intake-v2-validation-094',
    'rejected_slot': 94,
    'rejected_disposition': 'REJECT_NORMATIVE_NONOBJECTIVE',
    'review_path': 'projects/authority/validation-20261014/intake-v2/scientific-review.json',
    'review_sha256': 'f2ae8afbedab6c82b1085bf503b88fefa8b3f88c657511efa442beb6b8a80a51',
}
COMMON_PINS = {'packets': '1ce61f4f6b2df205293a00cda1e9bc74de433c34511e72d1f9df4f0da0de8ca7',
               'eligibility': 'a8851f20a1a4e850fed921634986217adc332d4fc2e7996d6b783aeab45cd332'}
PACKET_KEYS = ('schema', 'packet_id', 'validation_queue_slot', 'domain', 'confirmed_family_id', 'owner_queue', 'ownership_sha256',
               'ownership_mod6', 'order_sha256', 'representative_id', 'representative', 'family', 'approved', 'gold_loaded',
               'answer_or_key_text_present', 'wrong_answer_or_rationale_present', 'active_partition', 'proposed_partition',
               'training_enabled', 'training_eligible', 'model_calls', 'quality_review_fields', 'restrictions', 'lineage_hold',
               'quarantine', 'retrieval_status', 'review_receipt_refs', 'rank_in_owned_order', 'reservation_status')
FAMILY_KEYS = ('member_ids', 'members', 'size', 'non_test_member_ids', 'other_official_test_member_ids')
MEMBER_KEYS = ('id', 'benchmark', 'existing_links', 'identity_index', 'retrieval_rows', 'source_metadata',
               'ledger_endpoint_block_verbatim', 'global_quality_decisions', 'quality_annotations', 'quality_context_evidence',
               'prior_gold_review_decision_refs')
ELIGIBILITY_KEYS = ('domain', 'exclusions', 'family_id', 'member_benchmarks', 'member_ids', 'non_test_member_ids',
                    'other_official_test_member_ids', 'pending', 'placement', 'representative_id', 'retained', 'status')
REJECTION_KEYS = ('family_id', 'member_ids', 'packet_id', 'reservation_slot', 'disposition', 'reason', 'key_values_read',
                  'replacement', 'original_reservation_preserved')


class AuditError(Exception):
    '''Fail-closed refusal. Messages name IDs, fields and hashes only, never source key values.'''


def fail(message):
    raise AuditError(message)


def need(condition, message):
    if not condition:
        fail(message)


def _object(pairs):
    out = {}
    for key, value in pairs:
        need(key not in out, 'duplicate JSON key %r' % (key,))
        out[key] = value
    return out


def _constant(name):
    fail('non-finite JSON constant ' + name)


def _float(token):
    value = float(token)
    need(math.isfinite(value), 'non-finite or overflowing JSON number ' + token[:40])
    return value


def _int(token):
    value = int(token)
    need(-INT_LIMIT < value < INT_LIMIT, 'overflowing JSON integer ' + token[:40])
    return value


def decode(data, where):
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError as exc:
        fail('%s: not UTF-8 (%s)' % (where, exc.reason))


def strict_loads(text, where):
    try:
        return json.loads(text, object_pairs_hook=_object, parse_constant=_constant, parse_float=_float, parse_int=_int)
    except AuditError as exc:
        fail('%s: %s' % (where, exc))
    except ValueError as exc:
        fail('%s: invalid JSON: %s' % (where, exc))


def load_json(data, where):
    return strict_loads(decode(data, where), where)


def parse_jsonl(text, where):
    '''Split on the literal newline only; U+2028/U+2029 inside strings stay inside their row.'''
    lines = text.split(NL)
    if lines and lines[-1] == '':
        lines.pop()
    rows = []
    for number, line in enumerate(lines, 1):
        need(line.strip() != '', '%s:%d: blank line' % (where, number))
        rows.append(strict_loads(line, '%s:%d' % (where, number)))
    return rows


def keys(obj, where, required, optional=()):
    need(isinstance(obj, dict), where + ': expected object')
    missing = sorted(set(required) - set(obj))
    extra = sorted(set(obj) - set(required) - set(optional))
    need(not missing and not extra, '%s: missing keys %s, unexpected keys %s' % (where, missing, extra))


def has(obj, where, required):
    need(isinstance(obj, dict), where + ': expected object')
    missing = sorted(set(required) - set(obj))
    need(not missing, '%s: missing keys %s' % (where, missing))


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_text(text):
    return sha_bytes(text.encode('utf-8'))


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def tuple_sha(question, options):
    '''Existing intake raw-tuple hash of the stem and ordered options.'''
    return sha_bytes(json.dumps([question, options], ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def dump(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=1, allow_nan=False) + NL).encode('utf-8')


def jsonl(rows):
    return ''.join(json.dumps(r, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + NL
                   for r in rows).encode('utf-8')


def state():
    return {'approved': False, 'active_partition': None, 'proposed_partition': None, 'training_enabled': False, 'model_calls': 0}


def pending():
    return {f: 'PENDING' for f in QUALITY_FIELDS}


def code_hashes(*paths):
    return {Path(p).name: sha_bytes(Path(p).read_bytes()) for p in paths}


class Inputs:
    '''Every consumed byte is sha256-pinned when read and re-verified before any output is written.'''

    def __init__(self):
        self.entries = {}

    def add(self, role, path, expected, observe=False):
        need(role not in self.entries, 'input role bound twice: ' + role)
        path = Path(path)
        need(path.is_file(), '%s: missing input %s' % (role, path))
        data = path.read_bytes()
        digest = sha_bytes(data)
        need(observe or (isinstance(expected, str) and digest == expected),
             '%s: sha256 %s differs from pinned %s' % (role, digest, expected))
        self.entries[role] = {'role': role, 'path': str(path), 'sha256': digest, 'bytes': len(data)}
        return data

    def verify_all(self):
        for role, e in sorted(self.entries.items()):
            need(sha_bytes(Path(e['path']).read_bytes()) == e['sha256'], 'input changed during the run: ' + role)

    def listing(self):
        return [dict(e, verified_before_and_after=True) for _, e in sorted(self.entries.items())]


def new_dir(path):
    path = Path(path)
    need(not path.exists() and not path.is_symlink(), 'output exists; use a new path: %s' % path)
    need(path.parent.is_dir(), 'output parent directory missing: %s' % path.parent)
    os.mkdir(path)
    return path


def write_new(directory, name, data):
    with open(Path(directory) / name, 'xb') as handle:
        handle.write(data)
    return sha_bytes(data)


def owner_bucket(domain, family):
    digest = sha_text(OWNER_TEMPLATE.format(benchmark=domain, family=family))
    return digest, int(digest, 16) % 6


def validate_rejections(doc, roster=ROSTER):
    keys(doc, 'rejections', ('schema', 'source_review', 'rejections', 'scope', 'model_calls', 'training_enabled'))
    need(doc['schema'] == REJECTION_SCHEMA, 'rejections: unexpected schema')
    need(doc['source_review'] == {'path': roster['review_path'], 'sha256': roster['review_sha256'],
                                  'pointer': '/next_stage_clarifications/1'}, 'rejections: not bound to the accepted scientific review')
    need(type(doc['model_calls']) is int and doc['model_calls'] == 0 and doc['training_enabled'] is False,
         'rejections: model-call/training flags differ')
    need(isinstance(doc['rejections'], list) and len(doc['rejections']) == 1, 'rejections: exactly one declared rejection expected')
    r = doc['rejections'][0]
    keys(r, 'rejections/0', REJECTION_KEYS)
    need((r['family_id'], r['member_ids'], r['packet_id'], r['reservation_slot'], r['disposition'])
         == (roster['rejected_family'], roster['rejected_ids'], roster['rejected_packet_id'], roster['rejected_slot'],
             roster['rejected_disposition']), 'rejections/0: family, members, packet, slot or disposition differ')
    need(r['key_values_read'] is False and r['replacement'] is None and r['original_reservation_preserved'] is True,
         'rejections/0: a key read, replacement or dropped reservation is not allowed (no refill)')
    need(isinstance(r['reason'], str) and r['reason'].strip() != '', 'rejections/0: reason missing')
    return r


def build_roster(packets, rejection, roster=ROSTER):
    '''Accepted slot order; the declared rejected family is skipped with its record kept; no member, slot or refill change.'''
    need(len(packets) == roster['packets'], 'roster: %d packets, expected %d' % (len(packets), roster['packets']))
    selected, skipped, families, ids = [], [], set(), set()
    for slot, p in enumerate(packets, 1):
        w = 'packet slot %d' % slot
        has(p, w, PACKET_KEYS)
        need(p['schema'] == PACKET_SCHEMA and p['validation_queue_slot'] == slot
             and p['packet_id'] == 'intake-v2-validation-%03d' % slot, w + ': schema, slot or packet id differs')
        need(p['owner_queue'] == 'validation' and p['approved'] is False and p['gold_loaded'] is False
             and p['answer_or_key_text_present'] is False and p['wrong_answer_or_rationale_present'] is False
             and p['active_partition'] is None and p['proposed_partition'] is None and p['training_enabled'] is False
             and p['training_eligible'] is False and type(p['model_calls']) is int and p['model_calls'] == 0,
             w + ': state flags differ from the accepted intake')
        need(p['quality_review_fields'] == pending(), w + ': quality fields are not all PENDING')
        fid, rep, domain = p['confirmed_family_id'], p['representative_id'], p['domain']
        need(isinstance(fid, str) and fid not in families, w + ': duplicate or malformed family')
        families.add(fid)
        digest, bucket = owner_bucket(domain, fid)
        need(digest == p['ownership_sha256'] and bucket == 0 and p['ownership_mod6'] == 0
             and sha_text(ORDER_TEMPLATE.format(family=fid)) == p['order_sha256'], w + ': ownership/order hash does not bind the family')
        fam = p['family']
        has(fam, w + '/family', FAMILY_KEYS)
        need(isinstance(fam['members'], list) and fam['member_ids'] == [m.get('id') for m in fam['members']]
             and fam['size'] == len(fam['members']) and isinstance(rep, str) and rep in fam['member_ids']
             and rep == min(fam['member_ids']) and rep.split(':')[0] == domain, w + ': family membership/representative differs')
        for m in fam['members']:
            has(m, w + '/member', MEMBER_KEYS)
            need(m['id'] not in ids, w + ': record in two families ' + str(m['id']))
            ids.add(m['id'])
        if fid == roster['rejected_family']:
            need(p['packet_id'] == rejection['packet_id'] and slot == rejection['reservation_slot']
                 and sorted(fam['member_ids']) == sorted(rejection['member_ids']), w + ': rejected family is not at its receipt slot/members')
            skipped.append(p)
        else:
            need(fam['size'] == 1 and fam['member_ids'] == [rep] and fam['non_test_member_ids'] == []
                 and fam['other_official_test_member_ids'] == [],
                 w + ': selected families must be frozen single-record families (multi-member closure is not implemented here)')
            selected.append(p)
    need(len(skipped) == 1, 'roster: the declared rejected family must appear exactly once (no silent removal or refill)')
    counts = dict(Counter(p['domain'] for p in selected))
    need(counts == roster['counts'], 'roster: selected counts %s differ from %s' % (counts, roster['counts']))
    return selected, skipped


def load_eligibility(text):
    rows, family_of = {}, {}
    for n, r in enumerate(parse_jsonl(text, 'family-eligibility'), 1):
        keys(r, 'family-eligibility:%d' % n, ELIGIBILITY_KEYS)
        need(isinstance(r['family_id'], str) and r['family_id'] not in rows and isinstance(r['placement'], str)
             and isinstance(r['member_ids'], list) and r['member_ids'], 'family-eligibility:%d: bad or duplicate family row' % n)
        rows[r['family_id']] = r
        for x in r['member_ids']:
            need(isinstance(x, str) and x not in family_of, 'family-eligibility:%d: record %r in two families' % (n, x))
            family_of[x] = r['family_id']
    return family_of, rows


def check_placements(packets, fam_rows):
    for p in packets:
        r = fam_rows.get(p['confirmed_family_id'])
        need(r is not None and r['placement'] == 'validation_reserved'
             and sorted(r['member_ids']) == sorted(p['family']['member_ids']),
             '%s: family placement/membership differs from the accepted eligibility ledger' % p['packet_id'])


def standing_state(p):
    m = p['family']['members'][0]
    return {'restrictions': p['restrictions'], 'lineage_hold': p['lineage_hold'], 'quarantine': p['quarantine'],
            'retrieval_status_at_intake': p['retrieval_status'], 'review_receipt_refs': p['review_receipt_refs'],
            'ledger_endpoint_block_verbatim': m['ledger_endpoint_block_verbatim'],
            'global_quality_decisions': m['global_quality_decisions'], 'quality_annotations': m['quality_annotations'],
            'quality_context_evidence': m['quality_context_evidence'],
            'prior_gold_review_decision_refs': m['prior_gold_review_decision_refs']}


def skip_record(p, rejection, rejection_sha256):
    return {'packet_id': p['packet_id'], 'validation_queue_slot': p['validation_queue_slot'],
            'confirmed_family_id': p['confirmed_family_id'], 'member_ids': list(p['family']['member_ids']),
            'representative_id': p['representative_id'], 'domain': p['domain'], 'status': 'REJECTED_PRE_OUTCOME_SKIPPED',
            'disposition': rejection['disposition'], 'reason_verbatim': rejection['reason'],
            'rejection_receipt': {'sha256': rejection_sha256, 'pointer': '/rejections/0'},
            'roster_history': {'rank_in_owned_order': p['rank_in_owned_order'], 'reservation_status': p['reservation_status'],
                               'lineage_hold': p['lineage_hold'], 'quarantine': p['quarantine'], 'restrictions': p['restrictions']},
            'key_requested': False, 'key_fields_present': False, 'retrieval_queried': False, 'replacement': None,
            'refill': False, 'original_reservation_preserved': True}


def roster_rows(packets, skipped_ids, pending_status):
    return [{'validation_queue_slot': p['validation_queue_slot'], 'packet_id': p['packet_id'],
             'confirmed_family_id': p['confirmed_family_id'], 'member_ids': list(p['family']['member_ids']),
             'status': 'REJECTED_PRE_OUTCOME_SKIPPED' if p['packet_id'] in skipped_ids else pending_status} for p in packets]
