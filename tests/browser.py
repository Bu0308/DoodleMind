"""The game in a real browser, with a scripted AI (no models needed, about a minute).

    uv run --with playwright python tests/browser.py          (uses the installed Google Chrome)
    uv run --with playwright python tests/browser.py Layout   (one group only)
"""
import json
import socket
import subprocess
import time
import unittest
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SIZES = {"small phone": (360, 640), "phone": (375, 667), "tall phone": (390, 844), "small tablet": (700, 900), "tablet": (768, 1024),
         "tablet on its side": (1024, 768), "small phone on its side": (640, 360), "phone on its side": (844, 390),
         "wide phone on its side": (932, 430), "laptop": (1280, 640), "desktop": (1440, 900)}
LONGEST = max((w for w, right in json.loads((ROOT / "results/per_class.json").read_text()).items() if right >= 40), key=len)
SCREENS = ["", "daily", "levels", "room", "free", "ai-draws", "ai-thinks", "badges", "account"]


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.url = f"http://127.0.0.1:{port}/"
        cls.server = subprocess.Popen([ROOT / ".venv/bin/python", ROOT / "tests/fake_server.py", str(port)])
        cls.addClassCleanup(cls.server.wait)
        cls.addClassCleanup(cls.server.terminate)
        for _ in range(200):
            try:
                socket.create_connection(("127.0.0.1", port), 0.1).close()
                break
            except OSError:
                time.sleep(0.1)
        cls.play = sync_playwright().start()
        cls.addClassCleanup(cls.play.stop)
        cls.browser = cls.play.chromium.launch(channel="chrome")
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.ai({"cloud": 0.6, "tree": 0.2})

    def ai(self, says, hold=False):
        req = urllib.request.Request(self.url + "test/ai", json.dumps({"says": says, "hold": hold}).encode(), {"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(req))["calls"]

    def page(self, size=(1280, 720), name="", seen=True):
        c = self.browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=size[0] < 900)
        self.addCleanup(c.close)
        c.add_init_script(f"if (!localStorage['dm.player']) localStorage['dm.player'] = {json.dumps(name)};" + ("for (const k of ['', '.levels', '.daily']) localStorage['dm.seen' + k] = '1';" if seen else ""))
        p = c.new_page()
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        p.set_default_timeout(8000)
        return p

    def begin(self, p, where="#/play"):
        p.goto(self.url + where)
        p.wait_for_selector(".wordcard.new")
        return p.inner_text(".wordcard .word")

    def pen(self, p, points):
        b = p.locator("[data-pad]").bounding_box()
        for i, (x, y) in enumerate(points):
            p.mouse.move(b["x"] + x * b["width"], b["y"] + y * b["height"], steps=4)
            if not i:
                p.mouse.down()

    def stroke(self, p):
        self.pen(p, [(0.3, 0.3), (0.6, 0.6), (0.3, 0.7)])
        p.mouse.up()


class Rooms(Browser):
    def host(self, name="Teacher", only=False):
        t = self.page(name=name)
        t.goto(self.url + "#/room")
        if only:
            t.check("[data-only]")
        t.click("[data-host] button")
        return t, t.inner_text(".room-code")

    def student(self, code, name="Mai"):
        s = self.page((375, 812), name=name)
        s.goto(self.url + f"#/room?code={code}")
        s.click("[data-join] button")
        s.wait_for_selector("[data-players]")
        return s

    def test_one_tap_on_the_invite_link_joins(self):
        t, code = self.host()
        self.student(code)
        t.wait_for_selector("[data-players] .b-row >> nth=1")

    def test_closing_the_tab_and_joining_again_keeps_the_seat(self):
        t, code = self.host()
        s = self.student(code)
        again = s.context.new_page()
        s.close()
        again.goto(self.url + f"#/room?code={code}")
        again.click("[data-join] button")
        again.wait_for_selector("[data-players]")
        t.wait_for_timeout(1200)
        self.assertEqual(t.locator("[data-players] .b-row").count(), 2)

    def test_the_class_goes_on_when_the_host_closes_the_page(self):
        t, code = self.host()
        s = self.student(code)
        t.close()
        s.click("[data-next]")
        s.wait_for_selector("[data-timer] b:text-matches('^[23][0-9]$')")

    def test_a_teacher_who_only_runs_the_room_does_not_hold_up_the_class(self):
        t, code = self.host(only=True)
        s = self.student(code)
        t.click("[data-next]")
        t.wait_for_selector(".room-word")
        s.wait_for_selector("[data-word].new")
        self.ai({s.inner_text(".wordcard .word"): 0.9})
        self.stroke(s)
        t.wait_for_selector(".stamp:has-text('1 of 1 got it')", timeout=3000)
        t.click("[data-next]")
        t.click("[data-next][data-label='End this word']")
        s.wait_for_selector(".stamp.bad")


class Playing(Browser):
    def test_solving_a_word(self):
        p = self.page(name="Mai")
        self.ai({self.begin(p): 0.9})
        self.stroke(p)
        p.wait_for_selector(".stamp:has-text('The AI got it')")

    def test_the_ai_looks_while_the_pen_is_still_down(self):
        p = self.page(name="Mai")
        self.ai({self.begin(p): 0.9})
        self.pen(p, [(0.3, 0.3), (0.6, 0.6)])
        p.wait_for_selector(".stamp:has-text('The AI got it')", timeout=3000)
        # the pen never left the paper: that stroke must not run on into the next word
        p.wait_for_selector("[data-skip]:enabled")
        self.pen_on(p)
        blank = p.evaluate("!document.querySelector('[data-pad] canvas').getContext('2d').getImageData(0, 0, 600, 600).data.some((v) => v)")
        self.assertTrue(blank)

    def pen_on(self, p):
        b = p.locator("[data-pad]").bounding_box()
        p.mouse.move(b["x"] + 0.2 * b["width"], b["y"] + 0.2 * b["height"], steps=5)

    def test_ink_from_the_last_moment_is_still_looked_at(self):
        p = self.page(name="Mai")
        word = self.begin(p)
        p.wait_for_selector("[data-timer] b:text-is('1')", timeout=25000)
        self.ai({word: 0.9})
        self.pen(p, [(0.3, 0.3), (0.5, 0.5)])
        p.wait_for_timeout(750)
        self.pen_on(p)
        p.wait_for_selector(".stamp:has-text('The AI got it')", timeout=3000)
        self.assertEqual(p.locator(".heart.lost").count(), 0)

    def test_a_slow_ai_costs_no_heart(self):
        p = self.page(name="Mai")
        word = self.begin(p)
        self.ai({word: 0.9}, hold=True)
        self.stroke(p)
        p.wait_for_selector("[data-timer] b:text-is('0')", timeout=25000)
        p.wait_for_timeout(1500)
        self.assertEqual(p.locator(".stamp").count(), 0)
        self.ai({word: 0.9})
        p.wait_for_selector(".stamp:has-text('The AI got it')")
        self.assertEqual(p.locator(".heart.lost").count(), 0)

    def test_the_robot_only_says_it_is_close_when_it_is(self):
        p = self.page(name="Mai")
        word = self.begin(p)
        self.ai({"zzz": 0.95, "yyy": 0.03})
        self.stroke(p)
        p.wait_for_selector("[data-think]:has-text('show me more')")
        self.assertEqual(p.get_attribute(".thinker", "data-face"), "nghi")
        self.ai({"zzz": 0.95, word: 0.03})
        self.stroke(p)
        p.wait_for_selector("[data-think]:has-text('Getting warm')")
        self.assertEqual(p.get_attribute(".thinker", "data-face"), "sap-ra")

    def test_a_guest_names_the_stars_and_goes_on_to_level_2(self):
        p = self.page()
        p.goto(self.url + "#/play?level=1")
        for i in range(5):
            p.wait_for_selector(f".wordcard .lbl:has-text('word {i + 1} of 5')")
            p.wait_for_selector("[data-skip]:enabled")
            self.ai({p.inner_text(".wordcard .word"): 0.9})
            self.stroke(p)
            p.wait_for_selector(".stamp:has-text('The AI got it')")
        p.fill("#cn", "Mai Guest")
        p.click("[data-claim] [type=submit]")
        p.wait_for_selector(".wordcard .lbl:has-text('Level 2')")


class Layout(Browser):
    def test_nothing_sticks_out_sideways(self):
        p = self.page()
        for screen in SCREENS + ["play"]:
            p.goto(self.url + "#/" + screen)
            p.wait_for_timeout(250)
            wide = []
            for w in [*range(320, 1441, 40), 641, 768, 834, 900, 901, 932, 1180, 1181, 1380, 1381]:
                p.set_viewport_size({"width": w, "height": 800})
                extra = p.evaluate("document.documentElement.scrollWidth - innerWidth")
                if extra > 0:
                    wide.append((w, extra))
            with self.subTest(screen=screen or "home"):
                self.assertEqual(wide, [])

    def test_word_clock_canvas_and_tools_fit_one_screen(self):
        for name, size in SIZES.items():
            p = self.page(size, name="Mai")
            self.begin(p)
            p.evaluate("(w) => { document.querySelector('.wordcard .word').textContent = w; }", LONGEST)
            boxes = {k: p.locator(s).first.bounding_box() for k, s in {"word": ".wordcard", "clock": ".timer", "robot": ".thinker", "canvas": "[data-pad]", "tools": ".tools", "skip": "[data-skip]"}.items()}
            for part, b in boxes.items():
                with self.subTest(size=name, part=part):
                    self.assertGreaterEqual(b["y"], -1)
                    self.assertLessEqual(b["y"] + b["height"], size[1])
                    self.assertLessEqual(b["x"] + b["width"], size[0])
            with self.subTest(size=name, part="canvas size"):
                self.assertGreaterEqual(boxes["canvas"]["width"], min(size) * 0.52)
                self.assertAlmostEqual(boxes["canvas"]["width"], boxes["canvas"]["height"], delta=1)
            p.close()

    def test_play_now_is_in_sight(self):
        for name, size in SIZES.items():
            p = self.page(size)
            p.goto(self.url)
            p.wait_for_selector("[data-go]")
            seen = p.evaluate("""() => { const b = document.querySelector('[data-go]').getBoundingClientRect();
              return [b.top + 4, b.bottom - 4].every((y) => document.elementFromPoint(b.x + b.width / 2, y)?.closest('[data-go]')); }""")
            if "on its side" not in name or size[1] > 500:
                with self.subTest(size=name):
                    self.assertTrue(seen)
            p.close()


if __name__ == "__main__":
    unittest.main()
