#!/usr/bin/env python3
# Fixed-rule warning checker (fixed-warning-rules-v1). Deterministic, stdlib-only, CPU-only triage of
# existing retrieval packets. It never assigns relation labels, releases holds, or clears anything:
# every pair stays source_family_clearance=PENDING, admitted=0, training=False.
import argparse
import collections
import hashlib
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
from difflib import SequenceMatcher

INPUTS = ('retrieval', 'holds_overlay', 'known_relations', 'rules', 'calibration')
RULE_IDS = ('R1_EXACT_ITEM', 'R2_OPTION_SCAFFOLD', 'R3_LONG_SHARED_TEXT',
            'R4_NUMERIC_STORY', 'R5_SCENARIO_VARIANT', 'R6_EXAM_CLUE')
STATUSES = ('HOLD_KNOWN', 'FLAG_NEW', 'LOW_SIGNAL')
POST_STATUS_ORDER = ('FLAG_NEW', 'LOW_SIGNAL')  # fixed in code; the possibly-short stratum is drawn first
HOLD_FIELD = 'all_current_source_quality_or_inherited_restriction_family_ids'
# Qualitative expectations from the bounded calibration review: compared and reported, never tuned on.
CAL_EXPECT = {
    'calibration-01': {'expected': 'stem/option scaffold', 'must_fire': ['R2_OPTION_SCAFFOLD'], 'must_not_fire': []},
    'calibration-02': {'expected': 'numeric inverse story', 'must_fire': ['R4_NUMERIC_STORY'], 'must_not_fire': []},
    'calibration-03': {'expected': 'shared option inventory', 'must_fire': ['R2_OPTION_SCAFFOLD'], 'must_not_fire': []},
    'calibration-04': {'expected': 'same exam/year/grade source clue', 'must_fire': ['R6_EXAM_CLUE'],
                       'must_not_fire': []},
    'calibration-05': {'expected': 'no year-only source clue', 'must_fire': [], 'must_not_fire': ['R6_EXAM_CLUE']},
    'calibration-06': {'expected': 'no generic-fact warning', 'must_fire': [], 'must_not_fire': list(RULE_IDS)},
}
SHA_RE = re.compile(r'[0-9a-f]{64}')
TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)*|[^\W_]+(?:'[^\W_]+)*")
SCEN_NUM_RE = re.compile(r'scenario\s*\d+\s*\|\s*(.*?)(?=scenario\s*\d+\s*\||\Z)', re.S)
SCEN_COLON_RE = re.compile(r'scenario\s*:\s*(.*?)\s*question\s*:', re.S)
NO_KEY_FIELDS = ('gold', 'label', 'labels', 'target', 'correct')


class InputError(Exception):
    pass


def fail(msg):
    raise InputError(msg)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_text(text):
    return sha256_bytes(text.encode('utf-8'))


def _no_dup_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            fail('duplicate JSON key %r' % k)
        out[k] = v
    return out


def _no_const(name):
    fail('non-finite JSON constant %s' % name)


def _finite_float(text):
    v = float(text)
    if not math.isfinite(v):
        fail('non-finite JSON number %s' % text)
    return v


def strict_loads(text, where):
    try:
        return json.loads(text, object_pairs_hook=_no_dup_pairs, parse_constant=_no_const,
                          parse_float=_finite_float)
    except json.JSONDecodeError as e:
        fail('%s: invalid JSON: %s' % (where, e))


def parse_jsonl(text, where):
    lines = text.split('\n')  # only LF separates records; U+2028/U+2029 stay inside strings
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    for i, line in enumerate(lines, 1):
        if not line.strip():
            fail('%s line %d: blank line' % (where, i))
        out.append(strict_loads(line, '%s line %d' % (where, i)))
    return out


def read_file(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError as e:
        fail('cannot read %s: %s' % (path, e))


def read_pinned(path, expected, where):
    data = read_file(path)
    got = sha256_bytes(data)
    if got != expected:
        fail('%s: sha256 mismatch for %s (got %s, pinned %s)' % (where, path, got, expected))
    return data


def decode(data, where):
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError as e:
        fail('%s: not UTF-8: %s' % (where, e))


def req(d, key, where, kind=None):
    if not isinstance(d, dict) or key not in d:
        fail('%s: missing field %r' % (where, key))
    v = d[key]
    if kind is not None and (not isinstance(v, kind) or (isinstance(v, bool) and kind is not bool)):
        fail('%s: field %r has wrong type' % (where, key))
    return v


def pin(d, where):
    path, sha = req(d, 'path', where, str), req(d, 'sha256', where, str)
    if not SHA_RE.fullmatch(sha):
        fail('%s: malformed sha256' % where)
    return path, sha


def str_list(v, where):
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        fail('%s: expected a list of strings' % where)
    return v


def norm(s):
    s = unicodedata.normalize('NFKC', s).casefold().replace('\u2019', "'").replace('\u2018', "'")
    return ' '.join(s.split())


def tokens(s):
    return TOKEN_RE.findall(norm(s))


def rendered(stem, options):
    # View-rendering convention for span checks only; stored options keep their original order.
    return stem if not options else stem + '\nOptions: ' + '; '.join(sorted(options))


def options_sha(options):
    return sha256_text(json.dumps(options, ensure_ascii=False, separators=(',', ':')))


def clean(ep):
    # Endpoint copy without answer/gold-like keys.
    return {k: v for k, v in ep.items() if 'answer' not in k.casefold() and k.casefold() not in NO_KEY_FIELDS}


class Rules:
    def __init__(self, cfg):
        if req(cfg, 'schema', 'rules') != 'fixed-warning-rules-v1':
            fail('rules: unexpected schema')
        if cfg.get('no_threshold_tuning') is not True or cfg.get('no_auto_clearance') is not True:
            fail('rules: no_threshold_tuning and no_auto_clearance must be true')
        self.p = req(cfg, 'rules', 'rules', dict)
        if sorted(self.p) != sorted(RULE_IDS):
            fail('rules: rule set must be exactly %s' % (RULE_IDS,))
        self.stop = frozenset(str_list(req(cfg, 'stopwords', 'rules'), 'rules stopwords'))
        self.qty = frozenset(str_list(req(cfg, 'quantity_words', 'rules'), 'rules quantity_words'))
        self.moral = norm(req(cfg, 'moral_instruction', 'rules', str))
        if not self.moral:
            fail('rules: empty moral_instruction')
        self.exams = frozenset(e.casefold() for e in str_list(req(cfg, 'exam_prefixes', 'rules'), 'rules exam_prefixes'))
        self.exam_re = re.compile(req(cfg, 'exam_pattern', 'rules', str))
        self.seed = req(cfg, 'seed', 'rules', int)
        self._items, self._pairs = {}, {}

    def item(self, stem, options):
        key = (stem, tuple(options) if options else None)
        got = self._items.get(key)
        if got is None:
            n = norm(stem)
            excl = self.p['R3_LONG_SHARED_TEXT'].get('exclude_fixed_moral_instruction') is True
            body = TOKEN_RE.findall(n.replace(self.moral, ' ') if excl else n)  # R3/R4 token stream
            isnum = [t[0].isdigit() or t in self.qty for t in body]
            numtoks = []
            for t, f in zip(body, isnum):
                if not f:
                    numtoks.append(t)
                elif not numtoks or numtoks[-1] != 'NUM':
                    numtoks.append('NUM')
            scen = [TOKEN_RE.findall(m.group(1)) for m in SCEN_NUM_RE.finditer(n)]
            scen += [TOKEN_RE.findall(m.group(1)) for m in SCEN_COLON_RE.finditer(n)]
            got = {'norm': n, 'content': frozenset(t for t in TOKEN_RE.findall(n) if t not in self.stop),
                   'body': body, 'body_content': frozenset(t for t in body if t not in self.stop),
                   'words': frozenset(t for t, f in zip(body, isnum) if not f and t not in self.stop),
                   'has_num': any(isnum), 'tri': frozenset(zip(numtoks, numtoks[1:], numtoks[2:])),
                   'scen': scen, 'opts': collections.Counter(' '.join(tokens(o)) for o in options or ())}
            self._items[key] = got
        return got

    def exam(self, src):
        m = self.exam_re.fullmatch(src) if isinstance(src, str) else None
        if m is None or m.group('exam').casefold() not in self.exams:
            return None
        return [m.group('exam').casefold(), int(m.group('year')), int(m.group('grade'))]

    def evaluate(self, qstem, qopts, qsrc, cstem, copts, csrc):
        key = (qstem, tuple(qopts) if qopts else None, qsrc, cstem, tuple(copts) if copts else None, csrc)
        got = self._pairs.get(key)
        if got is None:
            got = self._evaluate(self.item(qstem, qopts), self.item(cstem, copts), qsrc, csrc)
            self._pairs[key] = got
        return got

    def _evaluate(self, a, b, qsrc, csrc):
        p, f, fired = self.p, {}, []
        f['R1_EXACT_ITEM'] = {'question_equal': a['norm'] == b['norm'],
                              'options_multiset_equal': a['opts'] == b['opts']}
        if all(f['R1_EXACT_ITEM'].values()):
            fired.append('R1_EXACT_ITEM')

        q = p['R2_OPTION_SCAFFOLD']
        opts = sorted(o for o in set(a['opts']) & set(b['opts']) if o)
        shared = len(a['content'] & b['content'])
        f['R2_OPTION_SCAFFOLD'] = {'shared_distinct_options': len(opts), 'shared_stem_content_tokens': shared,
                                   'shared_options_head': [o[:60] for o in opts[:6]]}
        if len(opts) >= q['min_distinct_options'] and shared >= q['min_shared_content_tokens']:
            fired.append('R2_OPTION_SCAFFOLD')

        q = p['R3_LONG_SHARED_TEXT']
        ta, tb = a['body'], b['body']
        r3 = {'tokens': [len(ta), len(tb)], 'sequence_compared': False,
              'shared_distinct_content_tokens': len(a['body_content'] & b['body_content'])}
        if (min(len(ta), len(tb)) >= q['min_tokens']
                and r3['shared_distinct_content_tokens'] >= q['min_distinct_content_tokens']):
            m = SequenceMatcher(None, ta, tb, autojunk=False).find_longest_match(0, len(ta), 0, len(tb))
            run = ta[m.a:m.a + m.size]
            distinct = len({t for t in run if t not in self.stop})
            r3.update(sequence_compared=True, longest_run_tokens=m.size, run_distinct_content_tokens=distinct,
                      query_token_offset=m.a, candidate_token_offset=m.b, run_excerpt=' '.join(run[:12]))
            if m.size >= q['min_tokens'] and distinct >= q['min_distinct_content_tokens']:
                fired.append('R3_LONG_SHARED_TEXT')
        f['R3_LONG_SHARED_TEXT'] = r3

        q = p['R4_NUMERIC_STORY']
        tri_a, tri_b = a['tri'], b['tri']
        dice = 2.0 * len(tri_a & tri_b) / (len(tri_a) + len(tri_b)) if (tri_a or tri_b) else 0.0
        shared = len(a['words'] & b['words'])
        f['R4_NUMERIC_STORY'] = {'tokens': [len(ta), len(tb)], 'has_numeric': [a['has_num'], b['has_num']],
                                 'numeric_trigram_dice': round(dice, 6), 'shared_content_tokens': shared}
        if (min(len(ta), len(tb)) >= q['min_tokens_each'] and a['has_num'] and b['has_num']
                and dice >= q['min_numeric_trigram_dice'] and shared >= q['min_shared_content_tokens']):
            fired.append('R4_NUMERIC_STORY')

        q = p['R5_SCENARIO_VARIANT']
        best = None
        for i, sa in enumerate(a['scen']):
            for j, sb in enumerate(b['scen']):
                if min(len(sa), len(sb)) < q['min_tokens_each']:
                    continue
                ratio = SequenceMatcher(None, sa, sb, autojunk=False).ratio()
                common = len({t for t in sa if t not in self.stop} & {t for t in sb if t not in self.stop})
                hit = ratio >= q['min_sequence_ratio'] and common >= q['min_shared_content_tokens']
                if best is None or (hit, ratio, common) > best[:3]:
                    best = (hit, ratio, common, i, j)
        r5 = {'segments': [len(a['scen']), len(b['scen'])]}
        if best is not None:
            r5.update(best_ratio=round(best[1], 6), shared_content_tokens=best[2],
                      query_segment=best[3], candidate_segment=best[4])
            if best[0]:
                fired.append('R5_SCENARIO_VARIANT')
        f['R5_SCENARIO_VARIANT'] = r5

        ea, eb = self.exam(qsrc), self.exam(csrc)
        same = ea is not None and ea == eb
        f['R6_EXAM_CLUE'] = {'query_source_id': qsrc, 'candidate_source_id': csrc, 'query_exam': ea,
                             'candidate_exam': eb, 'same_exam_year_grade': same, 'source_only_warning': True}
        if same:
            fired.append('R6_EXAM_CLUE')
        return {'fired': fired, 'features': f}


class Known:
    # Known relations are HOLD metadata only: never labels, unions, or detector ground truth.
    def __init__(self, doc, base_dir):
        self.records = req(doc, 'records', 'known_relations', list)
        self.excluded = str_list(req(doc, 'post_excluded_prior_query_ids', 'known_relations'),
                                 'known_relations post_excluded_prior_query_ids')
        self.index, self.pins = collections.defaultdict(list), {}
        for i, r in enumerate(self.records):
            w = 'known_relations /records/%d' % i
            pair = str_list(req(r, 'pair', w), w + '/pair')
            if len(pair) != 2 or pair[0] == pair[1]:
                fail('%s: pair must be two distinct ids' % w)
            if len(str_list(req(r, 'raw_tuple_sha256', w), w + '/raw_tuple_sha256')) not in (0, 2):
                fail('%s: raw_tuple_sha256 must have 0 or 2 entries' % w)
            if req(r, 'overall_class', w) not in ('A', 'B'):
                fail('%s: overall_class must be A or B' % w)
            prov = req(r, 'provenance', w, dict)
            path, sha = pin(prov, w + '/provenance')
            req(prov, 'pointer', w + '/provenance', str)
            path = path if os.path.isabs(path) else os.path.join(base_dir, path)
            if self.pins.setdefault(path, sha) != sha:
                fail('%s: conflicting provenance pins for %s' % (w, path))
            self.index[frozenset(pair)].append(i)

    def verify_pins(self, when):
        # One hash per distinct provenance file per pass, never per pair.
        for path in sorted(self.pins):
            read_pinned(path, self.pins[path], 'known_relations provenance (%s)' % when)


def check_manifest(m):
    for n in INPUTS:
        pin(req(m, n, 'manifest', dict), 'manifest ' + n)
    for k in ('expected_queries', 'post_seed', 'post_per_status'):
        req(m, k, 'manifest', int)
    for k in ('post_exclude_prior_query_ids', 'post_distinct_query_families', 'no_tuning_on_postaudit'):
        if req(m, k, 'manifest') is not True:
            fail('manifest: %s must be true' % k)


def endpoint_item(ep, stems, where):
    for k in ('id', 'raw_tuple_sha256', 'stem_sha256', 'confirmed_family_id'):
        req(ep, k, where, str)
    opts = req(ep, 'ordered_options', where)
    if opts is not None:
        str_list(opts, where + ' ordered_options')
    src = req(ep, 'source_id', where)
    if src is not None and not isinstance(src, str):
        fail('%s: source_id must be a string or null' % where)
    if req(ep, 'training_eligible', where) is not False:
        fail('%s: training_eligible must be false' % where)
    stem = stems.get(ep['stem_sha256'])
    if stem is None:
        fail('%s: question text for stem_sha256 %s missing from packet stems' % (where, ep['stem_sha256']))
    return stem, opts


def check_view(view, parents, text, where):
    parent = view.get('parent_id') if isinstance(view, dict) else None
    if not isinstance(parent, str) or parent not in parents:
        fail('%s: view parent_id missing or not the bound parent' % where)
    span = view.get('text_span')
    if not isinstance(span, str) or not span:
        fail('%s: text_span missing' % where)
    if sha256_text(span) != view.get('text_span_sha256'):
        fail('%s: text_span_sha256 mismatch' % where)
    if span not in text:
        fail('%s: text_span is not literal within the rendered item' % where)


def brief(ep):
    return {'id': ep['id'], 'raw_tuple_sha256': ep['raw_tuple_sha256'], 'stem_sha256': ep['stem_sha256'],
            'options_sha256': options_sha(ep['ordered_options']), 'confirmed_family_id': ep['confirmed_family_id'],
            'source_id': ep['source_id'], 'source_locator': ep.get('source_locator')}


def pending(ep):
    # Reported only: generic pending/split/placement metadata never creates a hold by itself.
    return {k: ep.get(k) for k in ('family_pending', 'family_status', 'family_placement', 'official_split',
                                   'training_eligible')}


def hold_reasons(family, q, c, cand, known, held):
    reasons, warnings = [], []
    for idx in known.index.get(frozenset((q['id'], c['id'])), ()):
        rec = known.records[idx]
        if not rec['raw_tuple_sha256']:
            check = 'unavailable'
        elif dict(zip(rec['pair'], rec['raw_tuple_sha256'])) == {q['id']: q['raw_tuple_sha256'],
                                                                 c['id']: c['raw_tuple_sha256']}:
            check = 'match'
        else:
            check = 'mismatch'
        if check != 'match':
            warnings.append({'record_index': idx, 'warning': 'known_relation_raw_hash_' + check, 'incomplete': True})
        reasons.append({'reason': 'known_pair', 'record_index': idx, 'provenance': rec['provenance'],
                        'raw_hash_check': check})
    if (c['confirmed_family_id'] == family or cand.get('within_query_confirmed_family') is True
            or c['id'] in (q.get('family_member_ids') or ())):
        reasons.append({'reason': 'same_confirmed_family', 'query_family': family,
                        'candidate_family': c['confirmed_family_id']})
    for side, ep in (('query', q), ('candidate', c)):
        if ep['confirmed_family_id'] in held:
            reasons.append({'reason': 'held_family_overlay', 'side': side, 'family_id': ep['confirmed_family_id']})
        if ep.get('exposed_audit_only') is True:
            reasons.append({'reason': 'exposed_audit_only', 'side': side})
        if ep.get('family_exclusions'):
            reasons.append({'reason': 'family_exclusions', 'side': side, 'exclusions': ep['family_exclusions']})
        if ep.get('source_extraction_flags'):
            reasons.append({'reason': 'adverse_source_extraction_flags', 'side': side,
                            'flags': ep['source_extraction_flags']})
    return reasons, warnings


def process(packets, rules, known, held):
    records, meta, seen = [], [], set()
    for line, pk in enumerate(packets, 1):
        where = 'retrieval line %d' % line
        qid = req(pk, 'query_id', where, str)
        if qid in seen:
            fail('%s: duplicate query_id %s' % (where, qid))
        seen.add(qid)
        stems = req(pk, 'stems', where, dict)
        for sha, text in stems.items():
            if not isinstance(text, str) or sha256_text(text) != sha:
                fail('%s: stems[%s] text does not hash to its key' % (where, sha))
        q = req(pk, 'query', where, dict)
        qtext, qopts = endpoint_item(q, stems, where + ' /query')
        family = req(pk, 'confirmed_family_id', where, str)
        if family != q['confirmed_family_id']:
            fail('%s: packet confirmed_family_id differs from the query endpoint' % where)
        views = req(pk, 'query_views', where, list)
        qparents, qrender = {qid, q['id'], q['raw_tuple_sha256'], q['stem_sha256']}, rendered(qtext, qopts)
        for vi, v in enumerate(views):
            check_view(v, qparents, qrender, '%s /query_views/%d' % (where, vi))
        meta.append({'query_id': qid, 'query_endpoint_id': q['id'], 'family': family})
        for lst in ('top_candidates', 'known_link_candidates'):
            for ci, cand in enumerate(req(pk, lst, where, list)):
                cw = '%s /%s/%d' % (where, lst, ci)
                c = req(cand, 'endpoint', cw, dict)
                ctext, copts = endpoint_item(c, stems, cw + '/endpoint')
                parent = req(cand, 'parent_id', cw, str)
                if parent not in (c['id'], c['raw_tuple_sha256'], c['stem_sha256']):
                    fail('%s: parent_id does not identify the candidate endpoint' % cw)
                wq = req(cand, 'winning_query_view', cw, int)
                if not 0 <= wq < len(views):
                    fail('%s: winning_query_view index out of range' % cw)
                rv = req(cand, 'winning_reference_view', cw, dict)
                check_view(rv, {parent}, rendered(ctext, copts), cw + '/winning_reference_view')
                feats = rules.evaluate(qtext, qopts, q['source_id'], ctext, copts, c['source_id'])
                reasons, warnings = hold_reasons(family, q, c, cand, known, held)
                records.append({
                    'packet_line': line, 'query_id': qid, 'candidate_list': lst, 'candidate_index': ci,
                    'candidate_pointer': '/%s/%d' % (lst, ci), 'query': brief(q), 'candidate': brief(c),
                    'similarity': cand.get('similarity'), 'rank': cand.get('rank'), 'full_rank': cand.get('full_rank'),
                    'winning_locators': {
                        'query_view_pointer': '/query_views/%d' % wq, 'query_view_parent_id': views[wq]['parent_id'],
                        'query_view_text_span_sha256': views[wq]['text_span_sha256'],
                        'reference_view_pointer': '/%s/%d/winning_reference_view' % (lst, ci),
                        'reference_view_parent_id': rv['parent_id'],
                        'reference_view_text_span_sha256': rv['text_span_sha256']},
                    'rule_features': feats,
                    'known_hold': {'reasons': reasons, 'warnings': warnings},
                    'status': 'HOLD_KNOWN' if reasons else ('FLAG_NEW' if feats['fired'] else 'LOW_SIGNAL'),
                    'pending_metadata': {'query': pending(q), 'candidate': pending(c)},
                    'source_family_clearance': 'PENDING', 'admitted': 0, 'active': None, 'proposed': None,
                    'training': False})
    return records, meta


def calibrate(doc, rules):
    # Feature-only comparison against qualitative expectations; no known-hold lookup, no tuning.
    report, fams, ids = [], set(), set()
    for k, rec in enumerate(req(doc, 'records', 'calibration', list)):
        where = 'calibration /records/%d' % k
        sid = req(rec, 'sample_id', where, str)
        eps = req(rec, 'endpoints', where, list)
        if len(eps) != 2:
            fail('%s: expected two endpoints' % where)
        items, shown = [], []
        for j, e in enumerate(eps):
            ew = '%s/endpoints/%d' % (where, j)
            ep = req(e, 'endpoint', ew, dict)
            fq = req(e, 'full_question', ew, str)
            for f in ('id', 'stem_sha256', 'confirmed_family_id'):
                req(ep, f, ew + '/endpoint', str)
            if sha256_text(fq) != ep['stem_sha256']:
                fail('%s: full_question does not hash to stem_sha256' % ew)
            opts = req(ep, 'ordered_options', ew + '/endpoint')
            if opts is not None:
                str_list(opts, ew + ' ordered_options')
            fams.add(ep['confirmed_family_id'])
            ids.add(ep['id'])
            items.append((fq, opts, ep.get('source_id')))
            shown.append({'endpoint': clean(ep), 'full_question': fq, 'full_question_sha256_verified': True})
        res = rules.evaluate(items[0][0], items[0][1], items[0][2], items[1][0], items[1][1], items[1][2])
        exp = CAL_EXPECT.get(sid)
        missing = [r for r in exp['must_fire'] if r not in res['fired']] if exp else []
        unexpected = [r for r in res['fired'] if r in exp['must_not_fire']] if exp else []
        report.append({'sample_id': sid, 'previous_relation_reference_only': rec.get('previous_relation'),
                       'endpoints': shown, 'rule_features': res, 'expected_qualitative': exp,
                       'missing_expected_rules': missing, 'unexpected_rules': unexpected,
                       'meets_expectation': (not missing and not unexpected) if exp else None})
    return report, fams, ids


def select_post(records, meta, m, known, cal_fams, cal_ids):
    excluded = set(known.excluded)
    hit = [x for x in meta if x['query_id'] in excluded or x['query_endpoint_id'] in excluded]
    excl_fams = {x['family'] for x in hit}
    pools = {s: collections.defaultdict(list) for s in POST_STATUS_ORDER}
    for i, r in enumerate(records):
        qf, cf = r['query']['confirmed_family_id'], r['candidate']['confirmed_family_id']
        if (r['status'] in pools and qf not in excl_fams and r['query_id'] not in excluded
                and qf not in cal_fams and cf not in cal_fams
                and r['query']['id'] not in cal_ids and r['candidate']['id'] not in cal_ids):
            pools[r['status']][qf].append(i)
    rng = random.Random(m['post_seed'])
    used, chosen, shortfall = set(), [], {}
    for s in POST_STATUS_ORDER:
        got = 0
        for _ in range(m['post_per_status']):
            fams = sorted(f for f in pools[s] if f not in used)
            if not fams:
                break
            fam = rng.choice(fams)
            chosen.append((s, rng.choice(sorted(pools[s][fam]))))
            used.add(fam)
            got += 1
        shortfall[s] = m['post_per_status'] - got
    sel = {'eligible_query_families': {s: len(pools[s]) for s in POST_STATUS_ORDER}, 'shortfall': shortfall,
           'excluded_prior_query_ids_listed': len(excluded), 'excluded_prior_query_ids_matched': len(hit),
           'excluded_query_families': len(excl_fams), 'calibration_families_excluded': len(cal_fams),
           'calibration_endpoint_ids_excluded': len(cal_ids)}
    return chosen, sel


def post_entry(k, status, rec, packets):
    pk = packets[rec['packet_line'] - 1]
    cand = pk[rec['candidate_list']][rec['candidate_index']]
    q, c = pk['query'], cand['endpoint']
    return {'sample_id': 'post-%02d' % k, 'status': status, 'packet_line': rec['packet_line'],
            'query_id': rec['query_id'], 'candidate_pointer': rec['candidate_pointer'],
            'query_endpoint': clean(q), 'query_full_question': pk['stems'][q['stem_sha256']],
            'candidate_endpoint': clean(c), 'candidate_full_question': pk['stems'][c['stem_sha256']],
            'winning_query_view': pk['query_views'][cand['winning_query_view']],
            'winning_reference_view': cand['winning_reference_view'], 'similarity': cand.get('similarity'),
            'rank': cand.get('rank'), 'full_rank': cand.get('full_rank'),
            'rule_features': rec['rule_features'], 'known_hold': rec['known_hold'],
            'source_family_clearance': 'PENDING', 'admitted': 0, 'training': False}


def dump_json(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=1) + '\n').encode('utf-8')


def dump_jsonl(rows):
    return ''.join(json.dumps(r, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n'
                   for r in rows).encode('utf-8')


def summarize(m, mpath, mbytes, packets, records, cal, sel, chosen, known, held, out):
    status, hits, reasons, pend = (collections.Counter() for _ in range(4))
    by_status = {s: collections.Counter() for s in STATUSES}
    warned = 0
    for r in records:
        status[r['status']] += 1
        for rule in r['rule_features']['fired']:
            hits[rule] += 1
            by_status[r['status']][rule] += 1
        reasons.update({x['reason'] for x in r['known_hold']['reasons']})
        warned += bool(r['known_hold']['warnings'])
        pend.update({v for side in ('query', 'candidate')
                     for v in (r['pending_metadata'][side]['family_pending'] or []) if isinstance(v, str)})
    code = os.path.abspath(__file__)
    return {
        'schema': 'fixed-warning-checker-summary-v1',
        'queries': len(packets), 'expected_queries': m['expected_queries'], 'pair_occurrences': len(records),
        'status_counts': {s: status[s] for s in STATUSES},
        'rule_hits': {r: hits[r] for r in RULE_IDS},
        'rule_hits_by_status': {s: {r: by_status[s][r] for r in RULE_IDS} for s in STATUSES},
        'known_hold_reason_occurrences': dict(sorted(reasons.items())),
        'known_relation_incomplete_warning_occurrences': warned,
        'pending_flag_occurrences': dict(sorted(pend.items())),
        'manifest': {'path': mpath, 'sha256': sha256_bytes(mbytes)},
        'inputs': {n: {'path': m[n]['path'], 'sha256': m[n]['sha256'], 'verified_before_and_after': True}
                   for n in INPUTS},
        'known_provenance_pins_verified_before_and_after': [{'path': p, 'sha256': known.pins[p]}
                                                            for p in sorted(known.pins)],
        'known_relation_records': len(known.records), 'held_overlay_family_ids': len(held),
        'code': {'path': code, 'sha256': sha256_bytes(read_file(code))},
        'config': {'rules_sha256': m['rules']['sha256'], 'seed': m['post_seed'],
                   'post_per_status': m['post_per_status'], 'threshold_changes': 0},
        'calibration': {'records': len(cal),
                        'expectation_misses': [c['sample_id'] for c in cal if c['meets_expectation'] is not True]},
        'post_sample': {'selected': {s: sum(1 for x, _ in chosen if x == s) for s in POST_STATUS_ORDER},
                        'shortfall': sel['shortfall']},
        'outputs_sha256': {k: sha256_bytes(v) for k, v in sorted(out.items())},
        'source_eligibility': False, 'source_family_clearance': 'PENDING', 'automatic_clearances': 0,
        'admitted': 0, 'training': False, 'labels_assigned': 0}


def build(manifest_path):
    mpath = os.path.abspath(manifest_path)
    mbytes = read_file(mpath)
    m = strict_loads(decode(mbytes, 'manifest'), 'manifest')
    check_manifest(m)
    raw = {n: read_pinned(m[n]['path'], m[n]['sha256'], n) for n in INPUTS}
    docs = {n: strict_loads(decode(raw[n], n), n) for n in INPUTS if n != 'retrieval'}
    rules = Rules(docs['rules'])
    if rules.seed != m['post_seed']:
        fail('manifest post_seed differs from the frozen rules seed')
    held = frozenset(str_list(req(docs['holds_overlay'], HOLD_FIELD, 'holds_overlay'), 'holds_overlay ' + HOLD_FIELD))
    known = Known(docs['known_relations'], os.path.dirname(os.path.abspath(m['known_relations']['path'])))
    known.verify_pins('before')
    packets = parse_jsonl(decode(raw['retrieval'], 'retrieval'), 'retrieval')
    if len(packets) != m['expected_queries']:
        fail('retrieval: %d packets, expected %d' % (len(packets), m['expected_queries']))
    records, meta = process(packets, rules, known, held)
    cal, cal_fams, cal_ids = calibrate(docs['calibration'], rules)
    chosen, sel = select_post(records, meta, m, known, cal_fams, cal_ids)
    # Every input and provenance pin must still match after all computation.
    if sha256_bytes(read_file(mpath)) != sha256_bytes(mbytes):
        fail('manifest changed during the run')
    for n in INPUTS:
        read_pinned(m[n]['path'], m[n]['sha256'], n + ' (after)')
    known.verify_pins('after')
    out = {'pairs.jsonl': dump_jsonl(records)}
    out['calibration-results.json'] = dump_json({
        'schema': 'calibration-results-v1', 'knownhold_lookup_used': False, 'threshold_changes': 0,
        'records': cal, 'expectation_misses': [c['sample_id'] for c in cal if c['meets_expectation'] is not True]})
    out['post-sample.json'] = dump_json({
        'schema': 'post-sample-v1', 'seed': m['post_seed'], 'per_status': m['post_per_status'],
        'status_order': list(POST_STATUS_ORDER), 'selection': sel,
        'method': ('Family-first: seeded uniform choice among sorted eligible unused query families, then uniform '
                   'choice of one occurrence (packet order) within that family and status; query families distinct '
                   'across all strata; shortfalls reported, never refilled; no labels or outcomes read.'),
        'samples': [post_entry(k, s, records[i], packets) for k, (s, i) in enumerate(chosen, 1)]})
    out['summary.json'] = dump_json(summarize(m, mpath, mbytes, packets, records, cal, sel, chosen, known, held, out))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Deterministic fixed-rule warning checker (never clears).')
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--out', required=True, help='new directory; must not exist')
    args = ap.parse_args(argv)
    if os.path.lexists(args.out):
        print('refusing: output %s already exists' % args.out, file=sys.stderr)
        return 2
    started, t0 = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), time.monotonic()
    try:
        out = build(args.manifest)
    except InputError as e:
        print('INPUT FAILURE: %s' % e, file=sys.stderr)
        return 2
    try:
        os.mkdir(args.out)
    except FileExistsError:
        print('refusing: output %s already exists' % args.out, file=sys.stderr)
        return 2
    for name in sorted(out):
        with open(os.path.join(args.out, name), 'xb') as f:
            f.write(out[name])
    runtime = {'note': 'runtime metadata only; excluded from byte-identity', 'started_utc': started,
               'finished_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
               'elapsed_seconds': round(time.monotonic() - t0, 3), 'python': sys.version,
               'optimize_flag': sys.flags.optimize, 'argv': list(sys.argv if argv is None else argv),
               'out': os.path.abspath(args.out)}
    with open(os.path.join(args.out, 'runtime.json'), 'xb') as f:
        f.write(dump_json(runtime))
    print('wrote %d artifacts + runtime.json to %s' % (len(out), args.out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
