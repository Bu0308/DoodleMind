"""The real pages and rules with the scripted AI, for test_browser.py: python tests/fake_server.py PORT"""
import sys

import uvicorn
from fake import AI, ROOT, app, fresh_players, game, rooms
from fastapi import Body
from fastapi.staticfiles import StaticFiles

server = app()
fresh_players()
game.drawing_index = lambda: ([], [], None)
rooms.AWAY = 3  # the tests do not wait ten seconds


@server.post("/test/ai")
def script(says: dict = Body(default={}), hold: bool = Body(default=False)):
    """What the AI answers from now on, and whether it keeps everyone waiting."""
    AI.says = says or AI.says
    (AI.hold if hold else AI.release)()
    return {"calls": AI.calls}


server.mount("/", StaticFiles(directory=ROOT / "web", html=True))
uvicorn.run(server, port=int(sys.argv[1]), log_level="error")
