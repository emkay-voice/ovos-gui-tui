import asyncio
import json

from ovos_gui_tui import protocol as p
from ovos_gui_tui.client import Gui1Client
from ovos_gui_tui.replay import ReplayLink, fake_visemes, recording, replay_link


def run(frames, session="default"):
    got, faults = [], []

    async def go():
        client = Gui1Client(replay_link(frames, loop=False, speed=1000), got.append, session,
                            on_fault=faults.append)
        await asyncio.wait_for(client.run(retry=False), 5)
    asyncio.run(go())
    return got, faults


def test_the_tour_plays_through_the_client():
    got, faults = run([f for f in recording("tour") if f.get("type") != "pause"])
    names = [f.event_name for f in got if isinstance(f, p.Status)]
    assert "ovos.utterance.speak" in names and "ovos.audio.output.visemes" in names
    assert not faults


def test_frames_for_another_session_are_ignored():
    frames = [{"type": "idle"}]

    class Other(ReplayLink):
        def emit(self, frame):
            if frame.get("type") == "idle":
                frame = {**frame, "session_id": "kitchen"}
                self.queue.put_nowait(json.dumps(frame))
            else:
                super().emit(frame)

    got, faults = [], []

    async def go():
        async def connect():
            return Other(frames, loop=False, step=0, hold=0)
        await asyncio.wait_for(Gui1Client(connect, got.append, on_fault=faults.append).run(retry=False), 5)
    asyncio.run(go())
    assert got == [] and faults == ["frame for session kitchen ignored"]


def test_fake_visemes_end_closed():
    v = fake_visemes("Hello there")
    assert v[-1][0] == 4 and all(a[1] <= b[1] for a, b in zip(v, v[1:]))


def test_over_a_real_websocket():
    """A tiny adapter on localhost: welcome on hello, one status frame, then it closes."""
    import websockets

    got, hellos = [], []

    async def adapter(ws):
        hello = json.loads(await ws.recv())
        hellos.append(hello)
        await ws.send(json.dumps({"type": "welcome", "protocol": "ovos-gui-1", "version": 1,
                                  "session_id": hello["session_id"], "server": "test"}))
        await ws.send(json.dumps({"type": "status", "event_name": "speak", "data": {"utterance": "hi"},
                                  "session_id": hello["session_id"]}))

    async def go():
        from ovos_gui_tui.client import websocket_link
        async with websockets.serve(adapter, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            client = Gui1Client(websocket_link(f"ws://127.0.0.1:{port}/gui1"), got.append)
            await asyncio.wait_for(client.run(retry=False), 5)
    asyncio.run(go())
    assert hellos[0]["type"] == "hello" and hellos[0]["protocol"] == "ovos-gui-1"
    assert got == [p.Status("speak", {"utterance": "hi"}, "default")]
