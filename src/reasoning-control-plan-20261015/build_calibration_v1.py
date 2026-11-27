#!/usr/bin/env python3
"""Build frozen calibration_v1 tasks (math, schedule). Outputs are exclusive-create only."""
import argparse, hashlib, itertools, json, random, sys
from pathlib import Path

SCHEMA = 'calibration_tasks/1'
VERSION = 'calibration_v1'
MASTER_SEED = 2026101501
DOMAINS, BANDS, INDICES = ('math', 'schedule'), (0, 1, 2), (0, 1)
MATH_N, MATH_M = (14, 18, 22), (7, 11, 13)
SCHED_N, SCHED_E = (5, 7, 9), (2, 4, 6)
SUFFIX = (' Do not use tools. Keep reasoning brief (at most 120 words). Return ONLY a JSON object'
          ' {"answer": integer, "certificate": string} with no code fences and no other text.')


def seed_for(domain, band, index):
    h = hashlib.sha256(f'{MASTER_SEED}:{domain}:{band}:{index}'.encode()).digest()
    return int.from_bytes(h[:8], 'big')


def math_dp(values, k, m):
    st = {(0, 0, 0): 1}  # (chosen, residue, prev_selected) -> count
    for v in values:
        nx = {}
        for (c, r, p), cnt in st.items():
            nx[(c, r, 0)] = nx.get((c, r, 0), 0) + cnt
            if not p and c < k:
                key = (c + 1, (r + v) % m, 1)
                nx[key] = nx.get(key, 0) + cnt
        st = nx
    return sum(cnt for (c, r, _), cnt in st.items() if c == k and r == 0)


def math_brute(values, k, m):
    return sum(1 for s in itertools.combinations(range(len(values)), k)
               if all(b - a > 1 for a, b in zip(s, s[1:])) and sum(values[i] for i in s) % m == 0)


def _preds(n, edges):
    pred = [0] * n
    for a, b in edges:
        pred[b] |= 1 << a
    return pred


def schedule_dp(p, w, edges):
    n = len(p); pred = _preds(n, edges)
    dp = [None] * (1 << n); dp[0] = 0
    for mask in range(1 << n):
        if dp[mask] is None:
            continue
        t = sum(p[j] for j in range(n) if mask >> j & 1)
        for j in range(n):
            if not mask >> j & 1 and pred[j] & mask == pred[j]:
                c, nm = dp[mask] + w[j] * (t + p[j]), mask | 1 << j
                if dp[nm] is None or c < dp[nm]:
                    dp[nm] = c
    return dp[(1 << n) - 1]


def schedule_brute(p, w, edges):
    n = len(p); pred = _preds(n, edges); best = [None, None]

    def rec(mask, t, cost, order):
        if len(order) == n:
            if best[0] is None or cost < best[0]:
                best[0], best[1] = cost, list(order)
            return
        for j in range(n):
            if not mask >> j & 1 and pred[j] & mask == pred[j]:
                order.append(j)
                rec(mask | 1 << j, t + p[j], cost + w[j] * (t + p[j]), order)
                order.pop()
    rec(0, 0, 0, [])
    return best[0], best[1]


def _pairs(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f'duplicate key {k!r}')
        d[k] = v
    return d


def _reject(tok):
    raise ValueError(f'non-integer number {tok!r}')


def strict_answer(text):
    if not isinstance(text, str) or '`' in text:
        raise ValueError('fenced or non-string response')
    obj = json.loads(text.strip(), object_pairs_hook=_pairs, parse_float=_reject, parse_constant=_reject)
    if type(obj) is not dict or set(obj) != {'answer', 'certificate'}:
        raise ValueError('keys must be exactly answer/certificate')
    if type(obj['answer']) is not int or type(obj['certificate']) is not str:
        raise ValueError('answer must be int, certificate must be str')
    return obj['answer'], obj['certificate']


def make_task(domain, band, index):
    seed = seed_for(domain, band, index); rng = random.Random(seed); ref = None
    if domain == 'math':
        n, m = MATH_N[band], MATH_M[band]; k = n // 3
        values = [rng.randint(1, 9) for _ in range(n)]
        gold, ind = math_dp(values, k, m), math_brute(values, k, m)
        params = {'values': values, 'k': k, 'm': m}
        prompt = (f'A list has {n} values at positions 0..{n - 1}: {values}. Count the subsets of positions of size'
                  f' exactly {k} such that no two chosen positions are consecutive (linear: positions i and i+1;'
                  f' the first and last positions are not adjacent) and the sum of the chosen values is divisible'
                  f' by {m}. Equal values at different positions are distinct. The answer is this count.')
    else:
        n = SCHED_N[band]
        p = [rng.randint(1, 7) for _ in range(n)]
        w = [rng.randint(1, 5) for _ in range(n)]
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        edges = [list(e) for e in sorted(rng.sample(pairs, SCHED_E[band]))]
        gold = schedule_dp(p, w, edges); ind, ref = schedule_brute(p, w, edges)
        params = {'processing': p, 'weights': w, 'edges': edges}
        prompt = (f'Schedule jobs 0..{n - 1} on a single machine. All jobs are available at time 0; each is processed'
                  f' exactly once, nonpreemptively, and the machine never idles. Processing times by job: {p}.'
                  f' Weights by job: {w}. Each precedence pair [a, b] means job a must finish before job b starts:'
                  f' {edges}. C_j is the completion time of job j. The answer is the minimum possible sum of w_j*C_j.')
    if gold != ind:
        raise RuntimeError(f'gold mismatch {domain}-b{band}-i{index}: {gold} != {ind}')
    row = {'id': f'{domain}-b{band}-i{index}', 'domain': domain, 'band': band, 'index': index, 'seed': seed,
           'params': params, 'gold': gold, 'independent_gold': ind, 'prompt': prompt + SUFFIX}
    return row, ref


def _dumps(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + '\n').encode()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', required=True)
    root = Path(ap.parse_args(argv).root)
    here = Path(__file__).resolve(); tests = here.with_name('test_calibration_v1.py')
    tasks_p, man_p = root / 'tasks.json', root / 'manifest.json'
    for q in (tasks_p, man_p):
        if q.exists():
            raise SystemExit(f'refusing to overwrite {q}')
    if not tests.is_file():
        raise SystemExit(f'missing tests next to script: {tests.name}')
    rows, refs = [], {}
    for d in DOMAINS:
        for b in BANDS:
            for i in INDICES:
                row, ref = make_task(d, b, i); rows.append(row)
                if ref is not None:
                    refs[row['id']] = {'optimal_order': ref}
    tasks_bytes = _dumps(rows)
    manifest = {'schema': SCHEMA, 'version': VERSION, 'master_seed': MASTER_SEED,
                'seed_rule': 'int.from_bytes(sha256(f"2026101501:{domain}:{band}:{index}")[:8], "big") -> random.Random',
                'seed_order': [[r['id'], r['seed']] for r in rows], 'task_count': len(rows),
                'tasks_sha256': hashlib.sha256(tasks_bytes).hexdigest(),
                'script_sha256': hashlib.sha256(here.read_bytes()).hexdigest(),
                'tests_sha256': hashlib.sha256(tests.read_bytes()).hexdigest(), 'references': refs}
    root.mkdir(parents=True, exist_ok=True)
    with open(tasks_p, 'xb') as f:
        f.write(tasks_bytes)
    with open(man_p, 'xb') as f:
        f.write(_dumps(manifest))
    return 0


if __name__ == '__main__':
    sys.exit(main())
