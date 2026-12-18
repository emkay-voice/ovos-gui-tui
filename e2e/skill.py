"""The OVOS side of the end-to-end test: a skill and the listener and audio services, as they really talk – OVOS'
own GUIInterface and bus messages. One JSON line per step, so run.py knows what the screen should show; at the
questions it waits for the answers run.py gives on the screen, and says what reached the bus."""
import json
import sys
import time

from ovos_bus_client import Message, MessageBusClient
from ovos_bus_client.apis.gui import GUIInterface

SKILL = "ovos-skill-e2e.andlo"
hold = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0


def step(name):
    print(json.dumps({"step": name}), flush=True)
    time.sleep(hold)


bus = MessageBusClient()
bus.run_in_thread()
bus.connected_event.wait(10)
gui = GUIInterface(SKILL, bus=bus, config={"enabled": True})

step("rest")

bus.emit(Message("recognizer_loop:record_begin"))
step("listening")

bus.emit(Message("recognizer_loop:record_end"))
bus.emit(Message("recognizer_loop:utterance", {"utterances": ["show me a test"]}))
step("thinking")

bus.emit(Message("speak", {"utterance": "Here is your list."}))
bus.emit(Message("recognizer_loop:audio_output_start"))
# visemes as TTS gives them: each code with the second it ends at
bus.emit(Message("enclosure.mouth.viseme_list", {"start": time.time(),
                                                 "visemes": [[code, 0.15 * (i + 1)] for i, code in enumerate("0325" * 6)]}))
gui["title"] = "Shopping"
gui["items"] = [{"title": "Eggs"}, {"title": "Flour"}, {"title": "Milk"}]
gui.show_page("SYSTEM_list")
step("speaking")
bus.emit(Message("recognizer_loop:audio_output_end"))

gui.show_text("Hello from a real OVOS bus", title="ovos-gui-tui")
step("text")

gui.release()
bus.emit(Message("speak", {"utterance": "That was the list."}))
step("said")

bus.emit(Message("recognizer_loop:utterance", {"utterances": ["what does the moon smell like"]}))
bus.emit(Message("complete_intent_failure"))
step("unmatched")

# a question with answers: the screen sends the one chosen back, and the adapter emits it as gui.interaction
answers = []
bus.on("gui.interaction", lambda m: answers.append(m.data))
gui["question"] = "Did the test work?"
gui["yes_label"] = "It did"
gui.show_page("SYSTEM_confirm")
print(json.dumps({"step": "confirm"}), flush=True)
deadline = time.time() + 30
while not answers and time.time() < deadline:
    time.sleep(0.1)
gui.release()
print(json.dumps({"step": "answered", "data": answers[0] if answers else None}), flush=True)
time.sleep(hold)

# a spoken question: the screen starts listening (space) and types the answer, both over the core bus
heard = []
bus.on("mycroft.mic.listen", lambda m: heard.append("listen"))
bus.on("recognizer_loop:utterance", lambda m: heard.append(m.data))
bus.emit(Message("speak", {"utterance": "What is your favourite colour?", "expect_response": True}))
print(json.dumps({"step": "ask"}), flush=True)
deadline = time.time() + 30
while len(heard) < 2 and time.time() < deadline:
    time.sleep(0.1)
print(json.dumps({"step": "heard", "data": heard}), flush=True)
time.sleep(hold)
bus.close()
