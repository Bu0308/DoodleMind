"""Class rooms: joining, coming back, a host who leaves or only runs the room, and the clock."""
import threading
import time
import unittest

from fake import AI, INK, app, fresh_players, rooms
from fastapi.testclient import TestClient

web = TestClient(app())


def post(path, **body):
    return web.post("/api/room" + path, json=body)


class RoomTest(unittest.TestCase):
    def setUp(self):
        fresh_players()
        self.addCleanup(AI.release)

    def open(self, rounds=3, **body):
        r = post("", player="Teacher", rounds=rounds, **body).json()
        self.code, self.host = r["state"]["code"], r["pid"]
        self.room = rooms.ROOMS[self.code]

    def join(self, name, **body):
        return post(f"/{self.code}/join", player=name, **body)

    def look(self, pid):
        return web.get(f"/api/room/{self.code}?pid={pid}").json()

    def do(self, what, pid):
        return post(f"/{self.code}/{what}", pid=pid)

    def draw(self, pid, right=True):
        AI.says = {self.room.word: 0.9} if right else {"something else": 0.9}
        return post(f"/{self.code}/guess", pid=pid, image=INK).json()

    def time_up(self):
        self.room.start -= rooms.ROOM_SECONDS + 1
        self.room.deadline -= rooms.ROOM_SECONDS + 1

    def gone(self, pid):
        """This player's page has not been heard from for a while."""
        self.room.players[pid]["seen"] = time.time() - rooms.AWAY - 1


class Playing(RoomTest):
    def test_a_whole_game(self):
        self.open(rounds=1)
        mai = self.join("Mai").json()["pid"]
        self.assertEqual(self.do("next", mai).status_code, 403)
        self.do("next", self.host)
        self.assertEqual(self.draw(mai)["event"], "solved")
        self.assertEqual(self.look(mai)["phase"], "draw")
        self.assertEqual(self.draw(self.host)["state"]["phase"], "reveal")
        self.assertEqual(self.do("next", self.host).json()["phase"], "over")

    def test_a_name_is_used_once(self):
        self.open()
        self.join("Mai")
        self.assertEqual(self.join("mai").status_code, 409)


class Avatars(RoomTest):
    def test_everyone_sees_the_avatar_a_player_picked(self):
        self.open(avatar="cat")
        pid = self.join("Mai", avatar="dino").json()["pid"]
        for who in (self.host, pid):
            self.assertEqual({p["name"]: p["avatar"] for p in self.look(who)["players"]}, {"Teacher": "cat", "Mai": "dino"})

    def test_coming_back_can_change_the_avatar(self):
        self.open()
        pid = self.join("Mai", avatar="dino").json()["pid"]
        self.join("Mai", pid=pid, avatar="frog")
        self.assertEqual([p["avatar"] for p in self.look(pid)["players"] if p["me"]], ["frog"])

    def test_an_avatar_is_only_a_short_plain_word(self):
        self.open()
        for bad in ("<img src=x>", "a" * 21, "../cat"):
            self.assertEqual(self.join("Mai", avatar=bad).status_code, 422)


class HostOnly(RoomTest):
    def test_the_word_ends_when_every_student_is_done(self):
        self.open(plays=False)
        mai, lan = (self.join(n).json()["pid"] for n in ("Mai", "Lan"))
        self.do("next", self.host)
        self.draw(mai)
        self.assertEqual(self.look(self.host)["phase"], "draw")
        self.draw(lan)
        self.assertEqual(self.look(self.host)["phase"], "reveal")

    def test_a_host_who_does_not_play_cannot_score_and_is_listed_last(self):
        self.open(plays=False)
        self.join("Zoe")
        self.do("next", self.host)
        out = self.draw(self.host)
        self.assertIsNone(out["event"])
        self.assertEqual([p["name"] for p in out["state"]["players"]], ["Zoe", "Teacher"])
        self.assertFalse(out["state"]["me"]["plays"])

    def test_the_host_can_end_a_word_early(self):
        self.open()
        mai = self.join("Mai").json()["pid"]
        self.do("next", self.host)
        self.assertEqual(self.do("end", mai).status_code, 403)
        self.assertEqual(self.do("end", self.host).json()["phase"], "reveal")
        self.assertIsNone(self.draw(mai)["event"])


class ComingAndGoing(RoomTest):
    def test_someone_else_can_go_on_when_the_host_is_gone(self):
        self.open()
        mai = self.join("Mai").json()["pid"]
        self.assertEqual(self.do("next", mai).status_code, 403)
        self.gone(self.host)
        self.assertTrue(self.look(mai)["is_host"])
        self.assertEqual(self.do("next", mai).json()["phase"], "draw")

    def test_the_first_host_is_host_again_when_back(self):
        self.open()
        mai = self.join("Mai").json()["pid"]
        self.gone(self.host)
        self.assertTrue(self.look(mai)["is_host"])
        self.assertTrue(self.look(self.host)["is_host"])
        self.assertFalse(self.look(mai)["is_host"])

    def test_a_host_who_leaves_for_good_hands_over(self):
        self.open()
        mai = self.join("Mai").json()["pid"]
        self.do("leave", self.host)
        self.assertTrue(self.look(mai)["is_host"])

    def test_players_who_are_gone_do_not_hold_up_the_class(self):
        self.open(plays=False)
        mai, lan = (self.join(n).json()["pid"] for n in ("Mai", "Lan"))
        self.do("next", self.host)
        self.draw(mai)
        self.gone(lan)
        self.assertEqual(self.look(self.host)["phase"], "reveal")

    def test_coming_back_on_the_same_device_keeps_name_and_points(self):
        self.open()
        mai = self.join("Mai").json()["pid"]
        self.do("next", self.host)
        points = self.draw(mai)["points"]
        back = self.join("Mai", pid=mai).json()
        self.assertEqual((back["pid"], back["state"]["me"]["score"]), (mai, points))
        self.assertEqual(len(back["state"]["players"]), 2)

    def test_coming_back_on_another_device_works_once_the_old_one_is_gone(self):
        self.open()
        mai = self.join("Mai").json()["pid"]
        self.assertEqual(self.join("Mai").status_code, 409)
        self.gone(mai)
        self.assertEqual(self.join("mai").json()["pid"], mai)

    def test_an_old_seat_does_not_rename_a_new_player(self):
        """Two people sharing a device: the saved seat is only for the same name."""
        self.open()
        mai = self.join("Mai").json()["pid"]
        lan = self.join("Lan", pid=mai).json()
        self.assertNotEqual(lan["pid"], mai)
        self.assertEqual(lan["state"]["me"]["name"], "Lan")


class Clock(RoomTest):
    def busy_guess(self, pid, right=True):
        AI.says = {self.room.word: 0.9} if right else {"something else": 0.9}
        AI.hold()
        answer, calls = {}, AI.calls
        t = threading.Thread(target=lambda: answer.update(post(f"/{self.code}/guess", pid=pid, image=INK).json()))
        t.start()
        while AI.calls == calls:
            time.sleep(0.005)
        return t, answer

    def test_time_up_ends_the_word(self):
        self.open()
        self.do("next", self.host)
        self.time_up()
        self.assertEqual(self.look(self.host)["phase"], "reveal")

    def test_a_drawing_sent_in_time_counts_when_the_ai_is_slow(self):
        self.open()
        mai = self.join("Mai").json()["pid"]
        self.do("next", self.host)
        t, answer = self.busy_guess(mai)
        self.time_up()
        self.assertEqual(self.look(self.host)["phase"], "draw")  # the class waits for the AI
        AI.release()
        t.join()
        self.assertEqual(answer["event"], "solved")
        self.assertEqual(self.look(self.host)["phase"], "reveal")


if __name__ == "__main__":
    unittest.main()
