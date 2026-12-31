# /// script
# dependencies = ["pyte", "playwright", "websockets", "audioop-lts", "sherpa-onnx==1.13.8"]
# ///
"""The longer cases of the voice, beside the stories of check.py and played as those are: once as it is, and once with a planted fault.

FURB_ROOT=<furb> uv run -q try.py [case or story]..     With no name all cases here."""
import base64, contextlib, sys, time
import check
from check import BUILD, COUNT, LONG, overtaken, plays, play, STORIES, WAITS, story, sound

OWN = [*STORIES]

@story('if "stop" in event', 'if "halt" in event', 'say("There are forty two of them, and each one of them has a long story of its own that I can tell you now.")', 'say("I stop.")')
def taps(w):
  """He taps to end the voice: it stops with no word of his, and the agent reads what he did not hear with his next words"""
  w.counts()
  time.sleep(2)
  w.page.click("#main")
  time.sleep(0.7)
  assert "Speaking" not in w.page.inner_text("#state"), "it speaks on"
  time.sleep(10)  # as long as all of it would take: else he would seem to have heard it
  w.says("Now tell me what you do.")
  w.sees("I stop.")
  assert 'voice, he cut you before: "' in str(w.asks()[-1]["history"])

@story('" ".join(one.text for one in self.pieces), "voice"', 'self.pieces[-1].text, "voice"', 'say("That is much.")')
def long(w):
  """Who speaks for longer than one piece holds is written down in parts, with nothing lost between them"""
  text = "I want you to write down each of these words. Not one of them may be lost while I am walking through the town. " * 8
  parts = [f"Part {n}." for n in range(6)]
  w.speech.texts += parts
  w.says(text)
  w.speech.texts[:] = parts[len(w.speech.heard):]
  w.sees("That is much.", seconds=90)
  many, whole = len(w.speech.heard), sum(len(one) for one in w.speech.heard) / len(sound(text))
  assert many > 1 and whole > 0.95 and " ".join(parts[:many]) in w.given(), (many, whole, w.given()[-300:])

@story("or not self.phone.socket or clock()", "or clock()", 'await bash("sleep 4")\nsay("It is done.")', 'say("I heard you type.")')
def away(w):
  """What comes with no call open, also to what he typed elsewhere, is read to nobody, and to him once he calls"""
  w.says(COUNT)
  w.sees("Count all the files")
  w.page.click("#end")
  time.sleep(9)
  assert not w.read(), "it was read to nobody"
  w.page.click("#main")
  w.listens()
  w.page.click("#end")
  w.step("in voice2: say Do you hear me?")
  time.sleep(5)
  w.page.click("#main")
  w.until(lambda: w.read() == ["It is done.", "I heard you type."], 20, "it is not read")

@story("self.last + 10", "self.last + 99", *BUILD)
def ready(w):
  """The model takes long over his last words: what stands ready of something else is read after ten seconds, so he never sits before a text with no voice"""
  overtaken(w)
  w.until(lambda: "The build is done." in w.read(), 25, "what stands ready is not read")
  (w.folder / "noon").touch()
  w.until(lambda: "It is noon." in w.read(), 40, "not all is read")

@story("not in me.loud: stop(id)", "not in me.loud: pass", WAITS.format("one") + 'say("One.")', 'say("Both.")')
def pieces(w):
  """He goes on before the model said a word to his first piece: he gets one answer to all of it, and not one to each"""
  w.says(COUNT)
  w.sees("Count all the files")
  time.sleep(1)
  w.says("And then run all the tests.")
  w.sees("Both.", seconds=30)
  (w.folder / "one").touch()
  time.sleep(5)
  assert w.read() == ["Both."], w.read()

@story("phone.socket, phone.seen = socket, clock()", "phone.seen = clock()", 'say("I am here.")')
def still(w):
  """His phone says nothing for so long that the server takes it for gone, and the connection stands. Then he speaks, and he hears the answer"""
  w.page.evaluate("void (window.line = socket, window.sends = WebSocket.prototype.send, WebSocket.prototype.send = () => {})")
  time.sleep(15)
  w.page.evaluate("void (WebSocket.prototype.send = window.sends)")
  w.says("Are you still there with me?")
  w.until(lambda: w.read() == ["I am here."], 30, "he hears nothing more")
  assert w.page.evaluate("socket === line"), "he was heard on a new line alone"

@story("== old or talk", "!= 0 or talk", 'say("Good.")')
def newer(w):
  """A new text of the page runs between two calls, and never within one"""
  with (w.home / "kits/voice/voice.py").open("a") as file: file.write("\n# a new line\n")
  before = w.server()
  time.sleep(6)
  assert before == w.server(), "the server ended in a call"
  w.page.click("#end")
  w.until(lambda: w.server() and not {*before} & {*w.server()}, 60, "the older server serves on")

@story("nod or echo or", "nod or", 'say("It is red in the front of the shop, and it is blue in the back of it, as I saw this morning. Which one do you want?")', 'say("So it is blue.")')
def echo(w):
  """A loudspeaker brings the voice back into the microphone: what sounds goes to the page alone. His answer to a question goes to the agent, though all of its words stand in the question"""
  w.speech.texts.append("It is red in the front of the shop.")
  back = [base64.b64encode(sound(w.speech.texts[0])).decode(), 0.5]
  w.says("Which colours are there?")
  w.speech.texts.reverse()
  w.sees("Speaking", "#state")
  w.page.evaluate("one => speak(one)", back)
  w.sees("Another voice, not sent: “It is red in the front")
  w.sees("Listening", "#state")
  w.says("It is blue in the back.")
  w.sees("So it is blue.")
  w.until(lambda: len(w.read()) == 2, 9, "his answer brings nothing")
  assert "front of the shop." not in w.given() and w.given().count("It is blue in the back.") == 1, w.given()[-600:]

def rest(w): return 0.4 < len(w.read()[1]) / len(w.read()[0]) < 0.9
LEFT = "self.begun = row, ", "self.begun = 0, "

@story(*LEFT, LONG)
def ends(w):
  """He ends the call in the middle of an answer and starts one again: he hears the rest from the phrase that was cut, once"""
  w.counts()
  time.sleep(9)
  w.page.click("#end")
  time.sleep(2)
  w.page.click("#main")
  w.until(lambda: len(w.read()) > 1, 20, "he hears no rest")
  assert rest(w), w.read()
  w.listens(40)
  w.page.click("#end")
  time.sleep(2)
  w.page.click("#main")
  time.sleep(5)
  assert len(w.read()) == 2, w.read()

@story(*LEFT, LONG)
def again(w):
  """The server ends while the phone has a part of an answer alone, and another one comes: he hears the rest from the phrase that was cut, and the screen shows the answer once"""
  w.speech.slow = 0.4
  w.counts()
  time.sleep(8)
  w.dies()
  w.until(lambda: len(w.read()) > 1, 60, "he hears no rest")
  assert w.page.inner_text("#feed").count("There are forty two") == 1 and rest(w), w.read()

@story("self.left(unsent)", 'self.left(said["left"] + unsent)', LONG)
def whole(w):
  """The server ends once the phone has all of an answer: that sounds on to its end, and nothing comes twice"""
  w.counts()
  time.sleep(5)
  w.dies()
  w.line(False)
  w.line(True)
  w.sees("Listening", "#state", 60)
  time.sleep(5)
  assert len(w.read()) == 1, w.read()

@story('"Tailscale-User-Login" not in request.headers', "False")
def takeover(w):
  """Neither a probe on this machine nor a window that dials again takes the call that a newer one holds"""
  for epoch, head in ("", {}), ("old", {"Tailscale-User-Login": ""}):
    with contextlib.suppress(check.ConnectionClosed), check.connect(f"ws://127.0.0.1:{w.port}/live?client=probe&page=9&call=1&epoch={epoch}&got=0", additional_headers=head) as probe:
      for _ in range(9): probe.recv(timeout=20)
    w.page.wait_for_timeout(3000)
  assert "another window" not in w.page.inner_text("#now"), "the probe took his call"
  w.sees("Listening", "#state")

if __name__ == "__main__":
  names = sys.argv[1:]
  if len(names) == 1: sys.exit(print(told := play(names[0])) or told[:5] != "holds")
  sys.exit(bool(plays(__file__, names or [one for one in STORIES if one not in OWN])))
