"""Rules of a run: points, streak, hearts, the clock, levels.

    .venv/bin/python -m unittest discover tests
"""
import threading
import time
import unittest

from fake import AI, INK, app, auth, fresh_players, game
from fastapi.testclient import TestClient

web = TestClient(app())


def post(path, **body):
    return web.post("/api" + path, json=body)


class GameTest(unittest.TestCase):
    def setUp(self):
        self.folder = fresh_players()
        self.addCleanup(AI.release)

    def start(self, player="Mai", **body):
        state = post("/run", player=player, **body).json()["state"]
        return game.RUNS[state["id"]]

    def draw(self, run, right=True):
        AI.says = {run.word: 0.9} if right else {"something else": 0.9}
        return post(f"/run/{run.id}/guess", image=INK).json()

    def next(self, run):
        return post(f"/run/{run.id}/next").json()["state"]

    def set_clock(self, run, elapsed):
        run.start = time.time() - elapsed

    def play_level(self, run, right):
        """Five words, the first `right` of them guessed."""
        for i in range(game.STAGE_WORDS):
            out = self.draw(run) if i < right else post(f"/run/{run.id}/skip").json()
            if i < game.STAGE_WORDS - 1:
                self.next(run)
        return out["summary"]


class Points(GameTest):
    def test_faster_is_worth_more(self):
        run = self.start()
        self.assertGreaterEqual(self.draw(run)["points"], 98)
        self.next(run)
        self.set_clock(run, run.limit / 2)
        self.assertAlmostEqual(self.draw(run)["points"], 55, delta=2)

    def test_streak_multiplies_and_a_miss_ends_it(self):
        run = self.start()
        for _ in range(3):
            self.assertEqual(self.draw(run)["multiplier"], 1)
            self.next(run)
        self.assertEqual(self.draw(run)["multiplier"], 1.5)
        self.next(run)
        post(f"/run/{run.id}/skip")
        self.assertEqual((run.streak, run.lives), (0, 2))
        self.next(run)
        self.assertEqual(self.draw(run)["multiplier"], 1)
        self.assertEqual(game.multiplier(100), 3)

    def test_clock_gets_shorter_down_to_the_minimum(self):
        self.assertEqual([game.seconds_for(n) for n in (0, 1, 9, 10, 50)], [20, 19, 11, 10, 10])

    def test_three_misses_end_the_run_and_save_the_best_score(self):
        run = self.start()
        score = self.draw(run)["state"]["score"]
        for _ in range(3):
            self.next(run)
            out = post(f"/run/{run.id}/skip").json()
        self.assertEqual(out["state"]["phase"], "over")
        self.assertEqual(game.read_board(), {"Mai": score})

    def test_harder_words_accept_a_later_guess(self):
        said = {"a": 0.5, "b": 0.2, "cat": 0.16, "d": 0.1}
        self.assertEqual(game.judge(said, "cat", "Easy"), (3, False))
        self.assertEqual(game.judge(said, "cat", "Medium"), (3, False))
        self.assertEqual(game.judge(said, "cat", "Hard"), (3, True))
        self.assertEqual(game.judge(said, "d", "Hard"), (4, False))
        self.assertEqual(game.judge({"a": 0.8, "cat": 0.1}, "cat", "Hard"), (2, False))
        self.assertEqual(game.judge(said, "zebra", "Hard"), (None, False))


class Clock(GameTest):
    def test_time_up_costs_a_heart(self):
        run = self.start()
        self.draw(run, right=False)
        self.set_clock(run, run.limit)
        out = post(f"/run/{run.id}/timeout").json()
        self.assertEqual((out["event"], out["reason"], run.lives), ("fail", "time", 2))

    def test_a_page_clock_that_runs_ahead_costs_nothing(self):
        run = self.start()
        self.set_clock(run, run.limit - 5)
        self.assertIsNone(post(f"/run/{run.id}/timeout").json()["event"])
        self.assertEqual(run.lives, 3)

    def guess_while_busy(self, run, right=True):
        """Send a drawing while the AI is busy; returns (thread, answer) once the server has it."""
        AI.says = {run.word: 0.9} if right else {"something else": 0.9}
        AI.hold()
        answer, calls = {}, AI.calls
        t = threading.Thread(target=lambda: answer.update(post(f"/run/{run.id}/guess", image=INK).json()))
        t.start()
        while AI.calls == calls:
            time.sleep(0.005)
        return t, answer

    def test_a_right_drawing_sent_in_time_counts_even_if_the_ai_is_slow(self):
        run = self.start()
        self.set_clock(run, run.limit - 0.5)
        t, answer = self.guess_while_busy(run)
        self.set_clock(run, run.limit + 3)  # time passes while the AI is busy
        waiting = post(f"/run/{run.id}/timeout").json()
        self.assertIsNone(waiting["event"])
        self.assertTrue(waiting["wait"])
        AI.release()
        t.join()
        self.assertEqual((answer["event"], run.lives), ("solved", 3))

    def test_a_slow_ai_does_not_cost_points(self):
        run = self.start()
        t, answer = self.guess_while_busy(run)
        time.sleep(1)
        AI.release()
        t.join()
        self.assertGreaterEqual(answer["points"], 98)

    def test_a_wrong_drawing_still_loses_once_the_slow_ai_answers(self):
        run = self.start()
        self.set_clock(run, run.limit - 0.5)
        t, answer = self.guess_while_busy(run, right=False)
        self.set_clock(run, run.limit + 3)
        self.assertTrue(post(f"/run/{run.id}/timeout").json()["wait"])
        AI.release()
        t.join()
        self.assertEqual((answer["event"], run.lives), ("fail", 2))

    def test_a_drawing_sent_after_time_up_does_not_count(self):
        run = self.start()
        self.set_clock(run, run.limit + 2)
        out = self.draw(run)
        self.assertEqual((out["event"], run.lives), ("fail", 2))

    def test_a_late_answer_never_counts_for_the_next_word(self):
        run = self.start()
        t, answer = self.guess_while_busy(run)
        word = run.word
        post(f"/run/{run.id}/skip")
        self.next(run)
        run.word = word  # the hardest case: the old drawing would even match
        AI.release()
        t.join()
        self.assertIsNone(answer["event"])
        self.assertEqual((run.phase, run.solved), ("draw", 0))
        self.assertIsNone(run.last_image)

    def test_an_unreadable_drawing_does_not_block_the_clock(self):
        run = self.start()
        self.assertEqual(post(f"/run/{run.id}/guess", image="data:image/png;base64,xxxx").status_code, 400)
        self.set_clock(run, run.limit)
        self.assertEqual(post(f"/run/{run.id}/timeout").json()["event"], "fail")


class Levels(GameTest):
    def test_three_words_pass_and_open_the_next_level(self):
        self.assertEqual(post("/run", player="Mai", mode="levels", stage=2).status_code, 403)
        out = self.play_level(self.start(mode="levels", stage=1), right=3)
        self.assertEqual((out["stars"], out["passed"], out["next"]), (1, True, 2))
        self.assertEqual(post("/run", player="Mai", mode="levels", stage=2).status_code, 200)

    def test_two_words_do_not_pass(self):
        out = self.play_level(self.start(mode="levels", stage=1), right=2)
        self.assertEqual((out["stars"], out["passed"], out["next"]), (0, False, None))

    def test_a_guest_who_types_a_name_keeps_the_stars(self):
        run = self.start(player="", mode="levels", stage=1)
        out = self.play_level(run, right=5)
        self.assertEqual(out["stars"], 3)
        self.assertTrue(out["guest"])
        saved = post(f"/run/{run.id}/claim", player="Mai")
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["player"], "Mai")
        self.assertEqual(game.progress_of("Mai"), {1: 3})
        self.assertEqual(post("/run", player="Mai", mode="levels", stage=2).status_code, 200)

    def test_claiming_never_lowers_stars_and_works_once(self):
        self.play_level(self.start(player="Mai", mode="levels", stage=1), right=5)
        run = self.start(player="", mode="levels", stage=1)
        self.play_level(run, right=3)
        self.assertEqual(post(f"/run/{run.id}/claim", player="Mai").status_code, 200)
        self.assertEqual(game.progress_of("Mai"), {1: 3})
        self.assertEqual(post(f"/run/{run.id}/claim", player="Lan").status_code, 400)

    def test_claim_needs_a_free_name_and_a_passed_level(self):
        run = self.start(player="", mode="levels", stage=1)
        self.assertEqual(post(f"/run/{run.id}/claim", player="Mai").status_code, 400)
        self.play_level(run, right=3)
        auth.signup(auth.Credentials(name="Lan", password="secret1"))
        self.assertEqual(post(f"/run/{run.id}/claim", player="lan").status_code, 409)
        self.assertEqual(post(f"/run/{run.id}/claim", player="  ").status_code, 400)
        self.assertEqual(post(f"/run/{run.id}/claim", player="Mai").status_code, 200)


if __name__ == "__main__":
    unittest.main()
