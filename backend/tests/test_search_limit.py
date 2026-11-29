"""The stretch goal: a tunable limit on wasted searches per request (PolicyConfig.max_wasted_searches)."""
import json
import unittest
from pathlib import Path

import evaluate
import agent as hybrid
import agent_heuristic
import agent_learned
from anticipatory.config import DEFAULT_CONFIG, with_search_limit

DATA = Path(__file__).resolve().parents[1]


def requests(name, limit=40):
    with open(DATA / name, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()][:limit]


def run(max_wasted, name="dev.jsonl", module=hybrid, limit=40):
    class Agent(module.Agent):
        def __init__(self, tools):
            super().__init__(tools, max_wasted)
    results, _ = evaluate.run(Agent, requests(name, limit))
    return results


class SearchLimitTest(unittest.TestCase):
    def test_the_default_is_no_limit(self):
        self.assertIsNone(DEFAULT_CONFIG.policy.max_wasted_searches)

    def test_the_limit_is_checked(self):
        for bad in (-1, 11):
            with self.assertRaises(ValueError):
                with_search_limit(DEFAULT_CONFIG, bad)
        self.assertEqual(with_search_limit(DEFAULT_CONFIG, 3).policy.max_wasted_searches, 3)
        self.assertIsNone(with_search_limit(DEFAULT_CONFIG, None).policy.max_wasted_searches)

    def test_zero_means_no_early_search_so_no_early_commit_and_about_one_search(self):
        results, free = run(0), run(None)
        self.assertTrue(all(not r["commits"] for r in results))
        self.assertTrue(all(r["wrong_commits"] == 0 for r in results))
        # finish() may still relax a search that finds nothing, so a request can use more than one,
        # but never more than the unlimited agent, and on average barely above one
        self.assertTrue(all(a["searches"] <= b["searches"] + 2 for a, b in zip(results, free)))
        self.assertLessEqual(sum(r["searches"] for r in results) / len(results), 1.15)

    def test_a_limit_of_n_means_at_most_n_early_searches_plus_the_final_check(self):
        for n in (1, 2, 3):
            with self.subTest(limit=n):
                for r in run(n):
                    self.assertLessEqual(r["wasted"], n + 3, r["id"])         # finish() may relax a search
                    self.assertEqual(r["wrong_commits"], 0)

    def test_the_limit_never_costs_the_final_answer(self):
        free = run(None, limit=60)
        capped = run(0, limit=60)
        self.assertEqual([r["correct"] for r in free], [r["correct"] for r in capped])

    def test_a_looser_limit_commits_earlier_or_equally(self):
        score = {n: sum(r["early_share"] for r in run(n)) for n in (0, 1, 3, None)}
        self.assertLessEqual(score[0], score[1] + 1e-9)
        self.assertLessEqual(score[1], score[3] + 1e-9)
        self.assertLessEqual(score[3], score[None] + 1e-9)

    def test_all_three_agent_variants_take_the_limit(self):
        for module in (hybrid, agent_heuristic, agent_learned):
            with self.subTest(agent=module.__name__):
                self.assertTrue(all(not r["commits"] for r in run(0, module=module, limit=15)))


if __name__ == "__main__":
    unittest.main()
