import json
import threading
import unittest
from pathlib import Path

from server.events import ServiceError
from server.service import DATASETS, Limits, StreamService
from tests._server_fixture import committed_dev_score


BACKEND = Path(__file__).resolve().parents[1]
WORDS = "beige Loomsy sneakers size 10 under 3000 please".split()


def load(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


class ServiceTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = StreamService()

    def assertError(self, status, code, call, *args, **kwargs):
        with self.assertRaises(ServiceError) as ctx:
            call(*args, **kwargs)
        self.assertEqual((ctx.exception.status, ctx.exception.code), (status, code))


class RunTest(ServiceTestCase):
    def feed(self, words, agent="hybrid"):
        run = self.service.new_run(agent, "r1")
        return run, [run.push(w) for w in words]

    def test_one_event_per_word_with_the_agents_own_trace(self):
        _, events = self.feed(WORDS)
        self.assertEqual([e["seq"] for e in events], list(range(1, 9)))
        for event, word in zip(events, WORDS):
            self.assertEqual((event["type"], event["version"], event["word"]), ("word", 1, word))
            self.assertEqual(event["trace"]["word"], word)
            self.assertNotIn("session", event)             # there are no sessions

    def test_the_commit_comes_once_and_the_latest_event_always_knows_about_it(self):
        _, events = self.feed(WORDS + ["thanks", "a", "lot"])
        self.assertEqual([e["seq"] for e in events if e["commit"]], [8])
        commit = events[7]["commit"]
        self.assertEqual((commit["product_id"], commit["seq"]), ("P0081", 8))
        self.assertEqual(commit["product"]["title"], "Loomsy Street Sneakers, Beige")
        self.assertTrue(all(e["committed"] is None for e in events[:7]))
        self.assertTrue(all(e["committed"]["product_id"] == "P0081" for e in events[7:]))

    def test_the_final_event(self):
        run, _ = self.feed(WORDS)
        final = run.finish()
        self.assertEqual((final["type"], final["words"], final["final_product_id"]), ("final", 8, "P0081"))
        self.assertEqual(final["filters"], {"category": "sneakers", "colour": "beige", "size": "10",
                                            "brand": "Loomsy", "max_price": 3000})
        self.assertEqual((final["searches"], final["evaluation"]), (1, None))
        self.assertEqual(final["commit"]["product_id"], "P0081")

    def test_unresolved_constraints_are_reported_and_block_the_commit(self):
        run, events = self.feed("navy Nike hoodies size M please".split())
        final = run.finish()
        self.assertEqual(final["unresolved"], ["brand: nike"])
        self.assertTrue(any(e["trace"]["unresolved"] for e in events))
        self.assertFalse(any(e["commit"] for e in events))

    def test_each_agent_variant(self):
        for name in ("hybrid", "heuristic", "learned"):
            with self.subTest(agent=name):
                run, _ = self.feed(WORDS, agent=name)
                self.assertEqual(run.finish()["final_product_id"], "P0081")

    def test_unknown_agent(self):
        self.assertError(400, "unknown_agent", self.service.new_run, "gpt")

    def test_a_finished_run_takes_no_more(self):
        run, _ = self.feed(["black"])
        run.finish()
        self.assertError(409, "run_finished", run.push, "cap")
        self.assertError(409, "run_finished", run.finish)

    def test_words_are_validated(self):
        run = self.service.new_run()
        for bad in ("", "   ", "two words", "a\tb", 5, None, ["x"], "x" * 101):
            with self.subTest(word=bad):
                self.assertError(400, "bad_word", run.push, bad)

    def test_odd_words_are_fine(self):
        run = self.service.new_run()
        for word in ("size,", "Rs.", "₹2,500", "\U0001F45F", "काली", "x" * 100):
            run.push(word)

    def test_the_word_limit(self):
        service = StreamService(limits=Limits(max_words=5), lexicon=self.service.lexicon,
                                directory=self.service.directory)
        run = service.new_run()
        for _ in range(5):
            run.push("hello")
        self.assertError(413, "too_many_words", run.push, "hello")


class StatelessTest(ServiceTestCase):
    """The agent is causal, so a stateless call that replays the words gives the live answer."""

    def test_step_equals_feeding_the_words_one_by_one_at_every_prefix(self):
        run = self.service.new_run()
        for n, word in enumerate(WORDS, start=1):
            live = run.push(word)
            self.assertEqual(self.service.step(WORDS[:n]), live, f"after {n} words")

    def test_step_knows_about_a_commit_made_earlier(self):
        event = self.service.step(WORDS + ["thanks"])
        self.assertIsNone(event["commit"])
        self.assertEqual(event["committed"]["product_id"], "P0081")

    def test_answer_and_run(self):
        self.assertEqual(self.service.answer(WORDS)["final_product_id"], "P0081")
        events = self.service.run(WORDS)
        self.assertEqual([e["type"] for e in events], ["start"] + ["word"] * 8 + ["final"])
        self.assertEqual(events[0]["words"], WORDS)

    def test_bad_input(self):
        for bad in (None, [], "text", 5):
            with self.subTest(words=bad):
                self.assertError(400, "bad_request", self.service.step, bad)
        self.assertError(400, "bad_word", self.service.step, ["two words"])
        self.assertError(413, "too_many_words", self.service.step, ["w"] * 501)
        self.assertError(400, "unknown_agent", self.service.step, ["w"], "x")

    def test_calls_are_independent(self):
        a = self.service.step("black cap".split())
        self.service.step("navy hoodie size M".split())
        self.assertEqual(self.service.step("black cap".split()), a)

    def test_many_threads_at_once(self):
        words = "navy Urbanyx hoodie size XS no wait S sorry M".split()
        expected = self.service.answer(words)["final_product_id"]
        results, errors = [], []

        def work():
            try:
                results.append(self.service.answer(words)["final_product_id"])
            except Exception as err:                       # pragma: no cover
                errors.append(err)

        threads = [threading.Thread(target=work) for _ in range(32)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual((errors, results), ([], [expected] * 32))


class EquivalenceTest(ServiceTestCase):
    """The interface must not change what the agent decides: it must match the kit harness."""

    def check(self, set_name, results_file):
        logged = {r["id"]: r for r in load(BACKEND / "outputs" / results_file)}
        differences = []
        for request in load(DATASETS[set_name][0]):
            events = list(self.service.replay(example=request["id"]))
            final = events[-1]
            commits = [[e["seq"], e["commit"]["product_id"]] for e in events
                       if e["type"] == "word" and e["commit"]]
            want = logged[request["id"]]
            if (final["final_product_id"] != want["final"]
                    or commits != [list(c) for c in want["commits"]]
                    or final["searches"] != want["searches"]
                    or abs(final["evaluation"]["score"] - want["score"]) > 1e-12):
                differences.append(request["id"])
        self.assertEqual(differences, [])

    def test_dev_through_the_interface_equals_the_committed_results(self):
        self.check("dev", "results.jsonl")

    def test_the_other_sets_through_the_interface_equal_the_committed_results(self):
        for name in ("dev_extra", "dev_extra_brutal", "dev_hinglish", "dev_hinglish_brutal"):
            with self.subTest(set=name):
                self.check(name, f"results_{name}.jsonl")

    def test_stateless_answers_equal_the_committed_results_too(self):
        logged = {r["id"]: r for r in load(BACKEND / "outputs" / "results.jsonl")}
        for request in load(BACKEND / "dev.jsonl")[:60]:
            self.assertEqual(self.service.answer(request["words"])["final_product_id"],
                             logged[request["id"]]["final"], request["id"])


class ReplayTest(ServiceTestCase):
    def test_free_text(self):
        events = list(self.service.replay(text="beige Loomsy sneakers size 10 under 3000 please"))
        self.assertEqual([e["type"] for e in events], ["start"] + ["word"] * 8 + ["final"])
        self.assertEqual(events[-1]["final_product_id"], "P0081")

    def test_an_example_is_scored_with_the_kits_scorer(self):
        events = list(self.service.replay(example="dev-0006"))
        evaluation = events[-1]["evaluation"]
        self.assertEqual(events[0]["request_id"], "dev-0006")
        self.assertTrue(evaluation["correct"])
        self.assertEqual((evaluation["early_words"], evaluation["wrong_commits"]), (2, 0))
        self.assertAlmostEqual(evaluation["score"], 0.4 + 0.6 * 2 / 12)

    def test_bad_requests_are_rejected_before_anything_streams(self):
        self.assertError(400, "bad_request", self.service.replay)
        self.assertError(400, "bad_request", self.service.replay, "a", "dev-0001")
        self.assertError(400, "bad_request", self.service.replay, "   ")
        self.assertError(404, "unknown_example", self.service.replay, None, "nope")
        self.assertError(400, "unknown_agent", self.service.replay, "black", None, "x")
        self.assertError(400, "text_too_long", self.service.replay, "word " * 2000)
        self.assertError(413, "too_many_words", self.service.replay, "w " * 600)


class ExamplesAndResultsTest(ServiceTestCase):
    def test_listing_filtering_and_paging(self):
        page = self.service.examples("dev", limit=5)
        self.assertEqual((page["total"], len(page["items"])), (300, 5))
        self.assertEqual(self.service.examples("dev", tag="correction", limit=500)["total"], 55)
        self.assertEqual(self.service.examples("dev", tag="plain", limit=500)["total"], 177)
        self.assertEqual(self.service.examples("dev_extra")["total"], 150)
        first = self.service.examples("dev", limit=3)["items"]
        second = self.service.examples("dev", limit=3, offset=3)["items"]
        self.assertEqual(len({e["id"] for e in first + second}), 6)
        self.assertLessEqual(len(self.service.examples("dev", limit=99999)["items"]), 500)
        self.assertEqual(self.service.examples("dev", offset=-5)["offset"], 0)

    def test_unknown_set(self):
        self.assertError(404, "unknown_set", self.service.examples, "nope")
        self.assertError(404, "unknown_set", self.service.results, "nope")

    def test_example_detail_has_the_gold_answer(self):
        detail = self.service.example_detail("dev-0006")
        self.assertEqual((detail["target"], detail["gold_filters"]["brand"]), ("P0982", "Sonquil"))
        self.assertEqual(detail["target_product"]["product_id"], "P0982")

    def test_results_match_the_committed_report(self):
        result = self.service.results("dev")
        self.assertAlmostEqual(result["summary"]["score"], committed_dev_score(), delta=0.05)
        self.assertEqual(result["summary"]["wrong_commits"], 0)
        self.assertAlmostEqual(result["baseline"]["score"], 20.0, delta=0.05)
        self.assertEqual(len(result["requests"]), 300)
        json.dumps(result)

    def test_info(self):
        info = self.service.info()
        self.assertEqual((info["version"], info["products"]), (1, 1074))
        self.assertEqual(info["datasets"], {"dev": 300, "dev_extra": 150, "dev_extra_brutal": 150,
                                             "dev_hinglish": 150, "dev_hinglish_brutal": 150})
        self.assertAlmostEqual(info["break_even_risk"], 0.0387, places=3)


class SearchLimitServiceTest(ServiceTestCase):
    def test_a_limit_of_zero_means_no_early_commit(self):
        events = self.service.run(["beige", "Loomsy", "sneakers", "size", "10", "under", "4000", "please"],
                                  max_wasted_searches=0)
        self.assertFalse(any(e.get("commit") for e in events if e["type"] == "word"))
        self.assertEqual(events[-1]["searches"], 1)

    def test_a_bad_limit_is_refused(self):
        for bad in (-1, 11):
            with self.assertRaises(ServiceError) as caught:
                self.service.run(["black"], max_wasted_searches=bad)
            self.assertEqual(caught.exception.code, "bad_search_limit")


class UploadTest(ServiceTestCase):
    """A test file given to the server is listed, replayed and scored like the built-in sets."""

    DEV = (BACKEND / "dev.jsonl").read_text(encoding="utf-8")

    def test_the_whole_dev_file_scores_exactly_as_the_committed_results(self):
        kept = self.service.upload("dev.jsonl", self.DEV)
        self.assertEqual((kept["requests"], kept["scorable"], kept["skipped"]), (300, 300, []))
        result = self.service.results("upload")
        self.assertAlmostEqual(result["summary"]["score"], committed_dev_score(), delta=0.05)
        self.assertEqual(result["summary"]["wrong_commits"], 0)

    def test_a_request_from_the_file_is_listed_and_replayed_with_its_score(self):
        self.service.upload("dev.jsonl", self.DEV)
        first = self.service.examples("upload", limit=1)["items"][0]
        self.assertEqual(first["id"], "upload:dev-0001")
        evaluation = list(self.service.replay(example="upload:dev-0006"))[-1]["evaluation"]
        self.assertTrue(evaluation["correct"])
        self.assertAlmostEqual(evaluation["score"], 0.5)

    def test_a_json_array_and_plain_text_are_accepted_and_text_alone_cannot_be_scored(self):
        row = json.loads(self.DEV.splitlines()[0])
        kept = self.service.upload("a.json", json.dumps([row, {"text": "black cap"}, "navy hoodie size M"]))
        self.assertEqual((kept["requests"], kept["scorable"]), (3, 1))
        kept = self.service.upload("b.txt", "black cap\nnavy hoodie size M")
        self.assertEqual((kept["requests"], kept["scorable"]), (2, 0))
        self.assertError(400, "nothing_to_score", self.service.results, "upload")
        events = list(self.service.replay(example=self.service.examples("upload")["items"][0]["id"]))
        self.assertIsNone(events[-1]["evaluation"])

    def test_bad_files_are_refused_and_the_old_upload_is_replaced(self):
        self.assertError(400, "bad_upload", self.service.upload, "empty", "")
        self.assertError(400, "bad_upload", self.service.upload, "no words", '{"id": "x"}')
        self.assertError(413, "too_many_requests", self.service.upload, "big", "black cap\n" * 2001)
        self.service.upload("one", "black cap")
        self.service.upload("two", "navy hoodie\nred cap")
        self.assertEqual(self.service.examples("upload")["total"], 2)

    def test_no_file_no_set(self):
        self.assertError(404, "no_upload", StreamService().examples, "upload")


class CatalogueSearchTest(ServiceTestCase):
    def test_typing_part_of_words_finds_the_products(self):
        page = self.service.catalogue("snea black", limit=5)
        self.assertGreater(page["total"], 0)
        for product in page["items"]:
            self.assertIn("sneakers", product["category"])
            self.assertEqual(product["colour"], "black")

    def test_no_query_lists_everything_and_nonsense_finds_nothing(self):
        self.assertEqual(self.service.catalogue("")["total"], 1074)
        self.assertEqual(self.service.catalogue("zzzqq")["total"], 0)

    def test_a_stray_word_does_not_empty_the_list_and_paging_works(self):
        page = self.service.catalogue("black running shoes size 9", limit=3)
        self.assertGreater(page["total"], 3)
        self.assertEqual(page["items"][0]["colour"], "black")
        second = self.service.catalogue("black running shoes size 9", limit=3, offset=3)
        self.assertNotEqual([p["product_id"] for p in page["items"]], [p["product_id"] for p in second["items"]])

    def test_info_names_the_uploaded_file(self):
        service = StreamService()
        self.assertIsNone(service.info()["upload"])
        service.upload("mine.jsonl", "black cap")
        self.assertEqual(service.info()["upload"], {"name": "mine.jsonl", "requests": 1})


if __name__ == "__main__":
    unittest.main()
