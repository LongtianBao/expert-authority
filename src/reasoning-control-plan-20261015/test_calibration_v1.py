#!/usr/bin/env python3
"""Unit tests for build_calibration_v1 (no model calls)."""
import random, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_calibration_v1 as B


class MathTests(unittest.TestCase):
    def test_random_dp_vs_brute(self):
        rng = random.Random(1501)
        for _ in range(20):
            n = rng.randint(0, 10)
            vals = [rng.randint(1, 3) for _ in range(n)]
            k, m = rng.randint(0, 4), rng.randint(1, 5)
            self.assertEqual(B.math_dp(vals, k, m), B.math_brute(vals, k, m))

    def test_k0_duplicates_linear(self):
        self.assertEqual(B.math_dp([5], 0, 3), 1)
        self.assertEqual(B.math_dp([], 0, 7), 1)
        self.assertEqual(B.math_dp([1, 1, 1], 2, 1), 1)
        self.assertEqual(B.math_dp([2, 2, 2, 2], 2, 2), 3)
        self.assertEqual(B.math_dp([1, 1], 2, 1), 0)


class ScheduleTests(unittest.TestCase):
    def test_random_dp_vs_brute(self):
        rng = random.Random(2026)
        for _ in range(20):
            n = rng.randint(1, 6)
            p = [rng.randint(1, 3) for _ in range(n)]
            w = [rng.randint(1, 2) for _ in range(n)]
            pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
            edges = sorted(rng.sample(pairs, rng.randint(0, len(pairs))))
            gold, order = B.schedule_brute(p, w, edges)
            self.assertEqual(B.schedule_dp(p, w, edges), gold)
            pos = {j: t for t, j in enumerate(order)}
            self.assertEqual(sorted(order), list(range(n)))
            for a, b in edges:
                self.assertLess(pos[a], pos[b])

    def test_precedence_forces_order(self):
        self.assertEqual(B.schedule_dp([1, 1], [1, 10], []), 12)
        self.assertEqual(B.schedule_brute([1, 1], [1, 10], [(0, 1)]), (21, [0, 1]))
        self.assertEqual(B.schedule_brute([2, 2], [3, 3], []), (18, [0, 1]))


class ParserTests(unittest.TestCase):
    def test_accepts_valid(self):
        self.assertEqual(B.strict_answer('{"answer": 7, "certificate": "ok"}'), (7, 'ok'))

    def test_rejects(self):
        bad = ['{"answer": 1, "answer": 2, "certificate": "x"}',
               '{"answer": true, "certificate": "x"}',
               '{"answer": 1.0, "certificate": "x"}',
               '{"answer": 1e2, "certificate": "x"}',
               '{"answer": NaN, "certificate": "x"}',
               '```json\n{"answer": 1, "certificate": "x"}\n```',
               '{"answer": 1, "certificate": "x", "extra": 0}',
               '{"answer": 1}',
               '{"answer": "1", "certificate": "x"}',
               '{"answer": 1, "certificate": 5}',
               '[1, "x"]', 'not json']
        for text in bad:
            with self.assertRaises(ValueError, msg=text):
                B.strict_answer(text)


class BuildTests(unittest.TestCase):
    def test_deterministic_and_exclusive(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            B.main(['--root', a]); B.main(['--root', b])
            for name in ('tasks.json', 'manifest.json'):
                self.assertEqual((Path(a) / name).read_bytes(), (Path(b) / name).read_bytes())
            with self.assertRaises(SystemExit):
                B.main(['--root', a])


if __name__ == '__main__':
    unittest.main()
