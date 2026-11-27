#!/usr/bin/env python3
'''Independent-evaluation candidate intake v2 (read only; fails closed).

v2 repairs v1 per intake-v1/v1-scientific-review.json R1-R4: an exact hash-bound synthetic anchor registry whose candidate and
window rows are preserved as separate fixture evidence (fixture-evidence.json), completion-receipt hashes enforced before output,
full reconciliation of the historical reference-parent order, explicit reviewer lineage holds, and the bound protocol/addendum
full-window retrieval contract. The frozen intake-policy-v1 selection is unchanged.

Bounded metadata/source intake for the Astra intake brief and intake-policy-v1: one lexicographically smallest official-TEST
representative per confirmed-A family, whole-family restriction checks over every baseline record, frozen ownership and order
hashes, family-disjoint validation (<=800) and confirmation (<=4000) candidate reservations, and the first 320 validation
metadata packets (ARC48/GSM64/MMLU208). Every consumed byte (own code/tests, policy, Astra brief, task contract, preserved
pyarrow wheel, source parquet bytes, baselines, ledger, overlays, review receipts and existing retrieval rows) is sha256-frozen
before processing and re-verified at the end. Parquet files are parsed from the frozen bytes with only the policy metadata
columns; answer columns are never requested. No gold, model call, retrieval, generation, admission or partition. Validation
never uses assert, so normal and -O runs behave identically.
'''
import argparse
import hashlib
import html
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

SCHEMA = 'authority-independent-eval-intake-v2'
NL = chr(10)
INT_LIMIT = 2 ** 63
TEST_FILE = 'test_intake.py'
D_DIR = 'development-20261013'
V_DIR = 'validation-20261014'
SEED = 20261014
BENCHMARKS = ('arc', 'gsm8k', 'mmlu')
QUEUES = ('validation', 'confirmation')
OWNER_TEMPLATE = 'authority-independent-eval-owner-v1|20261014|{benchmark}|{confirmed_family_id}'
ORDER_TEMPLATE = 'authority-independent-eval-v1|20261014|{confirmed_family_id}'
NON_EXCLUDING = ('no_completed_bounded_retrieval_coverage', 'official_test_never_training', 'quality_unreviewed')
RETAINED = ('official_test_never_training',)
COVERAGE = 'no_completed_bounded_retrieval_coverage'
BLOCKING = ('atom_family_quarantine', 'diagnostic_permanent_audit_only', 'dimension_pending_B_endpoint',
            'exposure_purpose_unknown_pending', 'independent50_permanent_audit_only', 'late_exposure_direct_audit_only',
            'normalized_hash_collision_unreviewed', 'old_identity_candidate_unresolved', 'old_identity_reviewed_B_or_unresolved',
            'old_source_prefix_link_unresolved', 'original_exposure_lineage', 'overall_B_pair_endpoint',
            'pending_unlocalized_quality_scope', 'possible_source_prefix_group_member', 'quality_blocked_original',
            'scenario_asset_pending', 'source_document_B_pair_endpoint', 'standing_component_quarantine',
            'unresolved_content_conflict_endpoint', 'unresolved_quality_scope_candidate')
QUALITY_PENDING_FIELDS = ('unique_objective_answer', 'independently_recomputed_verified_key', 'units_rounding',
                          'ambiguity_missing_premise', 'normative_vs_factual', 'source_asset_family_closure',
                          'rationale_validity_if_available')
EXPOSURE_KEYS = ('effective_exposed_direct', 'index_exposed_audit_only_verbatim', 'index_exposure_benchmark',
                 'inherited_via_confirmed_A_closure', 'late_direct', 'late_inherited_via_confirmed_A_closure')
ASSIGN_KEYS = ('active_partition', 'admission_state', 'audit_status', 'benchmark', 'confirmed_family_id', 'exposure',
               'family_inherited_reasons', 'family_size', 'id', 'identity_index_pointer', 'official_split',
               'old_provisional_family_candidate', 'original_component_id', 'own_reasons', 'permanent_training_restriction',
               'possible_uses_planning_only', 'proposed_partition', 'quality_followup_pending', 'quality_review',
               'raw_tuple_sha256', 'restricted_use', 'scope_overlay', 'training_eligible')
INDEX_KEYS = ('id', 'benchmark', 'official_split', 'pool_index', 'question', 'choices', 'source_id', 'question_hash',
              'template', 'component_id', 'exposed_audit_only', 'training_eligible', 'training_block_reason', 'partition')
ENDPOINT_BOOL = ('cohort_member', 'exposed_audit_only_verbatim', 'in_atom_quarantine', 'in_diagnostic_permanent_audit_only',
                 'in_standing_component_quarantine', 'independent50_sample_member', 'mcas_reviewed_asset_member')
ENDPOINT_LIST = ('dimension_pending_B_pairs', 'overall_B_block_pairs', 'possible_source_prefix_groups')
COLUMN_TYPES = {'arc': {'id': 'string', 'question': 'string', 'choices': 'struct_text_label'},
                'gsm8k': {'question': 'string'},
                'mmlu': {'question': 'string', 'choices': 'list_string', 'subject': 'string'}}
FORBIDDEN_COLUMN = re.compile('answer|solution|rationale', re.IGNORECASE)
PYARROW_VERSION = '21.0.0'
WHEEL = 'pyarrow-21.0.0-cp313-cp313-macosx_12_0_arm64.whl'
WHEEL_SHA = 'e99310a4ebd4479bcd1964dff9e14af33746300cb014aa4a3781738ac63baf4a'
SUSPICION_SCHEMA = 'authority-independent-eval-lineage-suspicions-v1'
V_FILES = {'policy': 'intake-policy-v1.json', 'brief': 'astra-intake-brief.txt', 'contract': 'task-contract.json',
           'cached': 'cached-preparation-inventory.json', 'pool': 'pool-availability.json',
           'protocol': 'protocol-recommendation-v1.json', 'addendum': 'retrieval-review-addendum-v1.json'}
V_PINNED = {'protocol': 'a69ddf30dd26440db97d07d9790cc0357357a19cd02490a44995d3342bfed597',
            'addendum': 'e296df815191a68e37c5bdbc3d013be4b87cfc9a1160d306a21f7375b83de4c1'}
ANCHOR_IDS = ('audit_fixture:long:A', 'audit_fixture:long:B')
ANCHOR_SHA = '4ebdfc148d3dadc5d14354d1d3d3f7fdad177f517d73c20ded2b34446018a602'
RANKED_PARENTS = 20
TOP20_KEYS = ('training_record_id', 'candidates', 'exact_scene_fallback', 'training_eligible')
CANDIDATE_KEYS = ('parent_id', 'similarity', 'view_index')
WINDOW_KINDS = {'fulltext_window': ('parent_id', 'kind', 'token_start', 'token_end', 'original_token_count'),
                'scenario_window': ('parent_id', 'kind', 'scenario', 'token_start', 'token_end', 'original_token_count')}
RETRIEVAL_EXPECTED = {'training_rows': 8592, 'ranked_candidate_occurrences': 171840, 'real_candidate_occurrences': 171839,
                      'synthetic_candidate_occurrences': 1, 'window_views_total': 4845, 'real_window_views': 4833,
                      'synthetic_window_views': 12, 'synthetic_window_views_by_anchor': {'audit_fixture:long:A': 6, 'audit_fixture:long:B': 6},
                      'protected_original_reference_rows': 16605, 'protected_reference_rows_including_synthetic': 16607,
                      'semantic_top5_rows': 25197, 'exact_scene_fallback_nonempty_rows': 0}
LINEAGE_HOLD_RULE = ('Explicit reviewer-authored suspicions only: a cross-queue pair quarantines both families; otherwise every eligible '
                     'endpoint (same queue, or against an excluded/non-candidate family) is held pending lineage resolution. Ownership, '
                     'order and reservation slots are unchanged; no merge, reshuffle, refill or identity determination.')
RETRIEVAL_GATES = ('Prospective implementation of the bounded selected-query CPU retrieval code, with its own tests and review',
                   'Hash-bound request, query-view and reference-view manifest with verified complete query-token coverage',
                   'Resource check on an approved compute node (never a login node); no GPU or paid API',
                   'Scientific review of the retrieval design and of its candidates before any use')
D_DOCS = {
    'index': 'identity-index.jsonl',
    'sources': 'source-inventory.json',
    'exposure': 'exposure-inventory.json',
    'assign': 'scope-capacity-v1/run-normal/derived-assignments.jsonl',
    'graph_reference': 'scope-capacity-v1/run-normal/graph-reference.json',
    'capacity': 'scope-capacity-v1/run-normal/capacity-summary.json',
    'capacity_inputs': 'scope-capacity-v1/run-normal/input-manifest.json',
    'capacity_review': 'scope-capacity-v1/scientific-review.json',
    'graph': 'graph-dry-run-v1/run-v3-normal/graph.json',
    'inventories': 'graph-dry-run-v1/run-v3-normal/inventories.json',
    'families_v3': 'graph-dry-run-v1/run-v3-normal/families.json',
    'graph_inputs': 'graph-dry-run-v1/run-v3-normal/input-manifest.json',
    'v3_review': 'graph-dry-run-v1/v3-scientific-review.json',
    'late_overlay': 'graph-dry-run-v1/late-exposure-overlay-v1.json',
    'ledger': 'final-ledger-v1/explicit-relation-ledger-v3-normal.json',
    'scope_map': 'quality-scope-v1/individual-scope-map-v1.json',
    'global_review': 'quality-scope-v1/global-scientific-review.json',
    'overlay': 'quality-scope-v1/scope-overlay-v1.json',
    'context': 'quality-scope-v1/global-context-evidence.json',
    'identity_links': 'identity-links.json',
    'lexical': 'lexical-neighbors.json',
    'semantic_manifest': 'semantic-run-manifest.json',
    'semantic_completion': 'collected/2149403/semantic-completion.json',
    'semantic_top5': 'collected/2149403/semantic-top5.json',
    'semantic_pairs': 'collected/2149403/semantic-neighbors.jsonl',
    'window_completion': 'collected/2149574/completion.json',
    'window_map': 'collected/2149574/full-window-map.json',
    'training_top20': 'collected/2149574/training-top20-candidates.jsonl',
    'anchor_manifest': 'duplicate-audit-v2-compat/frozen-manifest.json',
    'anchors': 'duplicate-audit-v2-compat/synthetic-reference-anchors.json',
    'anchor_runner': 'duplicate-audit-v2-compat/run_ranked_audit.py',
    'anchor_fixtures': 'duplicate-audit-v2-compat/fixtures.json',
}
PINNED = {
    'index': '85b3bef86f186dbecac4670d8305c8ecc7929e0dd608769d204d4cfe06de4149',
    'exposure': 'f253489e1d4690e0d104035fc40fc3f8641ca633bf648e51599a5b1419948b1c',
    'assign': 'a4c90934f9f956262cfc7353454d1447186084fe463a24a40e4d56b0ce15368a',
    'graph_reference': '1218a1063c9f8d18995e10b6fbf04441c01a2387c2c57e252dbbcde0b16cdd26',
    'capacity': 'e7159cc14f73974b6e613a8041a054eb2fa4330f6168e4689907b0a041655c22',
    'capacity_inputs': '931aa58129c594dcec436840108c159d4c3e82fa3de8ffcb01b468964dd4b52c',
    'capacity_review': '0f993f0fbb26fcd7e153fcf04cd5b98966ce6bec8a86fe1a265eee674fa1cfcd',
    'graph': 'b293970ac88897ce8fe98da5b08d48b211e902707b4cc6e46c9ade0df978f114',
    'inventories': '4c416e91d1b72555d9c03258fc44309d70a1d66ac4faba9bfb9522cbf5bea5c6',
    'families_v3': '1aeb7635db8742b4961374a3fb448d26d3e092cf1bdbea1e76285442ffb55edd',
    'graph_inputs': '9911c6d5391bf21a50f4f5847b8ab6c89c6f01a796a3e499b411c7b23cae0786',
    'v3_review': '44afaf6cd6cccfee1d983fc12b302d12d7f77514d5c43b666350c63be95d908d',
    'ledger': '27a738c5edaba60a0a222a9de0677129d270da4fe4a6d0eb2f45b9e3c976ad0b',
    'late_overlay': '3231998714eee4a85dc97ef911b93037f10b11258fb34824e599a9f905662b81',
    'scope_map': 'fa55a392bac94990be9c22a9f0260467c1544b899c64c6c1fabef7131e827a60',
    'global_review': 'a676350ee4449202f3eb9b3e2b3bef5fefe9415f6f7637faab58d1fa4330edfa',
    'overlay': '80756d070e3f0b469bb9664d616a59c7d67a257f62301060a495a4a4b66d5857',
    'context': 'ba3afdea692c83b0e2151d4e9d4b7b3afadb4626bcd978a31d3978fa718f939f',
    'anchors': ANCHOR_SHA,
    'anchor_runner': 'bf403a125410e4ca856caa9b6605b9204026995dece25f609ef55954285abc90',
    'anchor_fixtures': '3588975de3480aec44e08a67fe91bac0130a209c0ea9ec416feb9cc87df41176',
    'semantic_pairs': '0e03f53c76e3354e035726d72b355c97b937984888e188f48b4aed95a31c46fe',
    'semantic_top5': '8fa74081525a06b606dd8c509ea78458b39b8db73bbc97f76b9793c9b366cd08',
    'window_map': 'b263c3863cc9702f6e620b63f9ea24b13efc111dd76a8c5ee973a2446e00ec90',
    'training_top20': '84500d3c1d3bfd5fc729423930201293b96297631c7f1e288d1d96a399db167f',
}
JSONL_DOCS = ('assign', 'index', 'semantic_pairs', 'training_top20')
BOUND_ONLY = ('anchor_fixtures', 'anchor_runner', 'exposure', 'families_v3', 'late_overlay', 'semantic_manifest', 'v3_review')
POLICY_KEYS = ('schema', 'purpose', 'seed', 'allowed_official_split', 'allowed_benchmarks', 'representative_rule',
               'ownership_hash_utf8', 'ownership_rule', 'order_hash_utf8', 'order_rule', 'twenty_slot_pattern',
               'candidate_validation_screening_ceiling', 'candidate_confirmation_screening_ceiling',
               'first_validation_intake_packet_count', 'validation_max_domain_slots', 'confirmation_max_domain_slots',
               'first_packet_domain_counts', 'non_exclusion_reasons_retained', 'family_predicate',
               'prior29_pending16_other10_excluded_by_exact_family_ids', 'no_answer_columns_loaded',
               'metadata_columns_by_benchmark', 'no_threshold_or_no_link_clearance', 'new_cross_queue_lineage_rule',
               'pre_outcome_rejection_rule', 'shortage_rule', 'gold_quality_packet_authorized_in_this_builder',
               'active_partition', 'proposed_partition', 'training_eligible', 'training_enabled', 'approved_model_calls')
GATES = [
    'Root and strong scientific review of this builder, its tests and both normal/-O outputs; no adoption from tests.',
    'Already user-authorized next stage (no new permission request): hash-bound official key/solution quality packet for the selected validation records only, requiring its own implementation and review; confirmation gold stays unopened.',
    'Already user-authorized next stage: bounded CPU selected-query retrieval with full-window/scenario query views and top100 distinct parents plus structural links (request emitted here, not submitted); prospective implementation, manifest, resource and scientific gates remain.',
    'All seven quality fields remain PENDING for every packet; unclear or normative items are quarantined at review.',
    'Protocol, loader and manifest gates before any inference; confirmation gold stays unopened.']
LIMITS = [
    'Candidate reservations only: no active or proposed partition, admission, allowlist, training, generation or model call; approvals 0.',
    'Eligibility is mechanical over frozen baseline reasons, exposure flags, identity-index partitions, explicit prior29/pending16/other10 family IDs, standing/late/scenario/source/quality inventories and ledger endpoint blocks. Unknown reasons fail closed. It is not quality or source clearance.',
    'official_test_never_training is retained on every candidate and is not an evaluation exclusion; quality_unreviewed and no_completed_bounded_retrieval_coverage remain pending gates, never cleared.',
    'Existing graph, ledger, 326/323/8 inventory, lexical, semantic and window rows are attached verbatim as candidate evidence. Absence of a row is not clearance; no new threshold, retrieval or neighbour inference was run.',
    'Existing cross-queue candidate links are reported for review only. Reviewer-supplied lineage suspicions quarantine both families when owned by different queues; otherwise every eligible endpoint (same queue, or against an excluded/non-candidate family) carries a pending lineage hold in reservations, ledger, packets and the retrieval request. No reshuffle, backfill, ownership change, family merge or automatic similarity classification.',
    'Only the two exact hash-bound synthetic reference anchors are recognised; their ranked TRAIN candidate and windows are preserved as separate fixture evidence at original line/rank/view/map positions, never as real families or cross-queue relations. Any other unknown endpoint fails closed; no rank is renumbered or backfilled.',
    'semantic-top5 has no legacy completion receipt hash; its current bytes are frozen and its IDs/neighbours validated, without any legacy attestation. exact_scene_fallback lists are preserved separately as historical evidence, not identity judgments.',
    'Embedding caches named by completion receipts are not present locally; their hashes are provenance only, not verified caches.',
    'Quality notes are attached with their recorded scope and disposition and marked pending review; no defect, label or affected ID is inferred from prose.',
    'No answer, key or solution column is requested from any parquet; confirmation reservations carry IDs only.',
    'Pre-outcome rejections may advance only within the same immutable owned order; no automatic advancement is performed here.',
    'If the end-of-run hash check fails after writing, written files are left in place (no deletion) and the run reports FAIL CLOSED.']


class IntakeError(Exception):
    '''Fail-closed refusal.'''


class ShortageError(IntakeError):
    '''Explicit source shortage; never backfilled.'''


def fail(message):
    raise IntakeError(message)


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


def strict_loads(body, where):
    try:
        return json.loads(body, object_pairs_hook=_object, parse_constant=_constant, parse_float=_float, parse_int=_int)
    except IntakeError as exc:
        fail('%s: %s' % (where, exc))
    except ValueError as exc:
        fail('%s: invalid JSON: %s' % (where, exc))


def parse_jsonl(body, where):
    '''Split on the literal newline only; U+2028/U+2029 inside questions stay inside their row.'''
    lines = body.split(NL)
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


def str_list(value, where):
    need(isinstance(value, list) and all(isinstance(v, str) for v in value), where + ': expected a list of strings')
    return value


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def norm(text):
    '''Existing identity-index normalisation (audit_sources.py), reused only to re-verify question_hash.'''
    return ' '.join(re.findall('[a-z0-9]+', text.lower()))


def tuple_sha(question, options):
    return sha_bytes(json.dumps([question, options], ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def family_id(members):
    return 'family-' + sha_bytes(NL.join(sorted(members)).encode('utf-8'))[:24]


def _read_bytes(path):
    need(Path(path).is_file(), 'missing input: %s' % (path,))
    return Path(path).read_bytes()


class Frozen:
    '''Input manifest: every byte sha256-frozen before processing, re-verified on each read and at the end.'''

    def __init__(self, root, reader=None):
        self.root = root
        self.reader = _read_bytes if reader is None else reader
        self.entries = {}
        self.paths = {}
        self.sealed = False

    def add(self, name, role, path, expected=None):
        need(isinstance(name, str) and name, 'invalid input name %r' % (name,))
        need(not self.sealed, 'manifest sealed; cannot add ' + name)
        data = self.reader(path)
        digest = sha_bytes(data)
        need(expected is None or digest == expected, '%s sha256 %s != expected %s' % (name, digest, expected))
        if name in self.entries:
            need(self.entries[name]['sha256'] == digest and self.paths[name] == path, 'input changed or rebound while freezing: ' + name)
        else:
            self.entries[name] = {'path': name, 'sha256': digest, 'bytes': len(data), 'roles': set()}
            self.paths[name] = path
        self.entries[name]['roles'].add(role)
        return data

    def seal(self):
        self.sealed = True

    def read(self, name):
        need(self.sealed and name in self.entries, 'unfrozen input read: %r' % (name,))
        data = self.reader(self.paths[name])
        need(sha_bytes(data) == self.entries[name]['sha256'], 'input changed after freezing: ' + name)
        return data

    def json(self, name):
        return strict_loads(self.read(name).decode('utf-8'), name)

    def sha(self, name):
        need(name in self.entries, 'unfrozen input: %r' % (name,))
        return self.entries[name]['sha256']

    def verify_all(self):
        for name, entry in sorted(self.entries.items()):
            need(sha_bytes(self.reader(self.paths[name])) == entry['sha256'], 'input changed during run: ' + name)

    def listing(self):
        return [dict(e, roles=sorted(e['roles'])) for _, e in sorted(self.entries.items())]


def validate_policy(p, where='policy'):
    keys(p, where, POLICY_KEYS)
    need(p['schema'] == 'authority-independent-evaluation-intake-policy-v1', where + ': unexpected schema')
    need(type(p['seed']) is int and p['seed'] == SEED, where + ': seed is not the frozen 20261014')
    need(p['allowed_official_split'] == 'test' and p['allowed_benchmarks'] == list(BENCHMARKS), where + ': split/benchmarks differ')
    need(p['ownership_hash_utf8'] == OWNER_TEMPLATE and p['order_hash_utf8'] == ORDER_TEMPLATE, where + ': hash templates differ')
    pattern = p['twenty_slot_pattern']
    need(isinstance(pattern, list) and len(pattern) == 20 and dict(Counter(pattern)) == {'arc': 3, 'gsm8k': 4, 'mmlu': 13},
         where + ': twenty-slot pattern is not ARC3/GSM4/MMLU13')
    per = Counter(pattern)
    for total_key, slots_key in (('candidate_validation_screening_ceiling', 'validation_max_domain_slots'),
                                 ('candidate_confirmation_screening_ceiling', 'confirmation_max_domain_slots'),
                                 ('first_validation_intake_packet_count', 'first_packet_domain_counts')):
        total = p[total_key]
        need(type(total) is int and total > 0 and total % 20 == 0, where + ': %s is not a positive multiple of 20' % total_key)
        need(p[slots_key] == {b: per[b] * total // 20 for b in BENCHMARKS}, where + ': %s disagrees with the pattern' % slots_key)
    need((p['candidate_validation_screening_ceiling'], p['candidate_confirmation_screening_ceiling'],
          p['first_validation_intake_packet_count']) == (800, 4000, 320), where + ': caps are not 800/4000/320')
    need(sorted(p['non_exclusion_reasons_retained']) == list(NON_EXCLUDING), where + ': non-exclusion reasons differ')
    need({'answer', 'answerKey'} <= set(str_list(p['no_answer_columns_loaded'], where)), where + ': answer columns not forbidden')
    need(isinstance(p['metadata_columns_by_benchmark'], dict) and sorted(p['metadata_columns_by_benchmark']) == list(BENCHMARKS),
         where + ': metadata column benchmarks differ')
    for b in BENCHMARKS:
        metadata_columns(p, b)
    need(p['prior29_pending16_other10_excluded_by_exact_family_ids'] is True and p['no_threshold_or_no_link_clearance'] is True,
         where + ': exclusion/threshold flags differ')
    need(p['gold_quality_packet_authorized_in_this_builder'] is False and p['active_partition'] is None
         and p['proposed_partition'] is None and p['training_eligible'] is False and p['training_enabled'] is False
         and type(p['approved_model_calls']) is int and p['approved_model_calls'] == 0, where + ': authorization flags differ')
    return p


def metadata_columns(policy, benchmark):
    cols = str_list(policy['metadata_columns_by_benchmark'].get(benchmark), 'policy metadata columns for %s' % benchmark)
    forbidden = set(policy['no_answer_columns_loaded'])
    for col in cols:
        need(col not in forbidden and not FORBIDDEN_COLUMN.search(col),
             'forbidden gold/answer column requested for %s: %r' % (benchmark, col))
    need(benchmark in COLUMN_TYPES and sorted(cols) == sorted(COLUMN_TYPES[benchmark]) and len(set(cols)) == len(cols),
         'metadata columns for %s differ from the reviewed policy' % benchmark)
    return tuple(cols)


def order_sha(policy, fid):
    return sha_bytes(policy['order_hash_utf8'].replace('{confirmed_family_id}', fid).encode('utf-8'))


def ownership(policy, benchmark, fid):
    text = policy['ownership_hash_utf8'].replace('{benchmark}', benchmark).replace('{confirmed_family_id}', fid)
    digest = sha_bytes(text.encode('utf-8'))
    bucket = int(digest, 16) % 6
    return digest, bucket, 'validation' if bucket == 0 else 'confirmation'


def load_pyarrow(root, v):
    try:
        import pyarrow
        import pyarrow.parquet as pq
    except ImportError as exc:
        fail('pyarrow unavailable; set PYTHONPATH to %s/metadata-deps: %s' % (v, exc))
    deps = (root / v / 'metadata-deps').resolve()
    module = Path(pyarrow.__file__).resolve()
    need(pyarrow.__version__ == PYARROW_VERSION, 'pyarrow %s is not %s' % (pyarrow.__version__, PYARROW_VERSION))
    need(deps in module.parents, 'pyarrow loaded from %s, not the preserved %s' % (module, deps))
    return pyarrow, pq, {'version': pyarrow.__version__, 'module': str(module), 'deps_dir': str(deps)}


def type_ok(pa, kind, spec):
    def text(t):
        return pa.types.is_string(t) or pa.types.is_large_string(t)

    def text_list(t):
        return (pa.types.is_list(t) or pa.types.is_large_list(t)) and text(t.value_type)
    if spec == 'string':
        return text(kind)
    if spec == 'list_string':
        return text_list(kind)
    if spec == 'struct_text_label':
        if not pa.types.is_struct(kind):
            return False
        fields = [kind.field(i) for i in range(kind.num_fields)]
        return sorted(f.name for f in fields) == ['label', 'text'] and all(text_list(f.type) for f in fields)
    fail('unknown column type spec %r' % (spec,))


def read_metadata(pa, pq, data, benchmark, policy, where):
    '''Footer schema names are read; table data only for the policy metadata columns (never answer columns).'''
    cols = metadata_columns(policy, benchmark)
    schema = pq.read_schema(pa.BufferReader(data))
    names = list(schema.names)
    for col in cols:
        need(col in names, '%s: metadata column %r missing from footer' % (where, col))
        need(type_ok(pa, schema.field(col).type, COLUMN_TYPES[benchmark][col]),
             '%s: column %r has unexpected type %s' % (where, col, schema.field(col).type))
    table = pq.read_table(pa.BufferReader(data), columns=list(cols))
    need(list(table.column_names) == list(cols), '%s: table columns %r differ from requested %r' % (where, table.column_names, cols))
    return names, table.to_pylist()


def raw_view(benchmark, rec, where):
    question = rec.get('question')
    need(isinstance(question, str), where + ': question is not a string')
    if benchmark == 'arc':
        ch = rec.get('choices')
        need(isinstance(ch, dict) and sorted(ch) == ['label', 'text'], where + ': ARC choices are not a text/label struct')
        text, label = ch['text'], ch['label']
        need(isinstance(text, list) and isinstance(label, list) and len(text) == len(label)
             and all(isinstance(t, str) for t in text + label), where + ': bad ARC choices')
        need(isinstance(rec.get('id'), str), where + ': ARC id is not a string')
        return {'question': question, 'options': list(text), 'option_labels': list(label), 'source_id': rec['id'], 'subject': None}
    if benchmark == 'mmlu':
        ch = rec.get('choices')
        need(isinstance(ch, list) and all(isinstance(t, str) for t in ch), where + ': bad MMLU choices')
        need(isinstance(rec.get('subject'), str), where + ': MMLU subject is not a string')
        return {'question': question, 'options': list(ch), 'option_labels': None, 'source_id': None, 'subject': rec['subject']}
    need(benchmark == 'gsm8k', where + ': unexpected benchmark ' + benchmark)
    return {'question': question, 'options': None, 'option_labels': None, 'source_id': None, 'subject': None}


def verify_sources(pa, pq, parquet, index, assign, policy):
    '''Raw stem plus ordered options must equal the identity index at the exact canonical ID and pool_index.'''
    raw, report = {}, []
    for src, data in parquet:
        b, s = src['benchmark'], src['split']
        cols = metadata_columns(policy, b)
        footer, records = read_metadata(pa, pq, data, b, policy, src['path'])
        need(len(records) == src['records'], '%s: %d rows, inventory says %d' % (src['path'], len(records), src['records']))
        expected = [x for x, (_, r) in index.items() if r['benchmark'] == b and r['official_split'] == s]
        need(len(expected) == len(records), '%s: identity index has %d rows for %s/%s' % (src['path'], len(expected), b, s))
        for i, rec in enumerate(records):
            x = '%s:%s:%05d' % (b, s, i)
            where = '%s row %d' % (src['path'], i)
            need(x in index and x in assign, where + ': no identity-index/assignment row ' + x)
            irow = index[x][1]
            view = raw_view(b, rec, where)
            need(irow['pool_index'] == i, where + ': pool_index mismatch')
            need(irow['question'] == view['question'], where + ': question differs from identity index')
            need(irow['choices'] == view['options'], where + ': ordered options differ from identity index')
            need(irow['source_id'] == view['source_id'], where + ': source id differs from identity index')
            need(irow['question_hash'] == sha_bytes(norm(view['question']).encode('utf-8')), where + ': question hash differs')
            tsha = tuple_sha(view['question'], view['options'])
            need(assign[x][1]['raw_tuple_sha256'] == tsha, where + ': raw tuple sha differs from derived assignment')
            raw[x] = {'raw_metadata': view, 'raw_tuple_sha256': tsha, 'row_metadata_sha256': sha_bytes(canonical(rec)),
                      'row_locator': {'source_path': src['path'], 'source_sha256': src['sha256'], 'repository': src['repository'],
                                      'revision': src['revision'], 'file': src['file'], 'official_split': s, 'row_index': i,
                                      'columns_read': list(cols)}}
        report.append({'benchmark': b, 'split': s, 'path': src['path'], 'sha256': src['sha256'], 'records_verified': len(records),
                       'columns_read': list(cols), 'footer_column_names': footer, 'answer_columns_read': []})
    return raw, report


def load_index(body, where):
    by_id = {}
    for n, row in enumerate(parse_jsonl(body, where), 1):
        w = '%s:%d' % (where, n)
        keys(row, w, INDEX_KEYS)
        need(isinstance(row['id'], str) and isinstance(row['question'], str) and row['training_eligible'] is False,
             w + ': bad id/question/training flag')
        need(row['choices'] is None or (isinstance(row['choices'], list) and all(isinstance(c, str) for c in row['choices'])),
             w + ': bad choices')
        need(type(row['pool_index']) is int and isinstance(row['exposed_audit_only'], bool) and isinstance(row['partition'], str),
             w + ': bad pool_index/exposure/partition')
        need(row['id'] not in by_id, w + ': duplicate id')
        by_id[row['id']] = (n, row)
    return by_id


def load_assignments(body, where, index):
    by_id = {}
    for n, row in enumerate(parse_jsonl(body, where), 1):
        w = '%s:%d' % (where, n)
        keys(row, w, ASSIGN_KEYS)
        need(row['active_partition'] is None and row['proposed_partition'] is None and row['training_eligible'] is False,
             w + ': active/proposed partition or training flag set')
        need(isinstance(row['id'], str) and row['id'] not in by_id, w + ': bad or duplicate id')
        for field in ('own_reasons', 'family_inherited_reasons'):
            str_list(row[field], w + '/' + field)
        keys(row['exposure'], w + '/exposure', EXPOSURE_KEYS)
        need(all(isinstance(v, bool) for v in row['exposure'].values()), w + ': exposure flag is not boolean')
        keys(row['restricted_use'], w + '/restricted_use', ('audit_only_all_active', 'never_training'))
        need(all(isinstance(v, bool) for v in row['restricted_use'].values()), w + ': restricted_use is not boolean')
        need(isinstance(row['quality_followup_pending'], bool) and type(row['family_size']) is int, w + ': bad followup/size')
        ptr = row['identity_index_pointer']
        keys(ptr, w + '/identity_index_pointer', ('line', 'path'))
        need(ptr['path'] == 'identity-index.jsonl' and row['id'] in index and index[row['id']][0] == ptr['line'],
             w + ': identity index pointer does not resolve to the same ID')
        irow = index[row['id']][1]
        need(irow['benchmark'] == row['benchmark'] and irow['official_split'] == row['official_split'], w + ': benchmark/split differ from index')
        by_id[row['id']] = (n, row)
    need(set(by_id) == set(index), where + ': assignments and identity index cover different IDs')
    return by_id


def build_families(assign, graph, reference):
    '''Confirmed-A families exactly as recorded; re-verified as union-find closure of the baseline graph edges.'''
    fams = {}
    for x, (_, row) in assign.items():
        fams.setdefault(row['confirmed_family_id'], []).append(x)
    for fid, members in fams.items():
        members.sort()
        need(family_id(members) == fid, 'family %s does not hash from its members' % fid)
        need(all(assign[x][1]['family_size'] == len(members) for x in members), 'family %s size field differs' % fid)
    keys(graph, 'graph', ('edges', 'edges_by_kind', 'nodes'))
    need(graph['nodes'] == len(assign), 'graph node count differs from assignments')
    parent = {x: x for x in assign}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i, e in enumerate(graph['edges']):
        has(e, 'graph/edges/%d' % i, ('edge_id', 'endpoints', 'kind', 'evidence'))
        need(isinstance(e['endpoints'], list) and len(e['endpoints']) == 2 and all(x in parent for x in e['endpoints']),
             'graph/edges/%d: bad endpoints' % i)
        ra, rb = find(e['endpoints'][0]), find(e['endpoints'][1])
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    roots = {}
    for fid, members in fams.items():
        rs = {find(x) for x in members}
        need(len(rs) == 1, 'family %s is not one graph component' % fid)
        r = rs.pop()
        need(r not in roots, 'graph component spans families %s and %s' % (roots.get(r), fid))
        roots[r] = fid
    has(reference, 'graph reference', ('edges', 'families', 'nodes', 'graph_changed'))
    need(reference['edges'] == len(graph['edges']) and reference['families'] == len(fams) and reference['nodes'] == len(assign)
         and reference['graph_changed'] is False, 'graph reference counts differ')
    return {fid: tuple(m) for fid, m in fams.items()}


def quality_context(docs, assign, names):
    sm, inv = docs['scope_map'], docs['inventories']
    notes, raw = sm['annotations'], inv['quality_notes_verbatim_245']
    smn, invn = names['scope_map'], names['inventories']
    need(len(notes) == 245 and len(raw) == 245 and sm.get('individual_review_count') == 245, smn + ': not exactly 245 annotations')
    ann = {}
    for i, a in enumerate(notes):
        has(a, '%s/annotations/%d' % (smn, i), ('note_index', 'source', 'text_sha256', 'affected_record_ids', 'scope', 'disposition'))
        need(a['note_index'] == i and raw[i].get('text_sha256') == a['text_sha256'] and raw[i].get('source') == a['source'],
             '%s/annotations/%d: does not match raw note %d' % (smn, i, i))
        base = {'note_index': i, 'scope_verbatim': a['scope'], 'disposition_verbatim': a['disposition'],
                'reason_verbatim': a.get('reason'), 'affected_record_ids_complete': a.get('affected_record_ids_complete'),
                'text_sha256': a['text_sha256'], 'note_source': a['source'],
                'scope_map_pointer': {'path': smn, 'pointer': '/annotations/%d' % i},
                'raw_note_pointer': {'path': invn, 'pointer': '/quality_notes_verbatim_245/%d' % i},
                'review_status': 'pending_review', 'label_inferred': False}
        for link in ('affected_record_ids', 'prospective_hold_record_ids'):
            for x in str_list(a.get(link) or [], '%s/annotations/%d/%s' % (smn, i, link)):
                need(x in assign, '%s/annotations/%d: unknown record %r' % (smn, i, x))
                ann.setdefault(x, []).append(dict(base, link=link))
    decisions, context, gold = {}, {}, {}
    for i, d in enumerate(docs['global_review']['decisions']):
        has(d, '%s/decisions/%d' % (names['global_review'], i), ('record_id',))
        decisions.setdefault(d['record_id'], []).append(
            {'pointer': {'path': names['global_review'], 'pointer': '/decisions/%d' % i}, 'decision_verbatim': d})
    for i, r in enumerate(docs['context']['records']):
        ids = list(r.get('priority_family_members_in_context') or []) + [h['id'] for h in r.get('new_hold_locators') or []]
        for x in sorted(set(ids)):
            context.setdefault(x, []).append({'pointer': {'path': names['context'], 'pointer': '/records/%d' % i},
                                              'note_index': r.get('note_index'), 'packet': {'path': r.get('path'), 'sha256': r.get('sha256')},
                                              'quality_hold_extension_verbatim': r.get('quality_hold_extension')})
    g65 = inv['gold_quality_65']
    need(isinstance(g65, dict) and len(g65) == 65, invn + ': gold_quality_65 is not 65 records')
    for x, g in sorted(g65.items()):
        gold[x] = [{'pointer': {'path': invn, 'pointer': '/gold_quality_65/' + x}, 'decision_verbatim': g.get('decision'),
                    'quality_review_verbatim': g.get('quality_review'), 'packet': g.get('packet')}]
    return ann, decisions, context, gold


def restriction_context(docs, assign, names):
    cap, inv, ledger = docs['capacity'], docs['inventories'], docs['ledger']
    fams = {row['confirmed_family_id'] for _, row in assign.values()}
    explicit, flags, endpoint_flags, endpoint_raw = {}, {}, {}, {}
    capn, invn, ledn = names['capacity'], names['inventories'], names['ledger']

    def mark(fid, code, pointer, path=capn):
        need(fid in fams, '%s%s: unknown family %r' % (path, pointer, fid))
        explicit.setdefault(fid, []).append((code, {'path': path, 'pointer': pointer}))

    def flag(x, code, pointer, path=invn, into=flags):
        need(x in assign, '%s%s: unknown record %r' % (path, pointer, x))
        into.setdefault(x, []).append((code, {'path': path, 'pointer': pointer}))
    prior = str_list(cap['bounded_quality_scope']['family_ids'], capn + ' prior29')
    planning = [f['family_id'] for f in cap['development_planning_candidates']['families_list']]
    need(len(prior) == 29 and len(set(prior)) == 29 and sorted(planning) == sorted(prior), capn + ': prior29 planning families differ')
    for fid in prior:
        mark(fid, 'explicit_prior29_planning_family', '/bounded_quality_scope/family_ids')
    pend = cap['pending_unlocalized_scope']
    pend_ids = str_list(pend['family_ids'], capn + ' pending16')
    need(len(set(pend_ids)) == 15 and pend['records'] == 16 and len(pend['entries']) == 16
         and {e['confirmed_family_id'] for e in pend['entries']} == set(pend_ids), capn + ': pending16 is not 16 records in 15 families')
    for fid in pend_ids:
        mark(fid, 'explicit_pending16_family', '/pending_unlocalized_scope/family_ids')
    other = cap['other10_optimistic_targets']['entries']
    need(len(other) == 10 and len({e['confirmed_family_id'] for e in other}) == 10, capn + ': other10 is not 10 families')
    for i, e in enumerate(other):
        mark(e['confirmed_family_id'], 'explicit_other10_family', '/other10_optimistic_targets/entries/%d' % i)
    st = inv['standing']
    need((len(st['atoms']), len(st['components']), len(st['diagnostic']), len(st['independent_members'])) == (6, 134, 16, 51),
         invn + ': standing inventory counts differ from 6/134/16/51')
    for key, code in (('atoms', 'inventory:atom_quarantine'), ('diagnostic', 'inventory:diagnostic_suffix_lineage'),
                      ('independent_members', 'inventory:independent51_member')):
        for x in str_list(st[key], invn + ' standing ' + key):
            flag(x, code, '/standing/' + key)
    comps = set(str_list(st['components'], invn + ' standing components'))
    hit = set()
    for x in sorted(assign):
        cid = assign[x][1]['original_component_id']
        if cid in comps:
            hit.add(cid)
            flag(x, 'inventory:standing_component_quarantine', '/standing/components')
    need(hit == comps, invn + ': some standing components match no record')
    late = inv['late_exposure_confirmed_A_closure']
    need(len(late) == 8, invn + ': late exposure closure is not 8 entries')
    for i, e in enumerate(late):
        pointer = '/late_exposure_confirmed_A_closure/%d' % i
        mark(e['family_id'], 'inventory:late_exposure_confirmed_A_closure', pointer, invn)
        for x in str_list(e['direct'], invn + pointer) + str_list(e['confirmed_A_closure_inherited'], invn + pointer):
            flag(x, 'inventory:late_exposure', pointer)
    need(len(inv['scenario_8']) == 8, invn + ': scenario inventory is not 8 rows')
    for i, e in enumerate(inv['scenario_8']):
        for x in str_list(e['records'], invn + ' scenario'):
            flag(x, 'inventory:scenario_source_asset_pending', '/scenario_8/%d' % i)
    for i, g in enumerate(inv['candidate_constraints_source_prefix_groups']):
        for x in str_list(g['blocked_candidate_members'], invn + ' prefix group'):
            flag(x, 'inventory:possible_source_prefix_group', '/candidate_constraints_source_prefix_groups/%d' % i)
    mcas = str_list(inv['source_assets']['mcas']['members'], invn + ' mcas')
    need(len(mcas) == 10, invn + ': mcas asset is not 10 members')
    for x in mcas:
        flag(x, 'inventory:mcas_reviewed_source_asset', '/source_assets/mcas/members')
    for x in str_list(inv['unresolved_quality_scope']['candidate_query_holds'], invn + ' holds'):
        flag(x, 'inventory:unresolved_quality_scope_candidate_query_hold', '/unresolved_quality_scope/candidate_query_holds')
    for x, block in sorted(ledger['endpoint_blocks'].items()):
        pointer = '/endpoint_blocks/' + x
        where = ledn + ':' + pointer
        has(block, where, ENDPOINT_BOOL + ENDPOINT_LIST)
        endpoint_raw[x] = block
        for k in ENDPOINT_BOOL:
            need(isinstance(block[k], bool), where + ': %s is not boolean' % k)
            if block[k]:
                flag(x, 'ledger_endpoint_block:' + k, pointer, ledn, endpoint_flags)
        for k in ENDPOINT_LIST:
            need(isinstance(block[k], list), where + ': %s is not a list' % k)
            if block[k]:
                flag(x, 'ledger_endpoint_block:' + k, pointer, ledn, endpoint_flags)
        for k in sorted(set(block) - set(ENDPOINT_BOOL) - set(ENDPOINT_LIST) - {'component_id'}):
            if block[k]:
                flag(x, 'ledger_endpoint_unrecognized_field_fail_closed:' + k, pointer, ledn, endpoint_flags)
    ann, decisions, context, gold = quality_context(docs, assign, names)
    return {'explicit': explicit, 'inv_flags': flags, 'endpoint_flags': endpoint_flags, 'endpoint_raw': endpoint_raw,
            'annotations': ann, 'decisions': decisions, 'context': context, 'gold': gold,
            'assign_path': names['assign'], 'index_path': names['index']}


def family_status(fid, members, assign, index, R, policy):
    '''Whole-family predicate over every member; unknown reasons fail closed; pending gates are retained, never cleared.'''
    excl, pending, retained = [], set(), set()

    def ex(code, x, prov):
        excl.append({'code': code, 'record_id': x, 'provenance': prov})
    for code, prov in R['explicit'].get(fid, []):
        ex(code, None, prov)
    for x in members:
        line, row = assign[x]
        at = {'path': R['assign_path'], 'line': line}
        for field in ('own_reasons', 'family_inherited_reasons'):
            for reason in row[field]:
                prov = dict(at, field=field, value=reason)
                if reason in RETAINED:
                    retained.add(reason)
                elif reason in NON_EXCLUDING:
                    pending.add(reason)
                elif reason in BLOCKING:
                    ex('baseline_reason:' + reason, x, prov)
                else:
                    ex('unrecognized_reason_fail_closed:' + reason, x, prov)
        for k in EXPOSURE_KEYS:
            if row['exposure'][k]:
                ex('exposure_flag:' + k, x, dict(at, field='exposure/' + k))
        if row['restricted_use']['audit_only_all_active']:
            ex('restricted_use:audit_only_all_active', x, dict(at, field='restricted_use/audit_only_all_active'))
        quality = row['quality_review']
        if quality == 'unreviewed':
            pending.add('quality_unreviewed')
        elif quality == 'blocked_original':
            ex('quality_review:blocked_original', x, dict(at, field='quality_review'))
        elif quality != 'accepted_original':
            ex('unrecognized_quality_review_fail_closed:%s' % (quality,), x, dict(at, field='quality_review'))
        if row['quality_followup_pending']:
            ex('quality_followup_pending', x, dict(at, field='quality_followup_pending'))
        if row['benchmark'] not in policy['allowed_benchmarks']:
            ex('non_candidate_benchmark_member:' + row['benchmark'], x, dict(at, field='benchmark'))
        iline, irow = index[x]
        ip = {'path': R['index_path'], 'line': iline}
        if irow['partition'] != 'unassigned_blocked':
            ex('prior_identity_index_partition:' + irow['partition'], x, dict(ip, field='partition'))
        if irow['exposed_audit_only']:
            ex('identity_index_exposed_audit_only', x, dict(ip, field='exposed_audit_only'))
        for code, prov in list(R['inv_flags'].get(x, [])) + list(R['endpoint_flags'].get(x, [])):
            ex(code, x, prov)
        for a in R['annotations'].get(x, []):
            pending.add('quality_annotation_pending_review' if a['link'] == 'affected_record_ids' else 'prospective_quality_hold_pending_review')
    tests = sorted(x for x in members if assign[x][1]['official_split'] == policy['allowed_official_split']
                   and assign[x][1]['benchmark'] in policy['allowed_benchmarks'])
    rep = tests[0] if tests else None
    status = 'not_candidate_no_allowed_official_test_member' if rep is None else ('excluded' if excl else 'eligible')
    return {'family_id': fid, 'member_ids': list(members), 'status': status, 'representative_id': rep,
            'domain': None if rep is None else assign[rep][1]['benchmark'],
            'exclusions': sorted(excl, key=canonical), 'pending': sorted(pending), 'retained': sorted(retained),
            'member_benchmarks': sorted({assign[x][1]['benchmark'] for x in members}),
            'non_test_member_ids': [x for x in members if assign[x][1]['official_split'] != 'test'],
            'other_official_test_member_ids': tests[1:]}


def build_ledger(statuses, policy):
    '''Immutable owned orders: domain from the representative, then ownership modulo 6, then frozen order hash.'''
    owned = {b: {q: [] for q in QUEUES} for b in policy['allowed_benchmarks']}
    for fid in sorted(statuses):
        st = statuses[fid]
        if st['status'] != 'eligible':
            continue
        b = st['domain']
        need(b in owned, 'eligible family %s has domain %r' % (fid, b))
        own_sha, bucket, queue = ownership(policy, b, fid)
        owned[b][queue].append({'family_id': fid, 'domain': b, 'representative_id': st['representative_id'],
                                'member_ids': list(st['member_ids']), 'order_sha256': order_sha(policy, fid),
                                'ownership_sha256': own_sha, 'ownership_mod6': bucket, 'owner_queue': queue,
                                'pending': list(st['pending']), 'retained_restrictions': list(st['retained'])})
    for b in owned:
        for q in QUEUES:
            owned[b][q].sort(key=lambda e: (e['order_sha256'], e['family_id'], e['representative_id']))
            for rank, e in enumerate(owned[b][q], 1):
                e['rank_in_owned_order'] = rank
    return owned


def interleave(owned, queue, pattern, total):
    pos = {b: 0 for b in owned}
    out = []
    for k in range(total):
        b = pattern[k % len(pattern)]
        lst = owned[b][queue]
        need(pos[b] < len(lst), 'shortage while interleaving %s/%s' % (queue, b))
        e = lst[pos[b]]
        pos[b] += 1
        need(e['rank_in_owned_order'] == pos[b], 'owned order rank drift')
        out.append({'queue': queue, 'slot': k + 1, 'domain': b, 'family_id': e['family_id'],
                    'representative_id': e['representative_id'], 'rank_in_owned_order': e['rank_in_owned_order'],
                    'status': 'prospective_candidate_reservation', 'quarantine': None, 'lineage_hold': None})
    return out


def reserve(owned, policy):
    caps = {'validation': policy['validation_max_domain_slots'], 'confirmation': policy['confirmation_max_domain_slots']}
    short = {}
    for q in QUEUES:
        for b in BENCHMARKS:
            if len(owned[b][q]) < caps[q][b]:
                short['%s/%s' % (q, b)] = {'eligible_owned_families': len(owned[b][q]), 'required': caps[q][b]}
    if short:
        counts = {b: {q: len(owned[b][q]) for q in QUEUES} for b in BENCHMARKS}
        raise ShortageError('source shortage; no backfill or mixture change: ' +
                            json.dumps({'short': short, 'eligible_owned_counts': counts}, sort_keys=True))
    out = {'validation': interleave(owned, 'validation', policy['twenty_slot_pattern'], policy['candidate_validation_screening_ceiling']),
           'confirmation': interleave(owned, 'confirmation', policy['twenty_slot_pattern'], policy['candidate_confirmation_screening_ceiling'])}
    v = {e['family_id'] for e in out['validation']}
    c = {e['family_id'] for e in out['confirmation']}
    need(not (v & c), 'validation and confirmation reservations share families')
    need(len(v) == len(out['validation']) and len(c) == len(out['confirmation']), 'duplicate family within a queue')
    for q, k in (('validation', 'validation_max_domain_slots'), ('confirmation', 'confirmation_max_domain_slots')):
        need(dict(Counter(e['domain'] for e in out[q])) == policy[k], '%s reservation mix differs from %s' % (q, k))
    first = out['validation'][:policy['first_validation_intake_packet_count']]
    need(dict(Counter(e['domain'] for e in first)) == policy['first_packet_domain_counts'], 'first packet mix differs')
    return out


def next_in_owned_order(owned, domain, queue, after_rank, quarantined=()):
    '''Pre-outcome refill pointer: only the same immutable owned order, skipping quarantine; None means shortage.'''
    blocked = set(quarantined)
    for e in owned[domain][queue][after_rank:]:
        if e['family_id'] not in blocked:
            return e
    return None


def parse_suspicions(doc, where):
    keys(doc, where, ('schema', 'pairs'))
    need(doc['schema'] == SUSPICION_SCHEMA and isinstance(doc['pairs'], list), where + ': unexpected schema')
    for i, p in enumerate(doc['pairs']):
        keys(p, '%s/pairs/%d' % (where, i), ('left_family_id', 'right_family_id', 'evidence'))
        need(isinstance(p['left_family_id'], str) and isinstance(p['right_family_id'], str)
             and isinstance(p['evidence'], dict) and p['evidence'], '%s/pairs/%d: bad pair' % (where, i))
    return doc['pairs']


def apply_lineage_quarantine(reservations, owned, suspicions, families):
    '''Explicit reviewer suspicions only. Cross-queue pairs quarantine both families in place; otherwise every eligible endpoint
    (same queue, or against an excluded/non-candidate family) is held pending lineage resolution. No reshuffle, backfill or merge.'''
    owner = {e['family_id']: (b, q) for b in owned for q in QUEUES for e in owned[b][q]}
    marks, holds, records = {}, {}, []
    for i, s in enumerate(suspicions):
        a, b = s['left_family_id'], s['right_family_id']
        need(a in families and b in families and a != b, 'lineage suspicion %d names unknown or identical families' % i)
        oa, ob = owner.get(a), owner.get(b)
        if oa is not None and ob is not None and oa[1] != ob[1]:
            action = 'quarantined_in_both_queues_no_reshuffle'
            held = []
            for f in (a, b):
                marks.setdefault(f, []).append(i)
        else:
            held = [f for f, o in ((a, oa), (b, ob)) if o is not None]
            for f in held:
                holds.setdefault(f, []).append(i)
            if len(held) == 2:
                action = 'same_queue_pending_lineage_hold_both_endpoints'
            elif held:
                action = 'candidate_to_non_eligible_family_pending_lineage_hold'
            else:
                action = 'no_eligible_endpoint_recorded_pending_review'
        records.append({'index': i, 'left_family_id': a, 'right_family_id': b, 'left_owner': None if oa is None else list(oa),
                        'right_owner': None if ob is None else list(ob), 'evidence': s['evidence'], 'action': action,
                        'held_family_ids': held, 'family_merge': False})
    out = {}
    for q in QUEUES:
        out[q] = []
        for e in reservations[q]:
            e = dict(e)
            if e['family_id'] in marks:
                e['status'] = 'quarantined_cross_queue_lineage'
                e['quarantine'] = {'suspicion_indices': marks[e['family_id']],
                                   'rule': 'quarantine in both candidate queues; reservation and evidence preserved; no reshuffle or cross-phase backfill'}
            if e['family_id'] in holds:
                if e['family_id'] not in marks:
                    e['status'] = 'pending_lineage_resolution_hold'
                e['lineage_hold'] = {'suspicion_indices': holds[e['family_id']], 'rule': LINEAGE_HOLD_RULE}
            out[q].append(e)
    return out, records, sorted(marks), {f: holds[f] for f in sorted(holds)}


def placements(statuses, owned, reservations):
    owner = {e['family_id']: q for b in owned for q in QUEUES for e in owned[b][q]}
    reserved = {q: {e['family_id'] for e in reservations[q]} for q in QUEUES}
    out = {}
    for fid, st in statuses.items():
        if fid in owner:
            q = owner[fid]
            out[fid] = q + ('_reserved' if fid in reserved[q] else '_owned_unreserved')
        else:
            out[fid] = st['status']
    return out, owner


def ledger_payload(p):
    content = p.get('content') or {}
    obs = [{'kind': o.get('kind'), 'classification': o.get('classification'), 'dimension': o.get('dimension'),
            'source': o.get('source'), 'superseded_by': o.get('superseded_by')} for o in content.get('observations') or []]
    return {'pair_key': p['pair_key'], 'endpoints': p['endpoints'], 'blocks': p.get('blocks'), 'resolution': content.get('resolution'),
            'live_classes': content.get('live_classes'), 'observation_sources': obs, 'source_dimension': p.get('source')}


def collect_links(docs, names, S, family_of, owner, place, fixture_ids=()):
    '''Existing keyed rows only; attached for packet members, counted globally for cross-owner-queue reporting.'''
    evidence = {x: [] for x in S}
    counts = {}

    def visit(kind, locator, a, b, payload):
        need(a in family_of and b in family_of, '%s %s: unknown endpoint %r or %r' % (kind, json.dumps(locator, sort_keys=True), a, b))
        if a == b:
            return
        fa, fb = family_of[a], family_of[b]
        c = counts.setdefault(kind, Counter())
        c['rows'] += 1
        if fa != fb and fa in owner and fb in owner:
            c['between_eligible_families'] += 1
            if owner[fa] != owner[fb]:
                c['cross_owner_queue'] += 1
                if place[fa] == owner[fa] + '_reserved' and place[fb] == owner[fb] + '_reserved':
                    c['cross_reserved_queues'] += 1
        for x, y in ((a, b), (b, a)):
            if x in S:
                fx, fy = family_of[x], family_of[y]
                evidence[x].append({'kind': kind, 'locator': locator, 'counterpart_id': y, 'counterpart_family_id': fy,
                                    'counterpart_placement': place[fy], 'within_family': fx == fy,
                                    'cross_owner_queue': fx != fy and fx in owner and fy in owner and owner[fx] != owner[fy],
                                    'lineage_status': 'existing_candidate_evidence_pending_review', 'row': payload})
    for i, e in enumerate(docs['graph']['edges']):
        visit('graph_edge_confirmed_A', {'path': names['graph'], 'pointer': '/edges/%d' % i}, e['endpoints'][0], e['endpoints'][1], e)
    for i, p in enumerate(docs['ledger']['pairs']):
        has(p, '%s:/pairs/%d' % (names['ledger'], i), ('endpoints', 'pair_key'))
        visit('ledger_pair', {'path': names['ledger'], 'pointer': '/pairs/%d' % i}, p['endpoints'][0], p['endpoints'][1], ledger_payload(p))
    inv = docs['inventories']
    for key, kind in (('old_identity_326', 'old_identity_candidate_326'), ('old_prefix_323', 'old_source_prefix_candidate_323')):
        for i, r in enumerate(inv[key]):
            visit(kind, {'path': names['inventories'], 'pointer': '/%s/%d' % (key, i)}, r['left'], r['right'], r)
    for i, r in enumerate(inv['scenario_8']):
        visit('scenario_source_asset_8', {'path': names['inventories'], 'pointer': '/scenario_8/%d' % i}, r['records'][0], r['records'][1], r)
    for key, kind in (('identity_links', 'original_identity_link'), ('lexical', 'existing_lexical_neighbor')):
        for i, r in enumerate(docs[key]):
            visit(kind, {'path': names[key], 'pointer': '/%d' % i}, r['left'], r['right'], r)
    for n, r in enumerate(parse_jsonl(docs['semantic_pairs'], names['semantic_pairs']), 1):
        visit('existing_semantic_pair', {'path': names['semantic_pairs'], 'line': n}, r['left'], r['right'], r)
    for i, r in enumerate(docs['semantic_top5']):
        for j, nb in enumerate(r['neighbors']):
            visit('existing_semantic_top5', {'path': names['semantic_top5'], 'pointer': '/%d/neighbors/%d' % (i, j)}, r['id'], nb['id'],
                  {'query_id': r['id'], 'rank': j + 1, 'similarity': nb['similarity']})
    for n, r in enumerate(parse_jsonl(docs['training_top20'], names['training_top20']), 1):
        for j, c in enumerate(r['candidates']):
            if c['parent_id'] in fixture_ids:
                continue  # exact registered synthetic anchor: separate fixture evidence; rank j + 1 is never renumbered
            visit('existing_training_top20_window', {'path': names['training_top20'], 'line': n, 'candidate': j},
                  r['training_record_id'], c['parent_id'], {'training_record_id': r['training_record_id'], 'rank': j + 1,
                                                            'similarity': c.get('similarity'), 'view_index': c.get('view_index')})
    return evidence, {k: dict(sorted(v.items())) for k, v in sorted(counts.items())}


def check_source_inventory(doc):
    need(isinstance(doc, list) and len(doc) == 5, 'source inventory is not 5 entries')
    seen = set()
    for i, s in enumerate(doc):
        keys(s, 'source-inventory/%d' % i, ('benchmark', 'split', 'repository', 'revision', 'file', 'path', 'sha256', 'records'))
        need(s['benchmark'] in BENCHMARKS and s['split'] in ('test', 'train') and (s['benchmark'], s['split']) not in seen,
             'source-inventory/%d: bad or duplicate benchmark/split' % i)
        need(isinstance(s['path'], str) and s['path'].endswith('.parquet') and Path(s['path']).is_absolute(),
             'source-inventory/%d: path is not an absolute parquet path' % i)
        seen.add((s['benchmark'], s['split']))
    need({('arc', 'test'), ('gsm8k', 'test'), ('mmlu', 'test')} <= seen, 'source inventory lacks an official TEST source')
    return doc


def check_cached(doc, sources, where):
    rows = {r['path']: r for r in doc['cached_source_artifacts_rehashed']}
    for s in sources:
        r = rows.get(s['path'])
        need(r is not None and r['sha256'] == s['sha256'] and r['records'] == s['records'] and r['official_split'] == s['split']
             and r['benchmark'] == s['benchmark'], where + ': cached rehash differs for ' + s['path'])
    need(doc.get('new_enrollment') is False and doc.get('training_enabled') is False, where + ': unexpected enrollment/training flag')


def check_brief(text, where):
    for marker in ('Refinement:', 'official_test_never_training is RETAINED', 'modulo6', 'first320'):
        need(marker in text, '%s: missing reviewed marker %r' % (where, marker))
    lines = [line for line in text.split(NL) if line.startswith('Refinement:')]
    need(len(lines) == 1, where + ': expected exactly one Refinement line')
    return lines[0]


def check_contract(doc, where):
    need(doc.get('training_enabled') is False and doc.get('new_target_calls') == 0
         and 'No training or teacher/gate fitting' in (doc.get('boundaries') or []), where + ': contract boundaries differ')


def cross_bind(fz, names, root, d, sources, manifests):
    '''Every consumed path recorded in a frozen baseline input manifest must carry the same sha256 now.'''
    dd = (root / d).resolve()
    rels = {D_DOCS[k]: names[k] for k in D_DOCS}
    for s in sources:
        try:
            rels[Path(s['path']).resolve().relative_to(dd).as_posix()] = s['path']
        except ValueError:
            rels[s['path']] = s['path']
    bound = 0
    for mname, doc in manifests:
        for i, e in enumerate(doc['inputs']):
            has(e, '%s/inputs/%d' % (mname, i), ('path', 'sha256'))
            name = rels.get(e['path'])
            if name is not None:
                need(fz.sha(name) == e['sha256'], '%s: %s sha256 differs from the frozen input' % (mname, e['path']))
                bound += 1
    return bound


def check_receipts(docs, fz, names):
    rv = docs['capacity_review']
    need(rv.get('verdict') == 'PASS_FOR_BLOCKED_SCOPE_CAPACITY_BASELINE_ONLY', names['capacity_review'] + ': unexpected verdict')
    oh = rv.get('output_hashes') or {}
    for k, fname in (('assign', 'derived-assignments.jsonl'), ('graph_reference', 'graph-reference.json'),
                     ('capacity', 'capacity-summary.json'), ('capacity_inputs', 'input-manifest.json')):
        need(oh.get(fname) == fz.sha(names[k]), '%s: receipt hash for %s differs' % (names['capacity_review'], fname))
    auth = docs['capacity']['authority']
    for key, k in (('baseline_adoption_receipt', 'v3_review'), ('global_review', 'global_review'), ('scope_map', 'scope_map'),
                   ('context_evidence', 'context'), ('scope_overlay', 'overlay')):
        need(auth[key]['sha256'] == fz.sha(names[k]), '%s: authority %s hash differs' % (names['capacity'], key))
    base = docs['capacity']['baseline_outputs_unchanged']
    for fname, k in (('graph.json', 'graph'), ('inventories.json', 'inventories'), ('families.json', 'families_v3'),
                     ('input-manifest.json', 'graph_inputs')):
        need(base[fname] == fz.sha(names[k]), '%s: baseline %s hash differs' % (names['capacity'], fname))
    need(docs['graph_reference']['baseline_graph']['sha256'] == fz.sha(names['graph']), 'graph reference binds another graph')
    need(docs['overlay']['review_attestation']['review_sha256'] == fz.sha(names['global_review']), 'overlay binds another review')
    out = []
    for role, k, verdict in (('scope_capacity_scientific_review', 'capacity_review', rv.get('verdict')),
                             ('graph_v3_scientific_review', 'v3_review', auth['baseline_adoption_receipt'].get('verdict')),
                             ('global_quality_scope_review', 'global_review', None), ('astra_intake_brief', 'brief', None),
                             ('task_contract', 'contract', None), ('intake_policy', 'policy', None)):
        out.append({'role': role, 'path': names[k], 'sha256': fz.sha(names[k]), 'verdict_verbatim': verdict})
    return out


def enforce_retrieval_receipts(fz, names, docs):
    '''Fail before any output unless each retrieval artifact equals its completion receipt and the frozen anchor manifest.'''
    sc, wc, fm = docs['semantic_completion'], docs['window_completion'], docs['anchor_manifest']
    for artifact, receipt, rname, field in (
            ('semantic_pairs', sc, 'semantic_completion', 'neighbors_sha256'),
            ('window_map', wc, 'window_completion', 'window_map_sha256'),
            ('training_top20', wc, 'window_completion', 'candidates_sha256'),
            ('anchor_fixtures', wc, 'window_completion', 'fixture_sha256'),
            ('anchor_runner', wc, 'window_completion', 'runner_sha256'),
            ('index', sc, 'semantic_completion', 'input_sha256'),
            ('index', wc, 'window_completion', 'input_sha256'),
            ('anchors', fm, 'anchor_manifest', 'synthetic_anchor_sha256'),
            ('anchor_fixtures', fm, 'anchor_manifest', 'fixture_sha256'),
            ('anchor_runner', fm, 'anchor_manifest', 'runner_sha256'),
            ('index', fm, 'anchor_manifest', 'identity_index_sha256')):
        digest = fz.sha(names[artifact])
        need(receipt.get(field) == digest, '%s sha256 %s differs from %s %s %r' % (names[artifact], digest, rname, field, receipt.get(field)))
    need(sc.get('complete') is True and wc.get('complete') is True and sc.get('training_enabled') is False
         and wc.get('training_enabled') is False, 'retrieval completion receipt incomplete or training enabled')


def anchor_registry(doc, digest, manifest):
    '''Exact hash-bound synthetic reference anchors appended by the historical runner; membership only, never an ID prefix.'''
    need(digest == ANCHOR_SHA and manifest.get('synthetic_anchor_sha256') == digest,
         'synthetic anchor registry sha256 %s is not the frozen %s' % (digest, ANCHOR_SHA))
    need(isinstance(doc, list) and len(doc) == len(ANCHOR_IDS), 'synthetic anchor registry is not %d rows' % len(ANCHOR_IDS))
    for i, r in enumerate(doc):
        keys(r, 'synthetic-reference-anchors/%d' % i, ('id', 'question', 'choices'))
    need(tuple(r['id'] for r in doc) == ANCHOR_IDS, 'synthetic anchor IDs differ from the verified registry')
    return ANCHOR_IDS


def check_retrieval(docs, fz, names):
    '''Completion-receipt hashes are enforced here (fail before output); rows are reconciled in reconcile_retrieval.'''
    sc, wc = docs['semantic_completion'], docs['window_completion']
    enforce_retrieval_receipts(fz, names, docs)
    need(sc.get('records') == 25197, 'semantic receipt differs')
    anchors = anchor_registry(docs['anchors'], fz.sha(names['anchors']), docs['anchor_manifest'])
    truncated = set(str_list(sc.get('truncated_ids'), 'semantic truncated_ids'))
    info = {
        'semantic_job_verbatim': sc.get('job'), 'semantic_encoder_verbatim': sc.get('encoder'),
        'semantic_threshold_verbatim': sc.get('threshold'), 'semantic_threshold_status_verbatim': sc.get('threshold_status'),
        'semantic_pairs': {'path': names['semantic_pairs'], 'sha256': fz.sha(names['semantic_pairs']),
                           'matches_completion_receipt': fz.sha(names['semantic_pairs']) == sc.get('neighbors_sha256')},
        'semantic_top5': {'path': names['semantic_top5'], 'sha256': fz.sha(names['semantic_top5']), 'completion_receipt_hash': None},
        'semantic_embeddings_cache': {'sha256_recorded': sc.get('embeddings_sha256'), 'locally_verified': False,
                                      'status': 'not present locally; provenance only'},
        'window_job_verbatim': wc.get('job'),
        'window_map': {'path': names['window_map'], 'sha256': fz.sha(names['window_map']),
                       'matches_completion_receipt': fz.sha(names['window_map']) == wc.get('window_map_sha256')},
        'training_top20': {'path': names['training_top20'], 'sha256': fz.sha(names['training_top20']),
                           'matches_completion_receipt': fz.sha(names['training_top20']) == wc.get('candidates_sha256')},
        'window_embeddings_cache': {'sha256_recorded': wc.get('window_embeddings_sha256'), 'locally_verified': False,
                                    'status': 'not present locally; provenance only'},
        'semantic_top5_limitation': 'No legacy completion receipt records a semantic-top5 hash; only its current bytes are frozen here and no legacy attestation is claimed. Row IDs and neighbour IDs are validated against the identity index.',
        'receipt_hash_matches_enforced_before_output': True,
        'synthetic_anchor_registry': {'path': names['anchors'], 'sha256': fz.sha(names['anchors']), 'ids': list(anchors),
                                      'frozen_manifest_sha256': fz.sha(names['anchor_manifest'])},
        'truncated_question_encodings': len(truncated), 'new_retrieval_run': False}
    return info, truncated, anchors


def _number(value):
    return type(value) in (int, float)


def reconcile_retrieval(index, anchors, window_map, top20_rows, top5, receipt=None, expected=None):
    '''Rebuild the historical reference-parent order (protected identity-index rows in file order, the appended registered
    synthetic anchors, then the saved window-map order) and verify every window, ranked TRAIN candidate and semantic-top5 row
    against it. Registered anchors are kept as separate fixture evidence at their original positions; any other unknown endpoint
    fails closed. Nothing is renumbered, backfilled or promoted into the corpus.'''
    anchor_set = set(anchors)
    need(len(anchor_set) == len(anchors) and not anchor_set & set(index), 'synthetic anchor registry repeats or collides with a real ID')
    protected = [x for x, (_, r) in index.items() if r['official_split'] != 'train']
    protected_set = set(protected)
    train_ids = {x for x, (_, r) in index.items() if r['official_split'] == 'train'}
    base = protected + list(anchors)
    need(isinstance(window_map, list), 'full-window map is not a list')
    real_windows, fixture_windows = Counter(), []
    for i, w in enumerate(window_map):
        where = 'full-window-map/%d' % i
        need(isinstance(w, dict) and w.get('kind') in WINDOW_KINDS, where + ': unknown window kind')
        keys(w, where, WINDOW_KINDS[w['kind']])
        need(all(type(w[k]) is int for k in WINDOW_KINDS[w['kind']][2:])
             and 0 <= w['token_start'] < w['token_end'] <= w['original_token_count'], where + ': bad token span')
        if w['parent_id'] in anchor_set:
            fixture_windows.append({'window_map_index': i, 'view_index': len(base) + i, 'row_verbatim': w})
        else:
            need(w['parent_id'] in protected_set, where + ': unregistered or non-protected window parent %r' % (w['parent_id'],))
            real_windows[w['parent_id']] += 1
    parent_ids = base + [w['parent_id'] for w in window_map]
    seen, fixture_cands, fallback_rows, ranked = set(), [], [], 0
    for n, row in enumerate(top20_rows, 1):
        where = 'training-top20:%d' % n
        keys(row, where, TOP20_KEYS)
        q = row['training_record_id']
        need(q in train_ids, where + ': query %r is not an official TRAIN identity-index ID' % (q,))
        need(q not in seen, where + ': duplicate training query ' + q)
        seen.add(q)
        need(row['training_eligible'] is False, where + ': training_eligible is not false')
        need(isinstance(row['candidates'], list) and len(row['candidates']) == RANKED_PARENTS,
             where + ': expected exactly %d ranked candidates' % RANKED_PARENTS)
        parents = set()
        for j, c in enumerate(row['candidates']):
            cw = '%s/candidates/%d' % (where, j)
            keys(c, cw, CANDIDATE_KEYS)
            p, v = c['parent_id'], c['view_index']
            need(p in protected_set or p in anchor_set, cw + ': unregistered candidate endpoint %r' % (p,))
            need(type(v) is int and 0 <= v < len(parent_ids) and parent_ids[v] == p, cw + ': view_index %r does not resolve to %r' % (v, p))
            need(_number(c['similarity']) and p not in parents, cw + ': bad similarity or repeated ranked parent')
            parents.add(p)
            ranked += 1
            if p in anchor_set:
                fixture_cands.append({'line': n, 'candidate_index': j, 'original_rank': j + 1, 'training_record_id': q, 'parent_id': p,
                                      'similarity': c['similarity'], 'view_index': v,
                                      'window_map_index': v - len(base) if v >= len(base) else None,
                                      'real_family': False, 'cross_queue_relation': False, 'rank_renumbered_or_backfilled': False})
        fallback = str_list(row['exact_scene_fallback'], where + '/exact_scene_fallback')
        need(all(x in protected_set or x in anchor_set for x in fallback), where + ': unregistered exact_scene_fallback endpoint')
        if fallback:
            fallback_rows.append({'line': n, 'training_record_id': q, 'exact_scene_fallback_verbatim': fallback})
    need(seen == train_ids, 'training-top20 queries (%d) differ from the official TRAIN identity-index IDs (%d)' % (len(seen), len(train_ids)))
    need(isinstance(top5, list), 'semantic-top5 is not a list')
    top5_ids = set()
    for i, r in enumerate(top5):
        where = 'semantic-top5/%d' % i
        has(r, where, ('id', 'neighbors'))
        need(r['id'] in index and r['id'] not in top5_ids and isinstance(r['neighbors'], list), where + ': unknown or duplicate id, or bad neighbors')
        top5_ids.add(r['id'])
        for j, nb in enumerate(r['neighbors']):
            has(nb, '%s/neighbors/%d' % (where, j), ('id', 'similarity'))
            need(nb['id'] in index and _number(nb['similarity']), '%s/neighbors/%d: unknown neighbor or bad similarity' % (where, j))
    need(top5_ids == set(index), 'semantic-top5 rows do not match the identity-index IDs exactly')
    by_anchor = Counter(f['row_verbatim']['parent_id'] for f in fixture_windows)
    counts = {'training_rows': len(seen), 'ranked_candidate_occurrences': ranked,
              'real_candidate_occurrences': ranked - len(fixture_cands), 'synthetic_candidate_occurrences': len(fixture_cands),
              'window_views_total': len(window_map), 'real_window_views': sum(real_windows.values()),
              'synthetic_window_views': len(fixture_windows), 'synthetic_window_views_by_anchor': {a: by_anchor[a] for a in anchors},
              'protected_original_reference_rows': len(protected), 'protected_reference_rows_including_synthetic': len(base),
              'reference_views_total': len(parent_ids), 'semantic_top5_rows': len(top5_ids),
              'exact_scene_fallback_nonempty_rows': len(fallback_rows)}
    if receipt is not None:
        need((receipt.get('full_window_views'), receipt.get('protected_parents'), receipt.get('training_rows_ranked'))
             == (len(window_map), len(base), len(seen)), 'window completion receipt counts differ from the reconciled artifacts')
    for k, v in sorted((expected or {}).items()):
        need(counts.get(k) == v, 'retrieval reconciliation %s = %r, expected %r' % (k, counts.get(k), v))
    inv = {'counts': counts, 'synthetic_anchor_ids': list(anchors), 'synthetic_candidates': fixture_cands,
           'synthetic_windows': fixture_windows,
           'exact_scene_fallback': {'rows_empty': len(seen) - len(fallback_rows), 'rows_nonempty': fallback_rows,
                                    'status': 'historical exact-scene fallback evidence preserved separately; not an identity judgment'},
           'reference_parent_order': 'protected identity-index rows in file order, then registered synthetic anchors, then saved window-map order'}
    return inv, dict(real_windows), top5_ids


def check_protocol(protocol, addendum, names):
    '''Bind the final protocol bounded-retrieval brief and the Astra retrieval addendum; this builder still runs no retrieval.'''
    brief = protocol.get('immediate_implementation_brief') if isinstance(protocol, dict) else None
    need(isinstance(brief, dict) and isinstance(brief.get('gold_separation'), str), names['protocol'] + ': implementation brief missing')
    contract = brief.get('bounded_retrieval')
    has(contract, names['protocol'] + ':/immediate_implementation_brief/bounded_retrieval',
        ('queries', 'references', 'aggregation', 'candidates', 'coverage', 'review', 'limitation'))
    need('full-window' in contract['queries'] and 'Top100 distinct parents' in contract['candidates'],
         names['protocol'] + ': bounded retrieval contract differs from the reviewed full-window/top100 requirement')
    text = addendum.get('exact_reviewer_text') if isinstance(addendum, dict) else None
    need(isinstance(text, str) and 'full-window/scenario' in text and 'top100' in text
         and type(addendum.get('approved_model_calls')) is int and addendum['approved_model_calls'] == 0
         and addendum.get('training_enabled') is False, names['addendum'] + ': retrieval addendum differs')
    return contract


def next_stages(ctx):
    '''Already user-authorized next stages; each still needs its own implementation and scientific gates. Nothing runs here.'''
    return {'selected_validation_quality_packet': {
                'user_authorized_next_stage': True, 'new_permission_request_required': False, 'executed_here': False,
                'scope': 'Selected validation records only, in a separate hash-bound packet',
                'pending_gates': ['Own hash-bound implementation, tests and root/scientific review',
                                  'Quality review of every selected record; all seven quality fields remain PENDING until then'],
                'gold_separation_verbatim': ctx['gold_separation'], 'confirmation_gold_opened': False},
            'bounded_selected_query_retrieval': {
                'user_authorized_next_stage': True, 'new_permission_request_required': False, 'executed_here': False,
                'request': 'retrieval-request.json', 'pending_gates': list(RETRIEVAL_GATES)},
            'target_inference': {'started': False, 'model_calls': 0}}


def own_files(root):
    '''This code and its tests, frozen by their current bytes (no self-referential hardcoded sha256).'''
    here = Path(__file__).resolve()
    out = []
    for path, role in ((here, 'own_code'), (here.parent / TEST_FILE, 'own_tests')):
        try:
            name = path.relative_to(root).as_posix()
        except ValueError:
            name = 'outside-root/' + path.name
        out.append((name, role, path))
    return out


def intake_config(policy, refinement, fz, names, sname):
    return {'schema': SCHEMA + '-config', 'recorded_before_selection': True,
            'policy': {'path': names['policy'], 'sha256': fz.sha(names['policy']), 'verbatim': policy},
            'astra_brief': {'path': names['brief'], 'sha256': fz.sha(names['brief']), 'refinement_verbatim': refinement},
            'task_contract': {'path': names['contract'], 'sha256': fz.sha(names['contract'])},
            'protocol': {'path': names['protocol'], 'sha256': fz.sha(names['protocol'])},
            'retrieval_addendum': {'path': names['addendum'], 'sha256': fz.sha(names['addendum'])},
            'synthetic_anchor_registry': {'path': names['anchors'], 'sha256': fz.sha(names['anchors']), 'ids': list(ANCHOR_IDS),
                                          'frozen_manifest': {'path': names['anchor_manifest'], 'sha256': fz.sha(names['anchor_manifest'])},
                                          'runner_sha256': fz.sha(names['anchor_runner']), 'fixtures_sha256': fz.sha(names['anchor_fixtures']),
                                          'rule': 'exact registry membership only; no ID-prefix exemption; fixture evidence kept separately'},
            'seed': SEED, 'ownership_hash_utf8': OWNER_TEMPLATE, 'order_hash_utf8': ORDER_TEMPLATE,
            'retained_restrictions_not_exclusions': list(RETAINED),
            'pending_gates_not_exclusions': [r for r in NON_EXCLUDING if r not in RETAINED],
            'known_blocking_reasons': list(BLOCKING),
            'unknown_reason_rule': 'fail closed: whole family excluded as unrecognized_reason_fail_closed; never cleared',
            'ledger_endpoint_block_fields': list(ENDPOINT_BOOL + ENDPOINT_LIST),
            'quality_fields_pending': list(QUALITY_PENDING_FIELDS),
            'lineage_suspicions': None if sname is None else {'path': sname, 'sha256': fz.sha(sname)},
            'lineage_hold_rule': LINEAGE_HOLD_RULE,
            'automatic_allowlist': False, 'approved': False, 'active_partition': None, 'proposed_partition': None,
            'training_eligible': False, 'training_enabled': False, 'model_calls': 0}


def prepare(root, d=D_DIR, v=V_DIR, suspicions=None):
    fz = Frozen(root)
    for name, role, path in own_files(root):
        fz.add(name, role, path)
    names = {k: v + '/' + rel for k, rel in V_FILES.items()}
    names.update({k: d + '/' + rel for k, rel in D_DOCS.items()})
    for k in sorted(V_FILES):
        fz.add(names[k], 'validation_' + k, root / names[k], V_PINNED.get(k))
    wheel = v + '/' + WHEEL
    fz.add(wheel, 'pyarrow_wheel_preserved', root / wheel, WHEEL_SHA)
    for k in sorted(D_DOCS):
        fz.add(names[k], k, root / names[k], PINNED.get(k))
    sources = check_source_inventory(strict_loads(fz.add(names['sources'], 'sources', root / names['sources']).decode('utf-8'), names['sources']))
    for s in sources:
        fz.add(s['path'], 'source_parquet_%s_%s' % (s['benchmark'], s['split']), Path(s['path']), s['sha256'])
    sname = None
    if suspicions is not None:
        sname = str(Path(suspicions).resolve())
        fz.add(sname, 'lineage_suspicions', Path(sname))
    fz.seal()
    docs = {}
    for k in sorted(D_DOCS):
        if k in JSONL_DOCS:
            docs[k] = fz.read(names[k]).decode('utf-8')
        elif k not in BOUND_ONLY:
            docs[k] = fz.json(names[k])
    policy = validate_policy(fz.json(names['policy']), names['policy'])
    refinement = check_brief(fz.read(names['brief']).decode('utf-8'), names['brief'])
    check_contract(fz.json(names['contract']), names['contract'])
    check_cached(fz.json(names['cached']), sources, names['cached'])
    need(fz.json(names['pool']).get('source_assignments_sha256') == fz.sha(names['assign']), names['pool'] + ': binds other assignments')
    receipts = check_receipts(docs, fz, names)
    bound = cross_bind(fz, names, root, d, sources, [(names['graph_inputs'], docs['graph_inputs']), (names['capacity_inputs'], docs['capacity_inputs'])])
    retrieval, truncated, anchors = check_retrieval(docs, fz, names)
    protocol, addendum = fz.json(names['protocol']), fz.json(names['addendum'])
    contract = check_protocol(protocol, addendum, names)
    pa, pq, info = load_pyarrow(root, v)
    parquet = [(s, fz.read(s['path'])) for s in sources]
    susp = [] if sname is None else parse_suspicions(fz.json(sname), sname)
    return {'fz': fz, 'names': names, 'docs': docs, 'policy': policy, 'receipts': receipts, 'cross_bound_inputs': bound,
            'retrieval': retrieval, 'truncated': truncated, 'anchors': anchors, 'retrieval_contract': contract, 'addendum': addendum,
            'gold_separation': protocol['immediate_implementation_brief']['gold_separation'],
            'pa': pa, 'pq': pq, 'pyarrow_info': info, 'parquet': parquet, 'suspicions': susp,
            'config': intake_config(policy, refinement, fz, names, sname)}


def build_packet(entry, st, B):
    fid, rep = entry['family_id'], entry['representative_id']
    led = B['ledger_entry'][fid]
    need(st['status'] == 'eligible' and not st['exclusions'], 'packet family %s is not eligible' % fid)
    need(rep in B['raw'], 'representative %s has no verified source metadata' % rep)
    members = []
    for x in st['member_ids']:
        aline, arow = B['assign'][x]
        iline, irow = B['index'][x]
        members.append({'id': x, 'benchmark': arow['benchmark'], 'official_split': arow['official_split'],
                        'assignment': {'locator': {'path': B['names']['assign'], 'line': aline}, 'row_verbatim': arow},
                        'identity_index': {'locator': {'path': B['names']['index'], 'line': iline}, 'row_verbatim': irow},
                        'source_metadata': B['raw'].get(x),
                        'ledger_endpoint_block_verbatim': B['R']['endpoint_raw'].get(x),
                        'quality_annotations': B['R']['annotations'].get(x, []),
                        'global_quality_decisions': B['R']['decisions'].get(x, []),
                        'quality_context_evidence': B['R']['context'].get(x, []),
                        'prior_gold_review_decision_refs': B['R']['gold'].get(x, []),
                        'existing_links': B['evidence'][x],
                        'retrieval_rows': {'semantic_top5_row_present': x in B['top5_ids'],
                                           'question_encoding_truncated': x in B['truncated'],
                                           'full_window_views': B['windows'].get(x, 0)}})
    links = [link for m in members for link in m['existing_links']]
    pending = list(st['pending'])
    return {
        'schema': SCHEMA + '-validation-candidate-packet',
        'packet_id': 'intake-v2-validation-%03d' % entry['slot'],
        'validation_queue_slot': entry['slot'], 'reservation_status': entry['status'], 'quarantine': entry['quarantine'], 'lineage_hold': entry['lineage_hold'],
        'domain': entry['domain'], 'confirmed_family_id': fid, 'representative_id': rep,
        'representative_rule': B['policy']['representative_rule'],
        'rank_in_owned_order': led['rank_in_owned_order'], 'order_sha256': led['order_sha256'],
        'ownership_sha256': led['ownership_sha256'], 'ownership_mod6': led['ownership_mod6'], 'owner_queue': led['owner_queue'],
        'representative': dict(B['raw'][rep], id=rep),
        'family': {'member_ids': list(st['member_ids']), 'size': len(st['member_ids']), 'member_benchmarks': st['member_benchmarks'],
                   'non_test_member_ids': st['non_test_member_ids'],
                   'other_official_test_member_ids': st['other_official_test_member_ids'],
                   'membership_source': {'path': B['names']['assign'], 'field': 'confirmed_family_id'},
                   'membership_changed': False, 'members': members},
        'restrictions': {'exclusions': st['exclusions'], 'retained': st['retained'], 'pending': pending,
                         'official_test_never_training_is_evaluation_exclusion': False},
        'quality_review_fields': {f: 'PENDING' for f in QUALITY_PENDING_FIELDS},
        'quality_annotation_count': sum(len(m['quality_annotations']) for m in members),
        'existing_link_counts': dict(sorted(Counter(link['kind'] for link in links).items())),
        'cross_owner_queue_existing_links': sum(1 for link in links if link['cross_owner_queue']),
        'retrieval_status': 'PENDING_selected_query_retrieval' if COVERAGE in pending else 'no_coverage_reason_recorded_existing_rows_only',
        'absence_of_links_is_clearance': False,
        'review_receipt_refs': B['receipts'],
        'gold_loaded': False, 'answer_or_key_text_present': False, 'wrong_answer_or_rationale_present': False,
        'approved': False, 'active_partition': None, 'proposed_partition': None, 'training_eligible': False,
        'training_enabled': False, 'model_calls': 0}


def retrieval_request(packets, ctx, top5_ids, windows):
    '''Proposed bounded selected-query retrieval for an already user-authorized stage; emitted only, never submitted or run here.'''
    fz, names = ctx['fz'], ctx['names']
    held = [{'packet_id': p['packet_id'], 'representative_id': p['representative_id'], 'confirmed_family_id': p['confirmed_family_id'],
             'validation_queue_slot': p['validation_queue_slot'], 'reservation_status': p['reservation_status'],
             'quarantine': p['quarantine'], 'lineage_hold': p['lineage_hold']}
            for p in packets if p['quarantine'] is not None or p['lineage_hold'] is not None]

    def bind(k):
        return {'path': names[k], 'sha256': fz.sha(names[k])}
    reps = [p['representative_id'] for p in packets]
    query = [p['representative_id'] for p in packets if p['retrieval_status'].startswith('PENDING')]
    return {'schema': SCHEMA + '-next-bounded-retrieval-request', 'status': 'proposed_not_submitted', 'submitted': False, 'executed_here': False, 'job_ids': [],
            'compute': 'bounded CPU only on an approved local or DSI compute node (never a login node); no GPU, no paid API',
            'scope': 'Selected first-320 validation representatives only, against the frozen identity index; candidate retrieval for review, never automatic clearance, threshold or family merge',
            'query_ids': query, 'query_count': len(query),
            'query_contract': {
                'query_views': 'Each selected TEST query uses its whole-record view plus every cached full-window and scenario view; the E-only short-TRAIN query path is not reused',
                'reference_views': 'Existing frozen whole-record and full-window reference views in the reconciled historical parent order; registered synthetic anchors remain fixture evidence only',
                'aggregation': 'Maximum similarity over all query/reference view pairs, deduplicated by parent, self excluded',
                'candidates_per_query': 100, 'candidate_unit': 'distinct_parent', 'top20_sufficient': False,
                'structural_links_required': True,
                'structural_links': 'All relevant structural and known links (graph, ledger, old326/323, scenario8, identity, lexical, semantic, exact-scene fallback) attached alongside the top100',
                'coverage': 'Verify complete query-token coverage and bind every view hash',
                'clearance_from_threshold_or_absence': False,
                'protocol_bounded_retrieval_verbatim': ctx['retrieval_contract'],
                'addendum_exact_reviewer_text': ctx['addendum']['exact_reviewer_text']},
            'lineage_holds_and_quarantines': held, 'lineage_hold_rule': LINEAGE_HOLD_RULE,
            'existing_rows_attached': {'semantic_top5_rows_missing': [x for x in reps if x not in top5_ids],
                                       'question_encoding_truncated': [x for x in reps if x in ctx['truncated']],
                                       'full_window_views_present': [x for x in reps if windows.get(x, 0)]},
            'corpus': {'path': ctx['names']['index'], 'sha256': ctx['fz'].sha(ctx['names']['index'])},
            'bindings': {'protocol': bind('protocol'), 'retrieval_addendum': bind('addendum'), 'full_window_map': bind('window_map'),
                         'training_top20_reference': bind('training_top20'),
                         'synthetic_anchor_registry': dict(bind('anchors'), ids=list(ctx['anchors']), role='fixture evidence only')},
            'existing_encoder_provenance_verbatim': ctx['retrieval']['semantic_encoder_verbatim'],
            'existing_embedding_caches': [ctx['retrieval']['semantic_embeddings_cache'], ctx['retrieval']['window_embeddings_cache']],
            'authorization': {'user_authorized_next_stage': True, 'new_permission_request_required': False,
                              'submitted_or_executed_here': False, 'pending_gates_before_submit': list(RETRIEVAL_GATES)},
            'approved_model_calls': 0, 'training_enabled': False}


def forbid_keys(obj, forbidden):
    stack = [obj]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for k, v in node.items():
                need(k not in forbidden, 'forbidden answer/key field %r in output' % (k,))
                stack.append(v)
        elif isinstance(node, list):
            stack.extend(node)


def compute(ctx):
    policy, docs, names = ctx['policy'], ctx['docs'], ctx['names']
    index = load_index(docs['index'], names['index'])
    assign = load_assignments(docs['assign'], names['assign'], index)
    top20_rows = parse_jsonl(docs['training_top20'], names['training_top20'])
    fixture_inv, windows, top5_ids = reconcile_retrieval(index, ctx['anchors'], docs['window_map'], top20_rows, docs['semantic_top5'],
                                                         receipt=docs['window_completion'], expected=RETRIEVAL_EXPECTED)
    families = build_families(assign, docs['graph'], docs['graph_reference'])
    raw, source_report = verify_sources(ctx['pa'], ctx['pq'], ctx['parquet'], index, assign, policy)
    R = restriction_context(docs, assign, names)
    statuses = {fid: family_status(fid, members, assign, index, R, policy) for fid, members in sorted(families.items())}
    owned = build_ledger(statuses, policy)
    reservations = reserve(owned, policy)
    reservations, quarantine, quarantined, holds = apply_lineage_quarantine(reservations, owned, ctx['suspicions'], families)
    place, owner = placements(statuses, owned, reservations)
    first = reservations['validation'][:policy['first_validation_intake_packet_count']]
    family_of = {x: row['confirmed_family_id'] for x, (_, row) in assign.items()}
    S = {x for e in first for x in families[e['family_id']]}
    evidence, crossing = collect_links(docs, names, S, family_of, owner, place, fixture_ids=ctx['anchors'])
    ledger_entry = {e['family_id']: e for b in owned for q in QUEUES for e in owned[b][q]}
    B = {'assign': assign, 'index': index, 'raw': raw, 'R': R, 'evidence': evidence, 'windows': windows,
         'top5_ids': top5_ids, 'truncated': ctx['truncated'], 'names': names, 'policy': policy,
         'receipts': ctx['receipts'], 'ledger_entry': ledger_entry}
    packets = [build_packet(e, statuses[e['family_id']], B) for e in first]
    request = retrieval_request(packets, ctx, top5_ids, windows)
    slot_of = {(q, e['family_id']): e['slot'] for q in QUEUES for e in reservations[q]}
    ledger_rows = [dict(e, reserved_slot=slot_of.get((q, e['family_id'])), quarantined=e['family_id'] in quarantined,
                        lineage_hold=holds.get(e['family_id']))
                   for b in BENCHMARKS for q in QUEUES for e in owned[b][q]]
    eligibility = [dict(statuses[fid], placement=place[fid]) for fid in sorted(statuses)]
    caps = {'validation': policy['validation_max_domain_slots'], 'confirmation': policy['confirmation_max_domain_slots']}
    reservations_doc = {
        'schema': SCHEMA + '-reservations', 'status': 'prospective_candidate_reservations_not_partitions_not_clean_capacity',
        'validation': reservations['validation'], 'confirmation': reservations['confirmation'],
        'confirmation_content': 'metadata IDs only; no questions, keys or solutions',
        'lineage_quarantine_records': quarantine, 'quarantined_family_ids': quarantined,
        'lineage_hold_family_ids': holds, 'lineage_hold_rule': LINEAGE_HOLD_RULE,
        'next_unreserved_rank_in_owned_order': {b: {q: caps[q][b] + 1 for q in QUEUES} for b in BENCHMARKS},
        'refill_rule_verbatim': policy['pre_outcome_rejection_rule'], 'cross_queue_rule_verbatim': policy['new_cross_queue_lineage_rule'],
        'shortage_rule_verbatim': policy['shortage_rule'], 'automatic_advancement_performed': False,
        'approved': False, 'active_partition': None, 'proposed_partition': None, 'training_eligible': False, 'training_enabled': False}
    excl_counts, pend_counts, explicit = Counter(), Counter(), {}
    for st in statuses.values():
        for code in sorted({e['code'] for e in st['exclusions']}):
            excl_counts[code] += 1
        for p in st['pending']:
            pend_counts[p] += 1
    for fid, marks in R['explicit'].items():
        for code, _ in marks:
            explicit.setdefault(code, set()).add(fid)
    summary = {
        'schema': SCHEMA + '-summary',
        'status': 'CANDIDATE_RESERVATIONS_AND_FIRST320_METADATA_PACKETS_BUILT_PENDING_REVIEW',
        'records': len(assign), 'families': len(statuses),
        'family_status_counts': dict(sorted(Counter(st['status'] for st in statuses.values()).items())),
        'eligible_families_by_domain': dict(sorted(Counter(st['domain'] for st in statuses.values() if st['status'] == 'eligible').items())),
        'owned_families_by_domain': {b: {q: len(owned[b][q]) for q in QUEUES} for b in BENCHMARKS},
        'exclusion_code_family_counts': dict(sorted(excl_counts.items())),
        'pending_reason_family_counts': dict(sorted(pend_counts.items())),
        'explicit_excluded_families': {code: sorted(f) for code, f in sorted(explicit.items())},
        'reservations': {q: {'size': len(reservations[q]), 'by_domain': dict(sorted(Counter(e['domain'] for e in reservations[q]).items())),
                             'quarantined': sum(1 for e in reservations[q] if e['quarantine'] is not None),
                             'lineage_held': sum(1 for e in reservations[q] if e['lineage_hold'] is not None)} for q in QUEUES},
        'queues_family_disjoint': True, 'shortage': None,
        'first_validation_packets': {'count': len(packets), 'by_domain': dict(sorted(Counter(p['domain'] for p in packets).items())),
                                     'family_ids': [p['confirmed_family_id'] for p in packets]},
        'lineage_quarantine': {'suspicions_supplied': len(ctx['suspicions']), 'records': len(quarantine), 'quarantined_families': quarantined,
                              'held_families': sorted(holds)},
        'cross_queue_existing_candidate_links': crossing,
        'retrieval_request': {'status': request['status'], 'query_count': request['query_count'], 'submitted': False,
                              'executed_here': False, 'lineage_holds_and_quarantines': len(request['lineage_holds_and_quarantines'])},
        'retrieval_reconciliation': fixture_inv['counts'],
        'synthetic_fixture_evidence': {'path': 'fixture-evidence.json', 'candidates': len(fixture_inv['synthetic_candidates']),
                                       'windows': len(fixture_inv['synthetic_windows']), 'real_family': False, 'cross_queue_relation': False},
        'next_stages': next_stages(ctx),
        'source_metadata_verification': source_report,
        'pyarrow': dict(ctx['pyarrow_info'], wheel_sha256=WHEEL_SHA),
        'retrieval_provenance': ctx['retrieval'], 'review_receipts': ctx['receipts'],
        'cross_bound_manifest_inputs': ctx['cross_bound_inputs'],
        'flags': {'approved': False, 'approvals_minted': 0, 'active_partition': None, 'proposed_partition': None,
                  'training_eligible': False, 'training_enabled': False, 'model_calls': 0, 'gold_loaded': False,
                  'confirmation_gold_opened': False, 'target_generation': False, 'retrieval_run': False,
                  'source_clearance': False, 'allowlist_created': False},
        'gates_remaining': GATES, 'limits': LIMITS}
    cross_doc = {'schema': SCHEMA + '-cross-queue-existing-links', 'counts_by_kind': crossing,
                 'quarantine_applied_from_existing_rows': False,
                 'note': 'Existing candidate rows between eligible families owned by different queues; reported for review, not adjudicated, not quarantined by threshold.'}
    fixture_doc = {'schema': SCHEMA + '-synthetic-fixture-evidence', 'anchor_registry': ctx['config']['synthetic_anchor_registry'],
                   'reference_parent_order': fixture_inv['reference_parent_order'], 'counts': fixture_inv['counts'],
                   'candidates': fixture_inv['synthetic_candidates'], 'windows': fixture_inv['synthetic_windows'],
                   'exact_scene_fallback': fixture_inv['exact_scene_fallback'],
                   'real_family': False, 'counted_in_cross_queue_links': False, 'historical_files_modified': False}
    out_docs = {'intake-config.json': ctx['config'], 'reservations.json': reservations_doc, 'retrieval-request.json': request,
                'fixture-evidence.json': fixture_doc,
                'cross-queue-evidence.json': cross_doc, 'summary.json': summary}
    forbidden = set(policy['no_answer_columns_loaded'])
    for obj in (out_docs, eligibility, ledger_rows, packets):
        forbid_keys(obj, forbidden)
    return {'docs': out_docs, 'eligibility': eligibility, 'ledger': ledger_rows, 'packets': packets, 'listing': ctx['fz'].listing()}


def page(s, packets):
    esc = html.escape

    def cell(value):
        return esc(value if isinstance(value, str) else json.dumps(value, sort_keys=True, ensure_ascii=False))

    def table(title, mapping):
        body = ''.join('<tr><td>%s</td><td>%s</td></tr>' % (esc(str(k)), cell(v)) for k, v in sorted(mapping.items()))
        return '<h2>%s</h2><table>%s</table>' % (esc(title), body)

    def bullets(title, values):
        return '<h2>%s</h2><ul>%s</ul>' % (esc(title), ''.join('<li>%s</li>' % esc(v) for v in values))
    head = '<tr><td>slot</td><td>domain</td><td>representative</td><td>family</td><td>members</td><td>pending</td><td>quality notes</td><td>cross-queue links</td></tr>'
    rows = ''.join('<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td><td>%d</td><td>%d</td></tr>' % (
        p['validation_queue_slot'], esc(p['domain']), esc(p['representative_id']), esc(p['confirmed_family_id']), p['family']['size'],
        esc(', '.join(p['restrictions']['pending'])), p['quality_annotation_count'], p['cross_owner_queue_existing_links']) for p in packets)
    parts = [
        '<!doctype html><html lang=en><head><meta charset=utf-8><title>Independent-evaluation candidate intake v2</title>',
        '<style>body{font-family:sans-serif;max-width:72em;margin:auto}td{border:1px solid #ccc;padding:2px 6px;overflow-wrap:anywhere;vertical-align:top}</style></head><body>',
        '<h1>Independent-evaluation candidate intake v2: reservations and first 320 metadata packets (pending review)</h1>',
        '<p>Candidate reservations only. Nothing is admitted, approved, proposed or active; no gold, answers, keys, model outcomes or new retrieval were used. Quality fields are PENDING for every packet.</p>',
        table('Family status counts', s['family_status_counts']),
        table('Eligible families by domain', s['eligible_families_by_domain']),
        table('Owned families by domain and queue', s['owned_families_by_domain']),
        table('Reservations', s['reservations']),
        table('First validation packets', {k: v for k, v in s['first_validation_packets'].items() if k != 'family_ids'}),
        table('Exclusion codes (families, overlapping)', s['exclusion_code_family_counts']),
        table('Pending reasons (families, all statuses)', s['pending_reason_family_counts']),
        table('Existing cross-queue candidate links (report only)', s['cross_queue_existing_candidate_links']),
        table('Lineage quarantine', s['lineage_quarantine']),
        table('Retrieval request', s['retrieval_request']),
        table('Retrieval provenance', s['retrieval_provenance']),
        table('Retrieval reconciliation (real plus registered fixture evidence)', s['retrieval_reconciliation']),
        table('Flags', s['flags']),
        '<h2>First 320 validation candidate roster</h2><table>' + head + rows + '</table>',
        bullets('Remaining gates', s['gates_remaining']),
        bullets('Limits and uncertainty', s['limits']),
        '</body></html>']
    return NL.join(parts) + NL


def dump(obj):
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False, allow_nan=False) + NL


def jsonl(rows):
    return ''.join(json.dumps(r, sort_keys=True, ensure_ascii=False, allow_nan=False) + NL for r in rows)


def render(result):
    bodies = {name: dump(doc) for name, doc in result['docs'].items()}
    bodies['family-eligibility.jsonl'] = jsonl(result['eligibility'])
    bodies['candidate-ledger.jsonl'] = jsonl(result['ledger'])
    bodies['validation-intake-packets.jsonl'] = jsonl(result['packets'])
    bodies['review.html'] = page(result['docs']['summary.json'], result['packets'])
    bodies['input-manifest.json'] = dump({'schema': SCHEMA + '-input-manifest', 'inputs': result['listing']})
    files = {n: {'sha256': sha_bytes(b.encode('utf-8')), 'bytes': len(b.encode('utf-8'))} for n, b in sorted(bodies.items())}
    bodies['output-manifest.json'] = dump({'schema': SCHEMA + '-output-manifest', 'files': files})
    return bodies


def main(argv=None):
    parser = argparse.ArgumentParser(description='Independent-evaluation candidate intake v2 (read only; fails closed).')
    parser.add_argument('--authority-root', required=True, type=Path, help='projects/authority directory')
    parser.add_argument('--out-dir', required=True, type=Path, help='new output directory; must not exist')
    parser.add_argument('--development-dir', default=D_DIR, help='default ' + D_DIR)
    parser.add_argument('--validation-dir', default=V_DIR, help='default ' + V_DIR)
    parser.add_argument('--lineage-suspicions', type=Path, default=None, help='optional reviewer-authored suspicion pairs; default none')
    args = parser.parse_args(argv)
    out_dir = args.out_dir
    if out_dir.exists() or out_dir.is_symlink():
        print('FAIL CLOSED: output exists; use a new path: %s' % out_dir, file=sys.stderr)
        return 2
    try:
        ctx = prepare(args.authority_root.resolve(strict=True), args.development_dir, args.validation_dir, args.lineage_suspicions)
        bodies = render(compute(ctx))
        ctx['fz'].verify_all()
        os.mkdir(out_dir)
        for name in sorted(bodies):
            with open(out_dir / name, 'x', encoding='utf-8', newline='') as handle:
                handle.write(bodies[name])
        ctx['fz'].verify_all()
    except ShortageError as exc:
        print('FAIL CLOSED: SHORTAGE: %s' % exc, file=sys.stderr)
        return 3
    except (IntakeError, OSError, KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
        print('FAIL CLOSED: %s: %s' % (type(exc).__name__, exc), file=sys.stderr)
        return 2
    print(json.dumps({'out_dir': str(out_dir), 'sha256': {n: sha_bytes(b.encode('utf-8')) for n, b in sorted(bodies.items())},
                      'approved': False, 'model_calls': 0, 'training_enabled': False}, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
