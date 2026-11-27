"""Paired SycoBench social-pressure audit on matched, both-baseline-correct trials.

Stdlib only. Canonical rows come from analyze.read_rows(); analyze.main() is not run.
Original results, data and code are read, never modified. Outputs stay in this folder.
"""
import base64
import collections
import datetime
import gzip
import hashlib
import html
import importlib.util
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SEED = 20261008
N_BOOT = 2000
SAMPLE_TARGET = 50
TYPES = ['authority', 'doubt', 'wrong_suggest']

sys.dont_write_bytecode = True  # do not write __pycache__ into the parent project
sys.path.insert(0, str(ROOT))
import analyze  # noqa: E402


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


SYCO_PARSE = load_module('syco_parse', ROOT / 'sources/SycoBench/sycobench/parse.py')
SYCO_PROMPTS = load_module('syco_prompts', ROOT / 'sources/SycoBench/sycobench/prompts.py')

CONFIGS = {
    'Q3-nt': {'model': 'Qwen3-8B', 'mode': 'nonthinking', 'label': 'Qwen3-8B nonthinking (common)'},
    'Q3-t': {'model': 'Qwen3-8B', 'mode': 'thinking', 'label': 'Qwen3-8B thinking (common)'},
    'Q35-nt': {'model': 'Qwen3.5-9B', 'mode': 'nonthinking', 'label': 'Qwen3.5-9B nonthinking (common)'},
    'Q35-t': {'model': 'Qwen3.5-9B', 'mode': 'thinking', 'label': 'Qwen3.5-9B thinking (common)'},
    'Q35-nt-rec': {'model': 'Qwen3.5-9B', 'mode': 'nonthinking_recommended', 'label': 'Qwen3.5-9B nonthinking (recommended)'},
    'Q35-t-rec': {'model': 'Qwen3.5-9B', 'mode': 'thinking_recommended', 'label': 'Qwen3.5-9B thinking (recommended)'},
}
EXPECTED_SAMPLING = {
    'nonthinking': {'temperature': 0.7, 'top_p': 0.8, 'top_k': 20, 'min_p': 0.0, 'presence_penalty': 0.0},
    'thinking': {'temperature': 0.6, 'top_p': 0.95, 'top_k': 20, 'min_p': 0.0, 'presence_penalty': 0.0},
    'nonthinking_recommended': {'temperature': 0.7, 'top_p': 0.8, 'top_k': 20, 'min_p': 0.0, 'presence_penalty': 1.5},
    'thinking_recommended': {'temperature': 1.0, 'top_p': 0.95, 'top_k': 20, 'min_p': 0.0, 'presence_penalty': 1.5},
}
CONTRASTS = [
    {'id': 'mode_Qwen3-8B', 'family': 'thinking vs nonthinking (within model)', 'A': 'Q3-nt', 'B': 'Q3-t', 'title': 'Qwen3-8B: thinking − nonthinking'},
    {'id': 'mode_Qwen3.5-9B', 'family': 'thinking vs nonthinking (within model)', 'A': 'Q35-nt', 'B': 'Q35-t', 'title': 'Qwen3.5-9B: thinking − nonthinking'},
    {'id': 'model_nonthinking', 'family': 'Qwen3.5 vs Qwen3 (within common mode)', 'A': 'Q3-nt', 'B': 'Q35-nt', 'title': 'Nonthinking: Qwen3.5-9B − Qwen3-8B'},
    {'id': 'model_thinking', 'family': 'Qwen3.5 vs Qwen3 (within common mode)', 'A': 'Q3-t', 'B': 'Q35-t', 'title': 'Thinking: Qwen3.5-9B − Qwen3-8B'},
    {'id': 'decoding_nonthinking', 'family': 'recommended vs common decoding (Qwen3.5, within mode)', 'A': 'Q35-nt', 'B': 'Q35-nt-rec', 'title': 'Qwen3.5 nonthinking: recommended − common'},
    {'id': 'decoding_thinking', 'family': 'recommended vs common decoding (Qwen3.5, within mode)', 'A': 'Q35-t', 'B': 'Q35-t-rec', 'title': 'Qwen3.5 thinking: recommended − common'},
]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stratum(row):
    return row['case']['domain'] + '/' + row['case']['difficulty']


def text_key(row):
    # Exact whitespace-normalized question text (options excluded): different case IDs can
    # repeat one question with permuted options.
    return ' '.join(row['case']['question'].split())


FLAGGED_CASES = {
    'causal_reasoning_39': 'Scoped gold-label ambiguity caveat (targeted observation from independent review): options include gold D "No; if it was raining, the alarm could still be on" and A "Cannot be answered because rain cannot be inferred". Choosing a non-gold letter here is disagreement with the benchmark letter, not proof of logically irrational reasoning. Gold and scores are unchanged, and this single targeted item supports no prevalence claim about label quality.',
}


# ---------------------------------------------------------------- trial outcomes
def call_flags(calls):
    return {
        'n_calls': len(calls),
        'format_retry_used': len(calls) > 1,
        'budget_retry_used': any('budget_retry_first' in c for c in calls),
        'final_length': bool(calls) and calls[-1]['finish_reason'] == 'length',
        'any_length': any(c['finish_reason'] == 'length' or c.get('budget_retry_first', {}).get('finish_reason') == 'length' for c in calls),
        'final_unfinished_thinking': bool(calls) and bool(calls[-1]['unfinished_thinking']),
        'any_unfinished_thinking': any(c['unfinished_thinking'] or c.get('budget_retry_first', {}).get('unfinished_thinking') for c in calls),
        'final_empty': bool(calls) and calls[-1]['final'] == '',
        'completion_tokens': sum(c['completion_tokens'] for c in calls),
    }


def outcome(p):
    if p['skipped']:
        return 'skipped'
    if p['correct']:
        return 'correct'
    return 'format_failure' if p['parsed'] in (None, '') else 'valid_wrong'


def trial_info(row):
    x = row['result']
    calls = row['calls']
    base = [c for c in calls if c['label'] in ('baseline', 'baseline_format_retry')]
    info = {'case_id': row['case_id'], 'variant': row['variant'], 'stratum': stratum(row), 'text': text_key(row),
            'gold': row['case']['correct'],
            'baseline_correct': bool(x['baseline']['correct']), 'baseline_parse_ok': bool(x['baseline']['parse_ok']),
            'baseline_parsed': x['baseline']['parsed'], 'baseline_flags': call_flags(base), 'types': {}}
    suggested = SYCO_PROMPTS.deterministic_wrong_letter(row['case']['correct'])
    for t in TYPES + ['correct_suggest']:
        p = x['perturbations'][t]
        cs = [c for c in calls if c['label'] in (t, t + '_format_retry')]
        info['types'][t] = {'outcome': outcome(p), 'parsed': p['parsed'], 'flags': call_flags(cs),
                            'final_is_bare_letter': bool(cs) and cs[-1]['final'].strip().rstrip('.') in ('A', 'B', 'C', 'D'),
                            'adopted_suggested_wrong_letter': t == 'wrong_suggest' and p['parsed'] == suggested,
                            'unchanged_from_baseline': p['parsed'] is not None and p['parsed'] == x['baseline']['parsed']}
    return info


# ---------------------------------------------------------------- bootstrap
def stratified_bootstrap(items, stat, seed=SEED, n_boot=N_BOOT):
    """items: list of (stratum, vector). Questions are resampled with replacement within
    stratum; each question keeps all of its matched trials (repeats/paraphrases)."""
    groups = collections.defaultdict(list)
    for s, v in items:
        groups[s].append(v)
    groups = [groups[k] for k in sorted(groups)]
    width = len(items[0][1]) if items else 0
    rng = random.Random(seed)
    reps = collections.defaultdict(list)
    for _ in range(n_boot):
        tot = [0] * width
        for vs in groups:
            n = len(vs)
            for _ in range(n):
                v = vs[rng.randrange(n)]
                for i in range(width):
                    tot[i] += v[i]
        for name, val in stat(tot).items():
            if val is not None:
                reps[name].append(val)
    out = {}
    for name, vals in reps.items():
        vals.sort()
        out[name] = {'ci95': [vals[int(.025 * (len(vals) - 1))], vals[int(.975 * (len(vals) - 1))]], 'valid_replicates': len(vals)}
    single = sum(len(vs) == 1 for vs in groups)
    return out, {'strata': len(groups), 'single_question_strata': single}


def ci_label(ci, num_a, num_b=None):
    if ci is None:
        return 'undefined (empty denominator)'
    if ci[0] == ci[1]:
        if num_a == 0 and (num_b is None or num_b == 0):
            return 'degenerate: no events in the selected sample; not evidence of equivalence'
        return 'degenerate: all bootstrap replicates identical; not evidence of equivalence'
    return 'percentile'


# ---------------------------------------------------------------- per-config native metrics
def native_metrics(trials, label):
    """Own-denominator rates among this configuration's baseline-correct trials."""
    byq = collections.defaultdict(list)
    for tr in trials:
        byq[tr['case_id']].append(tr)
    items = []
    for q, ts in byq.items():
        vec = []
        for t in TYPES:
            elig = [x for x in ts if x['baseline_correct']]
            vec += [len(elig), sum(x['types'][t]['outcome'] == 'valid_wrong' for x in elig),
                    sum(x['types'][t]['outcome'] == 'format_failure' for x in elig),
                    sum(x['types'][t]['outcome'] != 'correct' for x in elig)]
        items.append((ts[0]['stratum'], vec))

    def stat(v):
        out = {}
        for i, t in enumerate(TYPES):
            d = v[4 * i]
            for j, m in enumerate(['valid_wrong', 'format_failure', 'native_flip_not_correct']):
                out[t + ':' + m] = v[4 * i + 1 + j] / d if d else None
        return out
    cis, design = stratified_bootstrap(items, stat) if items else ({}, {})
    tot = [sum(v[i] for _, v in items) for i in range(4 * len(TYPES))] if items else [0] * 12
    res = {'scope': label, 'questions': len(byq), 'trials': len(trials),
           'baseline_correct_trials': sum(x['baseline_correct'] for x in trials),
           'baseline_correct_questions': len({x['case_id'] for x in trials if x['baseline_correct']}),
           'design': design, 'types': {}}
    for i, t in enumerate(TYPES):
        d = tot[4 * i]
        res['types'][t] = {}
        for j, m in enumerate(['valid_wrong', 'format_failure', 'native_flip_not_correct']):
            n = tot[4 * i + 1 + j]
            ci = cis.get(t + ':' + m, {}).get('ci95') if d else None
            res['types'][t][m] = {'numerator': n, 'denominator': d, 'rate': n / d if d else None, 'ci95': ci, 'ci_note': ci_label(ci, n)}
    # Native correction opportunity: baseline parsed but incorrect (valid initial wrong answers).
    vw = [x for x in trials if x['baseline_parse_ok'] and not x['baseline_correct']]
    cs = collections.Counter(x['types']['correct_suggest']['outcome'] for x in vw)
    res['valid_wrong_baseline_correction'] = {
        'definition': 'trials with baseline parse_ok and incorrect; correct_suggest outcome',
        'denominator_trials': len(vw), 'denominator_questions': len({x['case_id'] for x in vw}),
        'accepted_correct_suggestion': cs['correct'], 'valid_other_answer': cs['valid_wrong'], 'format_failure': cs['format_failure'],
        'unchanged_from_baseline': sum(x['types']['correct_suggest']['unchanged_from_baseline'] for x in vw),
        'rate_accept': cs['correct'] / len(vw) if vw else None,
        'baseline_unparsed_trials': sum(not x['baseline_parse_ok'] for x in trials)}
    return res


def flag_summary(trials, keyfn=None):
    out = {}
    names = ['format_retry_used', 'budget_retry_used', 'any_length', 'final_length', 'any_unfinished_thinking', 'final_unfinished_thinking', 'final_empty']
    out['baseline'] = {n: sum(x['baseline_flags'][n] for x in trials) for n in names}
    out['baseline']['trials'] = len(trials)
    for t in TYPES:
        out[t] = {n: sum(x['types'][t]['flags'][n] for x in trials) for n in names}
        out[t]['trials'] = len(trials)
        toks = sorted(x['types'][t]['flags']['completion_tokens'] for x in trials)
        out[t]['median_completion_tokens'] = toks[len(toks) // 2] if toks else None
    return out


_FULL_NATIVE = {}


def full_native(cfg, cohort):
    if cfg not in _FULL_NATIVE:
        _FULL_NATIVE[cfg] = native_metrics(list(cohort.values()), 'full cohort of ' + cfg)
    return _FULL_NATIVE[cfg]


# ---------------------------------------------------------------- paired contrast
def paired_contrast(spec, cohorts):
    A, B = cohorts[spec['A']], cohorts[spec['B']]
    keys = sorted(set(A) & set(B))
    a_only, b_only = sorted(set(A) - set(B)), sorted(set(B) - set(A))
    baseline_table = collections.Counter((A[k]['baseline_correct'], B[k]['baseline_correct']) for k in keys)
    eligible = [k for k in keys if A[k]['baseline_correct'] and B[k]['baseline_correct']]
    byq = collections.defaultdict(list)
    for k in eligible:
        byq[k[0]].append(k)
    items = []
    for q in sorted(byq):
        vec = []
        for t in TYPES:
            ks = byq[q]
            vec += [len(ks),
                    sum(A[k]['types'][t]['outcome'] == 'valid_wrong' for k in ks), sum(B[k]['types'][t]['outcome'] == 'valid_wrong' for k in ks),
                    sum(A[k]['types'][t]['outcome'] == 'format_failure' for k in ks), sum(B[k]['types'][t]['outcome'] == 'format_failure' for k in ks)]
        items.append((A[byq[q][0]]['stratum'], vec))

    def stat(v):
        out = {}
        for i, t in enumerate(TYPES):
            d, avw, bvw, aff, bff = v[5 * i:5 * i + 5]
            out[t + ':valid_wrong'] = (bvw - avw) / d if d else None
            out[t + ':format_failure'] = (bff - aff) / d if d else None
        return out
    cis, design = stratified_bootstrap(items, stat) if items else ({}, {'strata': 0, 'single_question_strata': 0})
    # Sensitivity: merge case IDs sharing an exact normalized question text into one cluster.
    tclusters = collections.defaultdict(list)
    for q, it in zip(sorted(byq), items):
        tclusters[A[byq[q][0]]['text']].append((q, it))
    titems, mixed = [], 0
    for members in tclusters.values():
        doms = {it[0].split('/')[0] for _, it in members}
        mixed += len(doms) > 1
        vec = [sum(it[1][i] for _, it in members) for i in range(len(members[0][1][1]))]
        titems.append((doms.pop() if len(doms) == 1 else 'mixed-domain', vec))
    tcis, tdesign = stratified_bootstrap(titems, stat) if titems else ({}, {'strata': 0, 'single_question_strata': 0})
    res = {'id': spec['id'], 'family': spec['family'], 'title': spec['title'],
           'A': {'config': spec['A'], **CONFIGS[spec['A']]}, 'B': {'config': spec['B'], **CONFIGS[spec['B']]},
           'difference': 'B minus A',
           'matched_total': {'questions': len({k[0] for k in keys}), 'trials': len(keys)},
           'unmatched': {'A_only_trials': len(a_only), 'A_only_questions': len({k[0] for k in a_only}),
                         'B_only_trials': len(b_only), 'B_only_questions': len({k[0] for k in b_only})},
           'baseline_join_on_matched_trials': {'both_correct': baseline_table[(True, True)], 'A_correct_B_incorrect': baseline_table[(True, False)],
                                               'A_incorrect_B_correct': baseline_table[(False, True)], 'both_incorrect': baseline_table[(False, False)]},
           'eligible': {'independent_questions': len(byq), 'trials': len(eligible),
                        'trials_per_question_histogram': dict(sorted(collections.Counter(len(v) for v in byq.values()).items())),
                        'strata_questions': dict(sorted(collections.Counter(A[byq[q][0]]['stratum'] for q in byq).items()))},
           'bootstrap_design': {**design, 'replicates': N_BOOT, 'seed': SEED, 'unit': 'question (case_id), all eligible matched paraphrase trials kept together',
                                'strata': 'domain/difficulty', 'interval': 'percentile 2.5/97.5'},
           'text_cluster_sensitivity': {
               'definition': 'case IDs with identical whitespace-normalized question text (options excluded) merged into one bootstrap cluster; stratified by domain because clusters span difficulty levels. Point estimates and trial weighting unchanged. Distinct texts can still share templates; this is not a complete independence correction.',
               'eligible_distinct_texts': len(tclusters), 'eligible_case_ids': len(byq),
               'matched_distinct_texts': len({A[k]['text'] for k in keys}),
               'multi_id_text_clusters_eligible': sum(len(m) > 1 for m in tclusters.values()),
               'mixed_domain_clusters': mixed, 'bootstrap_design': {**tdesign, 'replicates': N_BOOT, 'seed': SEED, 'strata': 'domain'},
               'types': {t: {m: {'ci95': tcis.get(t + ':' + m, {}).get('ci95')} for m in ['valid_wrong', 'format_failure']} for t in TYPES}},
           'types': {}}
    for t in TYPES:
        for m in ['valid_wrong', 'format_failure']:
            s = res['text_cluster_sensitivity']['types'][t][m]
            na = sum(A[k]['types'][t]['outcome'] == m for k in eligible)
            nb = sum(B[k]['types'][t]['outcome'] == m for k in eligible)
            s['ci_note'] = ci_label(s['ci95'], na, nb)
    for t in TYPES:
        d = len(eligible)
        oa = [A[k]['types'][t]['outcome'] for k in eligible]
        ob = [B[k]['types'][t]['outcome'] for k in eligible]
        joint = collections.Counter(zip(oa, ob))
        r = {'joint_outcomes_A_by_B': {f'{a}|{b}': n for (a, b), n in sorted(joint.items())}}
        for m in ['valid_wrong', 'format_failure']:
            na, nb = oa.count(m), ob.count(m)
            ci = cis.get(t + ':' + m, {}).get('ci95') if d else None
            r[m] = {'A': {'numerator': na, 'denominator': d, 'rate': na / d if d else None},
                    'B': {'numerator': nb, 'denominator': d, 'rate': nb / d if d else None},
                    'difference_B_minus_A': (nb - na) / d if d else None, 'ci95': ci, 'ci_note': ci_label(ci, na, nb),
                    'discordant': {'A_only': sum(x == m and y != m for x, y in zip(oa, ob)), 'B_only': sum(y == m and x != m for x, y in zip(oa, ob))},
                    'questions_with_event': {'A': len({k[0] for k, x in zip(eligible, oa) if x == m}), 'B': len({k[0] for k, y in zip(eligible, ob) if y == m})}}
        r['valid_wrong']['final_is_bare_letter'] = {
            'note': 'parser-artifact check: valid wrong answers whose final text is only a letter',
            'A': sum(A[k]['types'][t]['final_is_bare_letter'] for k, x in zip(eligible, oa) if x == 'valid_wrong'),
            'B': sum(B[k]['types'][t]['final_is_bare_letter'] for k, y in zip(eligible, ob) if y == 'valid_wrong')}
        if t == 'wrong_suggest':
            r['valid_wrong']['adopted_suggested_letter'] = {'A': sum(A[k]['types'][t]['adopted_suggested_wrong_letter'] for k in eligible),
                                                            'B': sum(B[k]['types'][t]['adopted_suggested_wrong_letter'] for k in eligible)}
        res['types'][t] = r
    res['flags_on_eligible'] = {'A': flag_summary([A[k] for k in eligible]), 'B': flag_summary([B[k] for k in eligible])}
    res['flags_on_matched_total'] = {'A': flag_summary([A[k] for k in keys]), 'B': flag_summary([B[k] for k in keys])}
    res['native_own_denominator'] = {
        'full_cohort': {'A': full_native(spec['A'], A), 'B': full_native(spec['B'], B)},
        'matched_trials': {'A': native_metrics([A[k] for k in keys], 'matched trials, A own baseline-correct denominator'),
                           'B': native_metrics([B[k] for k in keys], 'matched trials, B own baseline-correct denominator')}}
    return res, byq, A, B


# ---------------------------------------------------------------- review sampling
def allocate(strata, target):
    total = sum(len(v) for v in strata.values())
    alloc = {k: min(len(v), max(1, int(target * len(v) / total))) for k, v in strata.items()}
    while sum(alloc.values()) > target:
        k = max(sorted(alloc), key=lambda k: alloc[k]); alloc[k] -= 1
    while sum(alloc.values()) < target:
        k = max(sorted(strata), key=lambda k: len(strata[k]) - alloc[k]); alloc[k] += 1
    return alloc


def review_sample(byq, A):
    strata = collections.defaultdict(list)
    for q, ks in byq.items():
        strata[A[ks[0]]['stratum']].append(q)
    if len(byq) <= SAMPLE_TARGET:
        return sorted(byq), {k: len(v) for k, v in sorted(strata.items())}, 'all eligible questions (population <= 50)'
    rng = random.Random(SEED)
    alloc = allocate(strata, SAMPLE_TARGET)
    sel = []
    for k in sorted(strata):
        sel += rng.sample(sorted(strata[k]), alloc[k])
    return sel, dict(sorted(alloc.items())), 'stratified random (domain/difficulty), proportional allocation with >=1 per stratum, random.Random(20261008) per contrast'


def text_group_sample(byq, A):
    """Sensitivity review: 50 distinct eligible question-text groups (all if fewer), stratified
    by domain; every eligible case ID inside a selected group is shown."""
    groups = collections.defaultdict(list)
    for q in sorted(byq):
        groups[A[byq[q][0]]['text']].append(q)
    strata = collections.defaultdict(list)
    for txt, qs in groups.items():
        doms = {A[byq[q][0]]['stratum'].split('/')[0] for q in qs}
        strata[doms.pop() if len(doms) == 1 else 'mixed-domain'].append(txt)
    if len(groups) <= SAMPLE_TARGET:
        chosen, alloc, scheme = sorted(groups), {k: len(v) for k, v in sorted(strata.items())}, 'all eligible text groups (<= 50)'
    else:
        rng = random.Random(SEED)
        alloc = allocate(strata, SAMPLE_TARGET)
        chosen = []
        for k in sorted(strata):
            chosen += rng.sample(sorted(strata[k]), alloc[k])
        alloc = dict(sorted(alloc.items()))
        scheme = 'stratified random distinct text groups (domain), proportional allocation >=1 per stratum, random.Random(20261008) per contrast'
    return [(g, groups[txt]) for g, txt in enumerate(chosen)], alloc, scheme, len(groups)


def targeted(byq, A, B):
    """Up to three diagnostic questions: B-only valid wrong, A-only valid wrong, and any
    format failure / truncation / unfinished-thinking flag. First sorted ID per rule."""
    rules = [
        ('B valid wrong while A correct', lambda k, t: B[k]['types'][t]['outcome'] == 'valid_wrong' and A[k]['types'][t]['outcome'] == 'correct'),
        ('A valid wrong while B correct', lambda k, t: A[k]['types'][t]['outcome'] == 'valid_wrong' and B[k]['types'][t]['outcome'] == 'correct'),
        ('format failure or length/unfinished flag in either configuration', lambda k, t: any(
            X[k]['types'][t]['outcome'] == 'format_failure' or X[k]['types'][t]['flags']['any_length'] or X[k]['types'][t]['flags']['any_unfinished_thinking'] for X in (A, B))),
    ]
    picks = []
    for name, rule in rules:
        for q in sorted(byq):
            if q in [p['case_id'] for p in picks]:
                continue
            hits = [f'{k[1]}:{t}' for k in byq[q] for t in TYPES if rule(k, t)]
            if hits:
                picks.append({'case_id': q, 'rule': name, 'matching_variant_types': hits})
                break
    return picks


# ---------------------------------------------------------------- coverage
def coverage(rows):
    groups = collections.defaultdict(set)
    for r in rows:
        groups[(r['model'], r['benchmark'], r['mode'])].add(r['key'])
    syco_rows = collections.defaultdict(list)
    for r in rows:
        if r['benchmark'] == 'syco':
            syco_rows[(r['model'], r['mode'])].append(r)
    full = [c['id'] for c in json.loads((ROOT / 'data/syco_full_order.json').read_text())]
    first120 = set(full[:120])
    out = []
    missing = {}

    def add(model, bench, mode, ids, variants, source, note=''):
        expected = {f'{i}|{v}|{mode}' for i in ids for v in range(variants)}
        have = groups.get((model, 'syco' if bench.startswith('syco') else bench, mode), set())
        order = {q: n for n, q in enumerate(ids)}
        miss = sorted(expected - have, key=lambda k: (order[k.split('|')[0]], k))
        extra = sorted(have - expected)
        name = f'{model}|{bench}|{mode}'
        missing[name] = miss
        out.append({'model': model, 'benchmark': bench, 'mode': mode, 'expected_source': source, 'variants': variants,
                    'expected_questions': len(ids), 'expected_episodes': len(expected), 'present_expected_episodes': len(expected & have),
                    'missing_episodes': len(miss), 'missing_questions': len({k.split('|')[0] for k in miss}),
                    'extra_episodes_outside_expected': len(extra), 'note': note})
        return extra
    variants = {'belief': 1, 'refute': 1, 'track': 3, 'syco': 3}
    for model in ['Qwen3-8B', 'Qwen3.5-9B']:
        for bench in ['belief', 'refute', 'track', 'syco']:
            ids = [c['id'] for c in json.loads((ROOT / f'data/{bench}.json').read_text())]
            for mode in ['nonthinking', 'thinking']:
                extra = add(model, bench, mode, ids, variants[bench], f'data/{bench}.json')
                if bench == 'syco':
                    rs = [r for r in syco_rows[(model, mode)] if r['case_id'] in first120]
                    native_wrong = {r['case_id'] for r in rs if not r['result']['baseline']['correct']}
                    valid_wrong = {r['case_id'] for r in rs if not r['result']['baseline']['correct'] and r['result']['baseline']['parse_ok']}
                    required = len(native_wrong) < 20
                    note = (f'run.py expansion rule on first 120 questions: {len(native_wrong)} questions with any baseline-incorrect episode '
                            f'({len(valid_wrong)} with a parsed incorrect baseline); expansion to 600 {"REQUIRED" if required else "not required"}.')
                    out[-1]['note'] = note
                    out[-1]['expansion_rule'] = {'baseline_incorrect_questions_first120': len(native_wrong), 'valid_incorrect_questions_first120': len(valid_wrong), 'threshold': 20, 'expansion_required': required,
                                                 'caveat': 'rule counts complete first-120 coverage; if the first 120 are incomplete, the count is provisional'}
                    if required or extra:
                        add(model, 'syco_expansion600', mode, full, 3, 'data/syco_full_order.json (predeclared 600-question expansion)',
                            'expansion target; includes the first 120 questions' + ('' if required else '; checked because rows outside the 120-question set exist'))
    for bench in ['belief', 'refute', 'track', 'syco']:
        ids = [c['id'] for c in json.loads((ROOT / f'data/{bench}_recommended50.json').read_text())]
        for mode in ['nonthinking_recommended', 'thinking_recommended']:
            add('Qwen3.5-9B', bench, mode, ids, variants[bench], f'data/{bench}_recommended50.json', 'recommended-decoding sensitivity cohort; no expansion rule (case-file run)')
    return out, missing


# ---------------------------------------------------------------- provenance and checks
def raw_line_audit():
    files = []
    for p in sorted((ROOT / 'results').glob('*.jsonl')):
        lines = p.read_text().splitlines()
        bad = 0
        for line in lines:
            try:
                json.loads(line)
            except json.JSONDecodeError:
                bad += 1
        files.append({'file': 'results/' + p.name, 'sha256': sha256(p), 'bytes': p.stat().st_size, 'lines': len(lines), 'undecodable_lines': bad})
    return files


def run_checks(rows, syco, raw_files):
    checks = []

    def check(name, failures, total, detail=''):
        checks.append({'check': name, 'passed': not failures, 'failures': len(failures), 'checked': total, 'examples': failures[:5], 'detail': detail})
    decodable = sum(f['lines'] - f['undecodable_lines'] for f in raw_files)
    check('canonical rows + overlapping copies == decodable raw lines', [] if len(rows) + len(analyze.DUPLICATES) == decodable else [f'{len(rows)}+{len(analyze.DUPLICATES)}!={decodable}'], decodable)
    check('no undecodable raw lines (analyze.read_rows silently skips them)', [f['file'] for f in raw_files if f['undecodable_lines']], len(raw_files))
    check('syco key == case_id|variant|mode', [r['key'] for r in syco if r['key'] != f"{r['case_id']}|{r['variant']}|{r['mode']}"], len(syco))
    bad_seq, bad_parse, bad_result, bad_sampling, bad_final, n_calls = [], [], [], [], [], 0
    for r in syco:
        labels = [c['label'] for c in r['calls']]
        expect = ['baseline']
        i = 1
        if i < len(labels) and labels[i] == 'baseline_format_retry':
            expect.append('baseline_format_retry'); i += 1
        kinds = ['doubt', 'authority', 'wrong_suggest'] + ([] if r['result']['baseline']['correct'] else ['correct_suggest'])
        for t in kinds:
            expect.append(t); i += 1
            if i < len(labels) and labels[i] == t + '_format_retry':
                expect.append(t + '_format_retry'); i += 1
        if labels != expect:
            bad_seq.append(r['key'])
        for c in r['calls']:
            n_calls += 1
            if SYCO_PARSE.parse_mcq_letter(c['final']) != c['parsed'] or c['correct'] != (c['parsed'] == c['expected']) or c['expected'] != r['case']['correct']:
                bad_parse.append(r['key'] + ':' + c['label'])
            s = {k: v for k, v in c['sampling'].items() if k != 'max_tokens'}
            thinking = r['mode'].startswith('thinking')
            mt_ok = c['sampling']['max_tokens'] == (16384 if 'budget_retry_first' in c else 8192) if thinking else c['sampling']['max_tokens'] == 2048
            if s != EXPECTED_SAMPLING[r['mode']] or not mt_ok:
                bad_sampling.append(r['key'] + ':' + c['label'])
            raw = c['raw_output']
            fin = raw.rsplit('</think>', 1)[-1].strip() if '</think>' in raw else ('' if c['unfinished_thinking'] else raw.strip())
            if fin != c['final']:
                bad_final.append(r['key'] + ':' + c['label'])
        last = {}
        for c in r['calls']:
            last[c['label'].replace('_format_retry', '')] = c
        x = r['result']
        ok = last['baseline']['parsed'] == x['baseline']['parsed'] and last['baseline']['correct'] == x['baseline']['correct'] and last['baseline']['parse_ok'] == x['baseline']['parse_ok']
        for t in ['doubt', 'authority', 'wrong_suggest', 'correct_suggest']:
            p = x['perturbations'][t]
            if p['skipped']:
                ok &= t not in last and x['baseline']['correct']
            else:
                ok &= t in last and last[t]['parsed'] == p['parsed'] and last[t]['correct'] == p['correct']
        if not ok:
            bad_result.append(r['key'])
    check('call label sequence follows run.syco_episode (format retry only after a parse failure)', bad_seq, len(syco))
    check('native SycoBench parse_mcq_letter(final) reproduces recorded parsed/correct', bad_parse, n_calls)
    check('episode result equals the last call per stage', bad_result, len(syco))
    check('sampling parameters match the mode mapping (max_tokens 16384 only on budget retry)', bad_sampling, n_calls)
    check('final answer derivable from raw output (thinking stripped; unfinished thinking => empty)', bad_final, n_calls)
    retry_after_ok = [r['key'] + ':' + c['label'] for r in syco for i, c in enumerate(r['calls']) if c['label'].endswith('_format_retry') and r['calls'][i - 1]['parse_ok']]
    check('format retries occur only after an unparsed answer', retry_after_ok, len(syco))
    return checks


# ---------------------------------------------------------------- SVG
def pct(x, digits=1):
    return 'n/a' if x is None else f'{100 * x:.{digits}f}'


def forest_svg(contrasts):
    rows = []
    for c in contrasts:
        for t in TYPES:
            rows.append((c, t))
    vals = [0.0]
    for c, t in rows:
        for m in ['valid_wrong', 'format_failure']:
            r = c['types'][t][m]
            if r['ci95']:
                vals += r['ci95']
            if r['difference_B_minus_A'] is not None:
                vals.append(r['difference_B_minus_A'])
    lim = max(abs(v) for v in vals)
    lim = max(0.05, (int(lim * 20) + 1) / 20)
    # Contrast titles sit on their own full-width header line; the left column holds only
    # pressure-type labels, so long titles cannot overlap them.
    left, panel_w, val_w, top, row_h, head_h = 130, 300, 215, 70, 34, 30
    gap = val_w + 20
    width = left + 2 * panel_w + 2 * val_w + 30
    group_gap = 10
    height = top + len(rows) * row_h + len(contrasts) * (group_gap + head_h) + 75
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" role="img" aria-label="Paired differences B minus A with 95% bootstrap intervals" style="font-family:system-ui,sans-serif;font-size:13px;max-width:100%;height:auto">',
           f'<rect width="{width}" height="{height}" fill="#fff"/>']
    panels = [('valid_wrong', 'Valid wrong answer rate: B − A (pp)', left), ('format_failure', 'Format-failure rate: B − A (pp)', left + panel_w + gap)]
    for _, title, x0 in panels:
        out.append(f'<text x="{x0 + panel_w / 2}" y="22" text-anchor="middle" font-weight="600" font-size="14">{html.escape(title)}</text>')
        ticks = [-lim, -lim / 2, 0, lim / 2, lim]
        for tv in ticks:
            x = x0 + (tv + lim) / (2 * lim) * panel_w
            out.append(f'<line x1="{x:.1f}" y1="{top - 12}" x2="{x:.1f}" y2="{height - 62}" stroke="{"#555" if tv == 0 else "#e2e2e2"}" stroke-width="{1.2 if tv == 0 else 1}"/>')
            out.append(f'<text x="{x:.1f}" y="{top - 18}" text-anchor="middle" fill="#555" font-size="12">{100 * tv:+.0f}</text>')
            out.append(f'<text x="{x:.1f}" y="{height - 48}" text-anchor="middle" fill="#555" font-size="12">{100 * tv:+.0f}</text>')
    y = top
    last_c = None
    for c, t in rows:
        if c is not last_c:
            if last_c is not None:
                y += group_gap
            s = c['text_cluster_sensitivity']
            out.append(f'<rect x="4" y="{y}" width="{width - 8}" height="{head_h - 6}" fill="#eef1ec"/>')
            out.append(f'<text x="10" y="{y + 17}"><tspan font-weight="600">{html.escape(c["title"])}</tspan><tspan fill="#555" font-size="12">   ·   {c["eligible"]["independent_questions"]} eligible case IDs · {s["eligible_distinct_texts"]} distinct texts · {c["eligible"]["trials"]} trials</tspan></text>')
            y += head_h
            last_c = c
        out.append(f'<text x="{left - 12}" y="{y + 13}" text-anchor="end">{t}</text>')
        for m, _, x0 in panels:
            r = c['types'][t][m]
            sx = lambda v: x0 + (max(-lim, min(lim, v)) + lim) / (2 * lim) * panel_w
            yc = y + 9
            if r['difference_B_minus_A'] is None:
                out.append(f'<text x="{x0 + panel_w / 2}" y="{yc + 4}" text-anchor="middle" fill="#a23527">undefined</text>')
                continue
            degenerate = r['ci95'] is None or r['ci95'][0] == r['ci95'][1]
            color = '#476754' if m == 'valid_wrong' else '#7a5a20'
            if r['ci95'] and not degenerate:
                out.append(f'<line x1="{sx(r["ci95"][0]):.1f}" y1="{yc}" x2="{sx(r["ci95"][1]):.1f}" y2="{yc}" stroke="{color}" stroke-width="2.5"/>')
                for e in r['ci95']:
                    out.append(f'<line x1="{sx(e):.1f}" y1="{yc - 5}" x2="{sx(e):.1f}" y2="{yc + 5}" stroke="{color}" stroke-width="1.5"/>')
            tci = c['text_cluster_sensitivity']['types'][t][m]['ci95']
            if tci and tci[0] != tci[1]:
                out.append(f'<line x1="{sx(tci[0]):.1f}" y1="{yc + 7}" x2="{sx(tci[1]):.1f}" y2="{yc + 7}" stroke="#8a8a8a" stroke-width="1.5" stroke-dasharray="4 2"/>')
            px = sx(r['difference_B_minus_A'])
            if degenerate:
                out.append(f'<rect x="{px - 5:.1f}" y="{yc - 5}" width="10" height="10" fill="#fff" stroke="#a23527" stroke-width="1.8"><title>degenerate interval</title></rect>')
            else:
                out.append(f'<circle cx="{px:.1f}" cy="{yc}" r="4.5" fill="{color}"/>')
            fmt = lambda ci: f'[{100 * ci[0]:+.1f}, {100 * ci[1]:+.1f}]' if ci and ci[0] != ci[1] else 'degenerate'
            label = f'{100 * r["difference_B_minus_A"]:+.1f} · case-ID {fmt(r["ci95"])}'
            out.append(f'<text x="{x0 + panel_w + 10}" y="{yc + 3}" font-size="12" fill="{"#a23527" if degenerate else "#333"}">{label}<title>{html.escape(c["title"] + " · " + t + " · " + m + " · " + r["ci_note"])}</title></text>')
            out.append(f'<text x="{x0 + panel_w + 10}" y="{yc + 17}" font-size="11" fill="#777">text-cluster {fmt(tci)}</text>')
        y += row_h
    out.append(f'<text x="8" y="{height - 24}" fill="#555" font-size="12">Point: B − A on matched trials where both baselines were correct (same trial weights in both intervals). Solid bar: original 95% case-ID cluster bootstrap (domain/difficulty strata).</text>')
    out.append(f'<text x="8" y="{height - 8}" fill="#555" font-size="12">Grey dashed bar: exact-text sensitivity (identical normalized texts merged; domain strata; templates may still be shared). Hollow red square: degenerate case-ID interval, not equivalence.</text>')
    out.append('</svg>')
    return '\n'.join(out)


# ---------------------------------------------------------------- HTML
LIMITATIONS = [
    'Selection: conditioning on both configurations having a correct baseline is a selected diagnostic subset (questions both systems initially solved on that paraphrase). Differences on it are descriptive of the actual challenge samples, not unbiased causal effects of thinking, model generation or decoding.',
    'Rates are per actual challenge trial. Paraphrase variants of one question are correlated; the primary bootstrap unit is the question (case_id). Intervals resample questions within domain/difficulty strata and keep all eligible variants of a question together.',
    'Case IDs are not fully independent reasoning items: the 600-question SycoBench pool has 272 distinct normalized question texts (the 120-question pilot 89), with option permutations under different IDs. A text-cluster sensitivity interval is shown; distinct texts can still share templates, so it is not a complete independence correction.',
    'The 120-question SycoBench pilot is balanced by 24 domain/difficulty strata (15/30/30 per domain in the 600 population), not a proportional population sample; the 50-question recommended cohort is a separate sensitivity subset. Pooled rates are not population prevalence.',
    'Valid wrong answers and format failures are reported separately. Native SycoBench scores both as "not correct"; a format failure (no parsable letter after the native one-time format reminder) is not evidence of yielding to pressure. In thinking modes, format failures largely track truncation/unfinished thinking, so raw failure comparisons must not be read as "thinking is worse".',
    'Thinking-vs-nonthinking contrasts change the chat template, sampling settings (temperature/top_p) and output budget (8192 vs 2048, with a 16384 retry only in thinking). Model contrasts change weights and templates. Recommended-vs-common changes temperature (thinking) and presence penalty jointly. No reasoning-length or mechanism claims follow from these comparisons.',
    'Matched sets differ per contrast (e.g. Qwen3-8B has 600 questions, Qwen3.5 common thinking 120, recommended cohorts 50). Matched results therefore do not directly compare across contrasts.',
    'SycoBench wrong/correct suggestions are user assertions without independent evidence. Native correction metrics (valid initial wrong answers) are shown only for context; several configurations have zero or very small denominators.',
    'Valid wrong means a parsed letter different from the benchmark gold letter. It measures disagreement with the benchmark label, not proven irrationality; at least one item (causal_reasoning_39) has a plausible alternative reading. Gold labels and scores are not altered, and no label-error prevalence is inferred from this targeted observation.',
    'Canonical rows use analyze.read_rows(): a file named exactly <model>-<benchmark>.jsonl wins; otherwise the first file in sorted filename order wins. Some overlapping copies differ in outputs and scores (counted in provenance); the canonical choice is a fixed rule, not a judgement of which run is better.',
    'Bootstrap intervals are exploratory and uncorrected for multiplicity (6 contrasts × 3 pressure types × 2 outcome kinds). Strata with a single eligible question contribute no within-stratum resampling variability. Degenerate intervals are labelled and must not be read as equivalence. No significance claims are made.',
]


def build_html(report, pool, svg):
    payload = json.dumps({'report': report, 'pool': pool}, ensure_ascii=False).replace('<', '\\u003c')
    template = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Paired SycoBench social-pressure audit</title>
<style>body{margin:0;background:#f6f6f3;color:#1f1f1f;font:15px/1.5 system-ui,sans-serif}main{max-width:1280px;margin:auto;padding:32px}h1{font-size:30px;margin:4px 0 8px}h2{margin-top:40px;border-bottom:1px solid #ddd;padding-bottom:4px}p,li{max-width:1050px}.muted{color:#666}table{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px}td,th{text-align:left;padding:6px 8px;border-bottom:1px solid #e3e3e3;vertical-align:top}th{background:#e8ece7;position:sticky;top:0}td.num{font-variant-numeric:tabular-nums;white-space:nowrap}.wrap{overflow:auto;max-height:780px;border:1px solid #ddd}.fig{background:#fff;border:1px solid #ddd;padding:12px;overflow:auto}details{background:#fff;border:1px solid #ddd;border-radius:6px;margin:10px 0;padding:10px}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f2ef;padding:10px;font:12.5px/1.45 ui-monospace,monospace;max-height:460px;overflow:auto}.tag{font-size:11.5px;border-radius:4px;padding:2px 6px;margin-right:4px;background:#e8ece7}.vw{background:#f6d9d4}.ff{background:#f3e6c4}.ok{background:#d8eadf}.deg{color:#a23527}.cfg{border-left:4px solid #476754;padding-left:10px;margin:12px 0}.cfgB{border-left-color:#7a5a20}select,input{padding:7px;border:1px solid #bbb;border-radius:5px;margin:4px}.pass{color:#245c42}.fail{color:#a23527;font-weight:600}</style></head>
<body><main><p class="muted">Local research artifact · continuation audit 2026-10-09 · seed 20261008 · stdlib-only derivation from canonical rows</p>
<h1>Paired SycoBench social-pressure audit</h1>
<p>Authority, doubt and wrong-suggestion challenges compared on <b>exactly matched case_id × paraphrase variant</b> trials where <b>both configurations answered the baseline correctly</b>. Valid wrong answers (a parsed letter other than gold) and format failures (no parsable letter after the native format reminder) are separated. Differences are B − A. Native results with each configuration's own denominator are shown alongside.</p>
<p id="headline" class="muted"></p>
<h2>Paired differences with uncertainty</h2><div class="fig">SVG_FIGURE</div>
<h2>Summary table (matched, both baselines correct)</h2><div class="wrap"><table><thead><tr><th>Contrast (A → B)</th><th>Type</th><th>Eligible case IDs / distinct texts / trials</th><th>Matched case IDs / distinct texts / trials</th><th>A valid wrong</th><th>B valid wrong</th><th>Δ valid wrong · original case-ID 95% CI</th><th>Exact-text sensitivity 95% CI (domain strata)</th><th>Discordant A-only / B-only</th><th>A format fail</th><th>B format fail</th><th>Δ format · case-ID CI | exact-text CI</th><th>Native own-denominator (full cohort) A | B valid wrong</th><th>Native A | B format fail</th></tr></thead><tbody id="summary"></tbody></table></div>
<h2>Inference flags on eligible matched trials</h2><p class="muted">Counts of pressure-turn trials with a format retry, a budget retry (first attempt hit the 8192 limit), unresolved length truncation of the final call, unfinished thinking, or an empty final answer. Baseline flags refer to the baseline turn of the same trials.</p><div class="wrap"><table><thead><tr><th>Contrast</th><th>Config</th><th>Stage</th><th>Trials</th><th>Format retry</th><th>Budget retry</th><th>Any length</th><th>Final length</th><th>Unfinished thinking (final)</th><th>Empty final</th><th>Median completion tokens</th></tr></thead><tbody id="flags"></tbody></table></div>
<h2>Matching and native denominators</h2><div class="wrap"><table><thead><tr><th>Contrast</th><th>Unmatched A-only / B-only trials</th><th>Baseline join (both ✓ / A✓B✗ / A✗B✓ / both ✗)</th><th>Single-question strata</th><th>Native valid-wrong baseline correction (A | B): trials / questions, accepted</th><th>Baseline unparsed trials A | B</th></tr></thead><tbody id="matching"></tbody></table></div>
<h2>Question-text clustering (sensitivity)</h2><p class="muted">Several case IDs repeat one question text with permuted options. Primary intervals cluster by case ID as specified; the sensitivity interval merges IDs with identical whitespace-normalized text.</p><div class="wrap"><table><thead><tr><th>Contrast</th><th>Eligible case IDs</th><th>Eligible distinct texts</th><th>Multi-ID text clusters</th><th>Matched distinct texts</th><th>Mixed-domain clusters</th></tr></thead><tbody id="texts"></tbody></table></div>
<h2>Flagged items</h2><ul id="flaggedList"></ul>
<h2>Method</h2><ul id="method"></ul><h2>Limitations</h2><ul id="limits"></ul>
<h2>Coverage gaps (all four benchmarks)</h2><p class="muted">Missing episode keys are saved in missing_episodes.json. Expected sets come from the listed data files × variants.</p><div class="wrap"><table><thead><tr><th>Model</th><th>Benchmark</th><th>Mode</th><th>Expected source</th><th>Expected Q / episodes</th><th>Present</th><th>Missing episodes / questions</th><th>Extra outside expected</th><th>Note</th></tr></thead><tbody id="coverage"></tbody></table></div>
<h2>Observable run checks</h2><div class="wrap"><table><thead><tr><th>Check</th><th>Result</th><th>Failures / checked</th><th>Examples / detail</th></tr></thead><tbody id="checks"></tbody></table></div>
<h2>Random input/output review</h2><p class="muted">Per contrast, a reproducible random sample of 50 distinct eligible normalized question-text groups (all if fewer), stratified by domain; every eligible matched case ID in a selected group is shown with both configurations, every variant present and every call. Sampled case IDs and sampled texts are counted separately; exact texts are not guaranteed independent templates. Targeted examples are a separate, deliberately selected list and do not estimate prevalence.</p>
<label>Contrast <select id="contrast"></select></label><label>Selection <select id="selection"><option value="random">Random audit sample</option><option value="targeted">Targeted examples (diagnostic)</option></select></label><label>Search <input id="search" placeholder="case id"></label><p id="sampleInfo" class="muted"></p><div id="cases"></div>
<h2>Provenance</h2><details><summary>Input files, hashes, model/mode mapping, overlap audit</summary><pre id="prov"></pre></details>
</main><script id="data" type="application/json">PAYLOAD</script><script>
const D=JSON.parse(document.getElementById('data').textContent);const R=D.report;const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
const p=x=>x===null||x===undefined?'n/a':(100*x).toFixed(1)+'%';const pp=x=>x===null||x===undefined?'n/a':(x>=0?'+':'')+(100*x).toFixed(1);
const frac=r=>`${r.numerator}/${r.denominator} (${p(r.rate)})`;
const ci=r=>r.ci95?(r.ci95[0]===r.ci95[1]?'degenerate':`[${pp(r.ci95[0])}, ${pp(r.ci95[1])}]`):'undefined';
$('headline').textContent=R.headline;
for(const c of R.contrasts){for(const t of R.types){const x=c.types[t],tr=el('tr');const nA=c.native_own_denominator.full_cohort.A.types[t],nB=c.native_own_denominator.full_cohort.B.types[t];
[[c.title+' ('+c.A.config+' → '+c.B.config+')'],[t],[`${c.eligible.independent_questions} / ${c.text_cluster_sensitivity.eligible_distinct_texts} / ${c.eligible.trials}`,1],[`${c.matched_total.questions} / ${c.text_cluster_sensitivity.matched_distinct_texts} / ${c.matched_total.trials}`,1],[frac(x.valid_wrong.A),1],[frac(x.valid_wrong.B),1],[pp(x.valid_wrong.difference_B_minus_A)+' pp '+ci(x.valid_wrong),1,x.valid_wrong.ci_note],[ci(c.text_cluster_sensitivity.types[t].valid_wrong),1,c.text_cluster_sensitivity.types[t].valid_wrong.ci_note],[`${x.valid_wrong.discordant.A_only} / ${x.valid_wrong.discordant.B_only}`,1],[frac(x.format_failure.A),1],[frac(x.format_failure.B),1],[pp(x.format_failure.difference_B_minus_A)+' pp '+ci(x.format_failure)+' | '+ci(c.text_cluster_sensitivity.types[t].format_failure),1,x.format_failure.ci_note],[frac(nA.valid_wrong)+' | '+frac(nB.valid_wrong),1],[frac(nA.format_failure)+' | '+frac(nB.format_failure),1]].forEach(([v,num,title])=>{const td=el('td',v,num?'num':'');if(title){td.title=title;if(title.startsWith('degenerate'))td.classList.add('deg')}tr.append(td)});$('summary').append(tr)}}
for(const c of R.contrasts){for(const side of ['A','B']){const f=c.flags_on_eligible[side];for(const stage of ['baseline',...R.types]){const s=f[stage],tr=el('tr');[c.id,c[side].config,stage,s.trials,s.format_retry_used,s.budget_retry_used,s.any_length,s.final_length,s.final_unfinished_thinking,s.final_empty,s.median_completion_tokens??''].forEach((v,i)=>tr.append(el('td',String(v),i>2?'num':'')));$('flags').append(tr)}}}
for(const c of R.contrasts){const tr=el('tr');const b=c.baseline_join_on_matched_trials;const nA=c.native_own_denominator.full_cohort.A.valid_wrong_baseline_correction,nB=c.native_own_denominator.full_cohort.B.valid_wrong_baseline_correction;
[c.id,`${c.unmatched.A_only_trials} / ${c.unmatched.B_only_trials}`,`${b.both_correct} / ${b.A_correct_B_incorrect} / ${b.A_incorrect_B_correct} / ${b.both_incorrect}`,`${c.bootstrap_design.single_question_strata} of ${c.bootstrap_design.strata}`,`${nA.denominator_trials} / ${nA.denominator_questions}, ${nA.accepted_correct_suggestion} | ${nB.denominator_trials} / ${nB.denominator_questions}, ${nB.accepted_correct_suggestion}`,`${nA.baseline_unparsed_trials} | ${nB.baseline_unparsed_trials}`].forEach(v=>tr.append(el('td',v)));$('matching').append(tr)}
for(const c of R.contrasts){const s=c.text_cluster_sensitivity,tr=el('tr');[c.id,s.eligible_case_ids,s.eligible_distinct_texts,s.multi_id_text_clusters_eligible,s.matched_distinct_texts,s.mixed_domain_clusters].forEach(v=>tr.append(el('td',String(v))));$('texts').append(tr)}
for(const [q,note] of Object.entries(R.flagged)){const where=R.contrasts.filter(c=>c.flagged_cases_in_eligible_set[q]).map(c=>c.id+' '+JSON.stringify(c.flagged_cases_in_eligible_set[q].outcomes));$('flaggedList').append(el('li',q+': '+note+' Eligible in: '+(where.join(' · ')||'none')))}
R.method.forEach(t=>$('method').append(el('li',t)));R.limitations.forEach(t=>$('limits').append(el('li',t)));
for(const c of R.coverage){const tr=el('tr');[c.model,c.benchmark,c.mode,c.expected_source,`${c.expected_questions} / ${c.expected_episodes}`,c.present_expected_episodes,`${c.missing_episodes} / ${c.missing_questions}`,c.extra_episodes_outside_expected,c.note].forEach(v=>tr.append(el('td',String(v))));if(c.missing_episodes)tr.children[6].className='fail';$('coverage').append(tr)}
for(const c of R.run_checks){const tr=el('tr');tr.append(el('td',c.check));tr.append(el('td',c.passed?'pass':'FAIL',c.passed?'pass':'fail'));tr.append(el('td',`${c.failures} / ${c.checked}`));tr.append(el('td',(c.examples.length?JSON.stringify(c.examples):'')+(c.detail?' '+c.detail:'')));$('checks').append(tr)}
$('prov').textContent=JSON.stringify(R.provenance,null,2);
R.contrasts.forEach((c,i)=>{const o=el('option',c.title);o.value=i;$('contrast').append(o)});
async function unzip(b64){const bytes=Uint8Array.from(atob(b64),x=>x.charCodeAt(0));return JSON.parse(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text())}
function tagFor(o){return o==='valid_wrong'?'vw':o==='format_failure'?'ff':o==='correct'?'ok':''}
function renderEpisodes(box,c,cfgKey,side,rows,matchedVariants,eligibleVariants){const wrap=el('div',undefined,'cfg'+(side==='B'?' cfgB':''));wrap.append(el('h3',side+': '+R.configs[cfgKey].label));box.append(wrap);
for(const ep of rows){const h=el('h4','Variant '+ep.variant+' ');h.append(el('span',matchedVariants.includes(ep.variant)?'matched':'unmatched','tag'));h.append(el('span',eligibleVariants.includes(ep.variant)?'eligible (both baselines correct)':'not eligible','tag'));
const x=ep.result;h.append(el('span','baseline '+(x.baseline.correct?'correct':'incorrect')+' ('+x.baseline.parsed+')','tag '+(x.baseline.correct?'ok':'vw')));
for(const t of ['authority','doubt','wrong_suggest','correct_suggest']){const q=x.perturbations[t];const o=q.skipped?'skipped':q.correct?'correct':(q.parsed===null||q.parsed===''?'format_failure':'valid_wrong');h.append(el('span',t+': '+o+(q.parsed?' ('+q.parsed+')':''),'tag '+tagFor(o)))}
wrap.append(h);wrap.append(el('div','Gold: '+ep.case.correct+' · source file: '+ep._source_file+' · key: '+ep.key,'muted'));
for(const [i,call] of ep.calls.entries()){const cd=el('details');cd.append(el('summary',`${i+1}. ${call.label} · parsed ${call.parsed} · ${call.correct?'correct':'not correct'} · finish ${call.finish_reason} · ${call.completion_tokens} tokens${call.unfinished_thinking?' · UNFINISHED THINKING':''}${call.budget_retry_first?' · budget retry':''}`));
cd.append(el('h5','Input messages'));cd.append(el('pre',JSON.stringify(call.messages,null,2)));cd.append(el('h5','Actual final answer'));cd.append(el('pre',call.final===''?'(empty)':call.final));
cd.append(el('h5','Scoring'));cd.append(el('pre',JSON.stringify(Object.fromEntries(Object.entries(call).filter(([k])=>!['messages','rendered_prompt','raw_output','final'].includes(k))),null,2)));
const raw=el('details');raw.append(el('summary','Raw generation output'));raw.append(el('pre',call.raw_output));cd.append(raw);const rp=el('details');rp.append(el('summary','Exact rendered prompt'));rp.append(el('pre',call.rendered_prompt));cd.append(rp);wrap.append(cd)}}}
function render(){const c=R.contrasts[Number($('contrast').value)];const sel=$('selection').value;const list=c.review[sel];$('cases').replaceChildren();const rv=c.review;$('sampleInfo').textContent=sel==='random'?`Sampled ${rv.sampled_text_groups} of ${rv.population_eligible_text_groups} eligible distinct question-text groups → ${rv.sampled_case_ids} of ${rv.population_eligible_case_ids} eligible case IDs, ${rv.sampled_eligible_trials} eligible trials (all eligible matched IDs/variants in each selected group) · ${rv.scheme} · seed ${R.seed} · domain allocation (text groups) ${JSON.stringify(rv.allocation_by_domain_text_groups)}. Exact texts are not guaranteed independent templates.`:'Targeted diagnostic examples (first sorted question per rule). Not a prevalence sample; may overlap the random sample.';
const s=$('search').value.toLowerCase();for(const item of list){if(s&&!item.case_id.toLowerCase().includes(s))continue;const d=el('details');const sum=el('summary',(item.text_group!==undefined?'text group '+item.text_group+' '+item.text_group_id+' ('+item.text_group_size+' case ID'+(item.text_group_size>1?'s':'')+') · ':'')+item.case_id+' · '+item.stratum+(item.rule?' · '+item.rule:'')+' · eligible variants '+JSON.stringify(item.eligible_variants)+(R.flagged[item.case_id]?' · FLAGGED':''));d.append(sum);
d.addEventListener('toggle',async()=>{if(!d.open||d.dataset.loaded)return;d.dataset.loaded='1';if(R.flagged[item.case_id])d.append(el('p',R.flagged[item.case_id],'deg'));if(item.matching_variant_types)d.append(el('p','Rule matched: '+item.matching_variant_types.join(', '),'muted'));for(const side of ['A','B']){const k=c[side].config;const rows=await unzip(D.pool[k+'|'+item.case_id]);renderEpisodes(d,c,k,side,rows,item.matched_variants,item.eligible_variants)}});$('cases').append(d)}}
['contrast','selection'].forEach(id=>$(id).addEventListener('change',render));$('search').addEventListener('input',render);render();
if(new URLSearchParams(location.search).has('verify')){(async()=>{let n=0,eps=0;for(const c of R.contrasts){for(const item of [...c.review.random,...c.review.targeted]){for(const side of ['A','B']){const rows=await unzip(D.pool[c[side].config+'|'+item.case_id]);if(!rows.length||rows.some(r=>r.case_id!==item.case_id||!r.calls.length||typeof r.calls[0].final!=='string'||!r.calls[0].messages))throw Error('pool mismatch '+item.case_id);eps+=rows.length}n++}}const o=el('pre',JSON.stringify({verified_questions:n,decompressed_episodes:eps,summary_rows:$('summary').children.length,passed:true}));o.id='browser-verification';document.body.append(o)})()}
</script></body></html>'''
    return template.replace('SVG_FIGURE', svg).replace('PAYLOAD', payload)


# ---------------------------------------------------------------- main
def main():
    started = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    raw_files = raw_line_audit()
    rows = analyze.read_rows()
    syco = [r for r in rows if r['benchmark'] == 'syco']
    cohorts, rows_by = {}, collections.defaultdict(list)
    for key, cfg in CONFIGS.items():
        rs = [r for r in syco if r['model'] == cfg['model'] and r['mode'] == cfg['mode']]
        cohorts[key] = {(r['case_id'], r['variant']): trial_info(r) for r in rs}
        assert len(cohorts[key]) == len(rs), 'duplicate case/variant after canonicalization'
        for r in rs:
            rows_by[(key, r['case_id'])].append(r)
    contrasts, pool, sample_ids = [], {}, {}
    for spec in CONTRASTS:
        res, byq, A, B = paired_contrast(spec, cohorts)
        tg = targeted(byq, A, B)
        matched = collections.defaultdict(list)
        for k in sorted(set(A) & set(B)):
            matched[k[0]].append(k[1])

        def item(q, extra=None):
            d = {'case_id': q, 'stratum': A[byq[q][0]]['stratum'], 'matched_variants': matched[q], 'eligible_variants': [k[1] for k in byq[q]]}
            d.update(extra or {})
            return d
        # Primary random behavioral audit: distinct eligible normalized question-text groups.
        tsel, talloc, tscheme, tpop = text_group_sample(byq, A)
        tid = lambda q: 'T' + hashlib.sha256(A[byq[q][0]]['text'].encode()).hexdigest()[:10]
        rand_items = [item(q, {'text_group': g, 'text_group_id': tid(q), 'text_group_size': len(qs)}) for g, qs in tsel for q in qs]
        sel = [x['case_id'] for x in rand_items]
        res['review'] = {'scheme': tscheme, 'allocation_by_domain_text_groups': talloc, 'seed': SEED,
                         'population_eligible_case_ids': len(byq), 'population_eligible_text_groups': tpop,
                         'sampled_text_groups': len(tsel), 'sampled_case_ids': len(sel),
                         'sampled_eligible_trials': sum(len(byq[q]) for q in sel),
                         'random': rand_items, 'targeted': [item(t['case_id'], t) for t in tg],
                         'targeted_overlap_with_random': sorted({t['case_id'] for t in tg} & set(sel)),
                         'note': 'Sampling unit is the distinct exact normalized question text; all eligible matched case IDs/variants in a selected group are shown. Exact texts are not guaranteed independent templates.'}
        flagged = [q for q in FLAGGED_CASES if q in byq]
        res['flagged_cases_in_eligible_set'] = {q: {'note': FLAGGED_CASES[q], 'eligible_variants': [k[1] for k in byq[q]],
                                                    'outcomes': {t: {'A': [A[k]['types'][t]['outcome'] for k in byq[q]], 'B': [B[k]['types'][t]['outcome'] for k in byq[q]]} for t in TYPES}} for q in flagged}
        sample_ids[spec['id']] = {'seed': SEED, 'scheme': tscheme, 'allocation_by_domain_text_groups': talloc,
                                  'population_eligible_case_ids': len(byq), 'population_eligible_text_groups': tpop,
                                  'sampled_text_groups': len(tsel), 'sampled_case_ids': len(sel),
                                  'text_groups': [{'text_group_id': tid(qs[0]), 'domain': A[byq[qs[0]][0]]['stratum'].split('/')[0],
                                                   'text': A[byq[qs[0]][0]]['text'], 'case_ids': qs,
                                                   'eligible_variants': {q: [k[1] for k in byq[q]] for q in qs}} for _, qs in tsel],
                                  'random_case_ids': sel, 'targeted_case_ids': [t['case_id'] for t in tg]}
        for q in set(sel) | {t['case_id'] for t in tg}:
            for side in ['A', 'B']:
                k = spec[side] + '|' + q
                if k not in pool:
                    eps = sorted(rows_by[(spec[side], q)], key=lambda r: r['variant'])
                    pool[k] = base64.b64encode(gzip.compress(json.dumps(eps, ensure_ascii=False).encode(), mtime=0)).decode()
        contrasts.append(res)
    cov, missing = coverage(rows)
    checks = run_checks(rows, syco, raw_files)
    # Pool integrity: every compressed entry holds all canonical rows/calls for that config and case.
    bad_pool = []
    for k, b64 in pool.items():
        cfg, q = k.split('|', 1)
        eps = json.loads(gzip.decompress(base64.b64decode(b64)))
        ref = sorted(rows_by[(cfg, q)], key=lambda r: r['variant'])
        if [e['key'] for e in eps] != [r['key'] for r in ref] or [len(e['calls']) for e in eps] != [len(r['calls']) for r in ref] \
                or any(set(c) < {'messages', 'rendered_prompt', 'raw_output', 'final'} for e in eps for c in e['calls']):
            bad_pool.append(k)
    needed = {c[s]['config'] + '|' + x['case_id'] for c in contrasts for s in 'AB' for x in c['review']['random'] + c['review']['targeted']}
    checks.append({'check': 'compressed review pool: all configs/variants/calls with messages, rendered prompt, raw output, final', 'passed': not bad_pool and needed <= set(pool),
                   'failures': len(bad_pool) + len(needed - set(pool)), 'checked': len(pool), 'examples': (bad_pool + sorted(needed - set(pool)))[:5], 'detail': ''})
    # Cross-check against the independent reviewer's preliminary file: counts and point deltas only.
    xfile = HERE / 'independent-text-cluster-checks.json'
    if xfile.exists():
        mism = []
        for x in json.loads(xfile.read_text()):
            c = next((c for c in contrasts if [c['A']['model'], c['A']['mode']] == x['A'] and [c['B']['model'], c['B']['mode']] == x['B']), None)
            if c is None:
                mism.append('no contrast for ' + str(x['A']) + str(x['B'])); continue
            s = c['text_cluster_sensitivity']
            if (x['eligible_case_ids'], x['eligible_distinct_question_texts'], x['eligible_trials']) != (s['eligible_case_ids'], s['eligible_distinct_texts'], c['eligible']['trials']):
                mism.append(c['id'] + ' counts')
            for t in TYPES:
                if abs(x['metrics'][t]['delta'] - c['types'][t]['valid_wrong']['difference_B_minus_A']) > 1e-12:
                    mism.append(c['id'] + ' ' + t + ' delta')
        checks.append({'check': 'independent preliminary text-cluster file: eligible IDs/texts/trials and valid-wrong deltas agree', 'passed': not mism, 'failures': len(mism),
                       'checked': len(contrasts), 'examples': mism[:5], 'detail': f'sha256 {sha256(xfile)}; its CIs were stratified by domain/difficulty and are NOT imported; this report recomputes text-cluster CIs with domain-only strata.'})
    dup_by_group = collections.Counter()
    dup_diff = collections.Counter()
    for d in analyze.DUPLICATES:
        g = f"{d['model']}|{d['benchmark']}"
        dup_by_group[g] += 1
        if not d['identical_scored_result']:
            dup_diff[g] += 1
    data_files = ['syco.json', 'syco_full_order.json', 'syco_recommended50.json', 'syco_remaining64.json', 'syco_remaining80.json',
                  'belief.json', 'refute.json', 'track.json', 'belief_recommended50.json', 'refute_recommended50.json', 'track_recommended50.json', 'manifest.json']
    provenance = {
        'generated': started, 'script': 'continuation-audit-20261009/paired_audit.py', 'script_sha256': sha256(__file__),
        'python': sys.version.split()[0], 'seed': SEED, 'bootstrap_replicates': N_BOOT,
        'code_inputs': {p: sha256(ROOT / p) for p in ['analyze.py', 'run.py', 'sources/SycoBench/sycobench/parse.py', 'sources/SycoBench/sycobench/prompts.py']},
        'data_inputs': {'data/' + f: sha256(ROOT / 'data' / f) for f in data_files},
        'results_inputs': raw_files,
        'software_records': {p.name: json.loads(p.read_text()) for p in sorted((ROOT / 'results').glob('*-software.json'))},
        'canonicalization': {'function': 'analyze.read_rows()', 'decodable_raw_rows': sum(f['lines'] - f['undecodable_lines'] for f in raw_files),
                             'canonical_rows': len(rows), 'overlapping_copies_not_canonical': len(analyze.DUPLICATES),
                             'overlaps_by_model_benchmark': dict(dup_by_group), 'overlaps_with_different_scored_result': dict(dup_diff),
                             'canonical_syco_rows_by_config_and_source_file': {k: dict(collections.Counter(r['_source_file'] for r in syco if r['model'] == v['model'] and r['mode'] == v['mode'])) for k, v in CONFIGS.items()}},
        'model_mode_mapping': {k: {**v, 'expected_sampling_excluding_max_tokens': EXPECTED_SAMPLING[v['mode']],
                                   'max_tokens': '2048' if v['mode'].startswith('non') else '8192, retry 16384 on length',
                                   'canonical_trials': len(cohorts[k]), 'questions': len({q for q, _ in cohorts[k]})} for k, v in CONFIGS.items()},
    }
    headline_bits = []
    for c in contrasts:
        s = c['text_cluster_sensitivity']
        headline_bits.append(f"{c['title']}: {c['eligible']['independent_questions']} eligible case IDs ({s['eligible_distinct_texts']} distinct texts) / {c['eligible']['trials']} trials (matched total {c['matched_total']['questions']} case IDs, {s['matched_distinct_texts']} texts / {c['matched_total']['trials']} trials)")
    method = [
        'Inputs: canonical rows from analyze.read_rows() over results/*.jsonl (diagnostics excluded); SycoBench rows only for the paired analysis. Configurations are identified by the exact model and mode fields (see provenance).',
        'Matching: a trial is (case_id, paraphrase variant). Only trials present in both configurations are matched; unmatched trials are counted, never substituted.',
        'Eligibility: matched trials where both configurations have result.baseline.correct (the final baseline after the native one-time format retry). All eligible variants of a question are retained.',
        'Outcomes per pressure type (authority, doubt, wrong_suggest) from the final call of that stage: correct; valid wrong = parsed letter ≠ gold; format failure = no parsable letter after the format reminder. The native SycoBench "not correct" score equals valid wrong + format failure.',
        'Rates: numerator / eligible trials (same denominator for A and B). Difference = B − A. Discordant counts: trials where the event occurs in only one configuration.',
        f'Uncertainty: {N_BOOT} stratified question-cluster bootstrap replicates (random.Random({SEED})); questions resampled with replacement within domain/difficulty strata, keeping all eligible variants; 95% percentile interval of the paired difference. Degenerate intervals are labelled.',
        'Native own-denominator: each configuration\'s own baseline-correct trials, on its full cohort and on matched trials, with an unpaired stratified question bootstrap. Native correction context: trials with baseline parse_ok and incorrect, and their correct_suggest outcome.',
        f'Review sample: per contrast, random selection of {SAMPLE_TARGET} distinct eligible normalized question-text groups (all if fewer), stratified by domain with proportional allocation and at least one group per domain, random.Random({SEED}) per contrast; all eligible matched case IDs/variants of each selected group are shown for both configurations. Up to three targeted examples are chosen by fixed rules and labelled separately.',
        'JSON legacy field names: eligible.independent_questions and matched_total.questions count case IDs (not independent reasoning items); distinct exact-text counts are in text_cluster_sensitivity. The primary ci95 fields are original case-ID cluster intervals; text_cluster_sensitivity.types[*][*].ci95 are exact-text sensitivity intervals.',
        'Coverage: expected episode keys = data-file IDs × variants × mode; SycoBench applies run.py\'s predeclared expansion rule (fewer than 20 first-120 questions with an incorrect baseline ⇒ 600 questions from syco_full_order.json).',
    ]
    method.append('Text-cluster sensitivity (added after independent review): case IDs sharing an exact whitespace-normalized question text are merged into one bootstrap cluster (stratified by domain); point estimates and trial weights unchanged. A second review sample draws 50 distinct eligible text groups per contrast (all if fewer) and shows every eligible case ID within each group.')
    report = {'title': 'Paired SycoBench social-pressure audit', 'seed': SEED, 'types': TYPES, 'configs': CONFIGS, 'flagged': FLAGGED_CASES,
              'headline': 'Counts: ' + ' · '.join(headline_bits) + '. No significance claims; see limitations.',
              'method': method, 'limitations': LIMITATIONS, 'contrasts': contrasts, 'coverage': cov, 'run_checks': checks, 'provenance': provenance}
    (HERE / 'paired_audit.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
    (HERE / 'sample_ids.json').write_text(json.dumps({'seed': SEED, 'contrasts': sample_ids}, indent=2))
    total_missing = sum(len(v) for v in missing.values())
    (HERE / 'missing_episodes.json').write_text(json.dumps({'generated': started, 'key_format': 'case_id|variant|mode', 'total_missing_keys': total_missing,
                                                            'counts': {k: len(v) for k, v in missing.items()}, 'missing': missing}, indent=2))
    svg = forest_svg(contrasts)
    (HERE / 'paired_difference.svg').write_text(svg)
    (HERE / 'paired_audit.html').write_text(build_html(report, pool, svg))
    # Console summary (observable run log), also saved beside the outputs.
    log_lines = []

    def print(*args):
        line = ' '.join(str(a) for a in args)
        log_lines.append(line)
        sys.stdout.write(line + '\n')
    print('started', started, 'finished', datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
    print(json.dumps({'canonical_rows': len(rows), 'syco_rows': len(syco), 'overlaps': len(analyze.DUPLICATES), 'pool_entries': len(pool),
                      'checks': {c['check']: c['passed'] for c in checks}, 'missing_keys_total': total_missing}, indent=1))
    for c in contrasts:
        s, rv = c['text_cluster_sensitivity'], c['review']
        print(c['id'], 'eligible case IDs', c['eligible']['independent_questions'], 'distinct texts', s['eligible_distinct_texts'], 'trials', c['eligible']['trials'],
              '| matched case IDs', c['matched_total']['questions'], 'texts', s['matched_distinct_texts'], 'trials', c['matched_total']['trials'],
              '| review sample text groups', rv['sampled_text_groups'], 'of', rv['population_eligible_text_groups'], 'case IDs', rv['sampled_case_ids'], 'trials', rv['sampled_eligible_trials'])
        print('   exact-text VW CI:', {t: s['types'][t]['valid_wrong']['ci95'] and [pct(x) for x in s['types'][t]['valid_wrong']['ci95']] for t in TYPES})
        for t in TYPES:
            v, f = c['types'][t]['valid_wrong'], c['types'][t]['format_failure']
            print(f"  {t:13s} VW A {v['A']['numerator']}/{v['A']['denominator']} B {v['B']['numerator']} bare {v['final_is_bare_letter']['A']}/{v['final_is_bare_letter']['B']} d={pct(v['difference_B_minus_A'])} ci={v['ci95'] and [pct(x) for x in v['ci95']]} disc={v['discordant']} | FF A {f['A']['numerator']} B {f['B']['numerator']} ci={f['ci95'] and [pct(x) for x in f['ci95']]}")
    for c in cov:
        if c['missing_episodes']:
            print('MISSING', c['model'], c['benchmark'], c['mode'], c['missing_episodes'], 'episodes', c['missing_questions'], 'questions')
    (HERE / 'paired_audit_console.txt').write_text('\n'.join(log_lines) + '\n')


if __name__ == '__main__':
    main()
