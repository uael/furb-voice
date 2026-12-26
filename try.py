# /// script
# dependencies = ["pyte", "playwright", "websockets", "audioop-lts"]
# ///
"""The longer cases of the voice, beside the stories of check.py and played as those are: once as it is, and once with a planted fault.

FURB_ROOT=<furb> uv run -q try.py [case or story]..     With no name all cases here.
FURB_ACCOUNTS=<a furb.toml with an account> uv run -q try.py real      A talk in French with a real model, for a person to judge. Its speech has stand-ins, so only the model is paid."""
import base64, contextlib, os, pathlib, subprocess, sys, time, urllib.request
import check
from check import chromium, LONG, play, STORIES, Talk, WAITS, story, sound
from playwright.sync_api import sync_playwright

OWN = [*STORIES]

@story('if "stop" in event', 'if "halt" in event', 'say("There are forty two of them, and each one of them has a long story of its own that I can tell you now.")', 'say("I stop.")')
def taps(w):
  """He taps to end the voice: it stops with no word of his, and the agent reads what he did not hear with his next words"""
  w.says("Count all the files of the project.")
  w.sees("Speaking", "#state")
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
  w.says("Count all the files of the project.")
  w.sees("Count all the files")
  w.page.click("#end")
  time.sleep(9)
  assert not w.read(), "it was read to nobody"
  w.page.click("#main")
  w.sees("Speaking", "#state")
  w.sees("Listening", "#state")
  w.page.click("#end")
  w.step("in voice2: say Do you hear me?")
  time.sleep(5)
  w.page.click("#main")
  w.until(lambda: w.read() == ["It is done.", "I heard you type."], 20, "it is not read")

@story("clock() + 10", "clock() + 99", 'say("I look.")\n' + WAITS.format("built") + 'say("The build is done.")', WAITS.format("noon") + 'say("It is noon.")')
def ready(w):
  """The model takes long over his last words: what stands ready of something else is read after ten seconds, so he never sits before a text with no voice"""
  w.says("Look at the build of today.")
  w.until(lambda: w.read() == ["I look."], 20, "he hears nothing")
  w.says("And tell me what time it is.")
  w.until(lambda: (w.folder / "noon.waits").exists(), 20, "the model is not asked")
  (w.folder / "built").touch()
  w.until(lambda: "The build is done." in w.read(), 25, "what stands ready is not read")
  (w.folder / "noon").touch()
  w.until(lambda: "It is noon." in w.read(), 40, "not all is read")

@story("not in me.loud: stop(id)", "not in me.loud: pass", WAITS.format("one") + 'say("One.")', 'say("Both.")')
def pieces(w):
  """He goes on before the model said a word to his first piece: he gets one answer to all of it, and not one to each"""
  w.says("Count all the files of the project.")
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

@story("while texts() == old or", "while True or", 'say("Good.")')
def newer(w):
  """A new text of the page runs between two calls, and never within one"""
  gets = lambda: urllib.request.urlopen(f"http://127.0.0.1:{w.port}/").read().decode()
  with (w.home / "kits/voice/voice.py").open("a") as file: file.write("\n# a new line\n")
  server = lambda: subprocess.run(["pgrep", "-f", f"python.*{w.home}/kits/voice/voice.py"], capture_output=True, text=True).stdout.split()
  before = server()
  time.sleep(6)
  assert before == server(), "the server ended in a call"
  w.page.click("#end")
  w.until(lambda: server() and not {*before} & {*server()} and w.stands() and gets(), 60, "the older server serves on")

@story("nod or echo or", "nod or", 'say("It is red in the front of the shop, and it is blue in the back of it, as I saw this morning. Which one do you want?")', 'say("So it is blue.")')
def echo(w):
  """A loudspeaker brings the voice back into the microphone: what sounds goes to the page alone. His answer to a question goes to the agent, though all of its words stand in the question"""
  w.speech.texts.append("It is red in the front of the shop.")
  back = [base64.b64encode(sound(w.speech.texts[0])).decode(), 0.5]  # made before, since `say` takes seconds
  w.says("Which colours are there?")
  w.speech.texts.reverse()
  w.sees("Speaking", "#state")
  w.page.evaluate("one => speak(one)", back)
  w.sees("Beside you: It is red in the front")
  w.sees("Listening", "#state")
  w.says("It is blue in the back.")
  w.sees("So it is blue.")
  w.until(lambda: len(w.read()) == 2, 9, "his answer brings nothing")
  assert "Beside" not in w.given() and w.given().count("It is blue in the back.") == 1, w.given()[-600:]

LEFT = "self.begun = row, ", "self.begun = 0, "

@story(*LEFT, LONG)
def ends(w):
  """He ends the call in the middle of an answer and starts one again: he hears the rest from the phrase that was cut, once"""
  w.says("Count all the files of the project.")
  w.sees("Speaking", "#state")
  time.sleep(9)
  w.page.click("#end")
  time.sleep(2)
  w.page.click("#main")
  w.until(lambda: len(w.read()) > 1, 20, "he hears no rest")
  assert len(w.read()[0]) * 0.4 < len(w.read()[1]) < len(w.read()[0]) * 0.9, w.read()
  w.sees("Speaking", "#state")
  w.sees("Listening", "#state", 40)
  w.page.click("#end")
  time.sleep(2)
  w.page.click("#main")
  time.sleep(5)
  assert len(w.read()) == 2, w.read()

@story(*LEFT, LONG)
def again(w):
  """The server ends while the phone has a part of an answer alone, and another one comes: he hears the rest from the phrase that was cut, and the screen shows the answer once"""
  w.speech.slow = 0.4
  w.says("Count all the files of the project.")
  w.sees("Speaking", "#state")
  time.sleep(8)
  w.dies()
  w.until(lambda: len(w.read()) > 1, 60, "he hears no rest")
  assert w.page.inner_text("#feed").count("There are forty two") == 1 and len(w.read()[0]) * 0.4 < len(w.read()[1]) < len(w.read()[0]) * 0.9, w.read()

@story("self.left(unsent)", 'self.left(said["left"] + unsent)', LONG)
def whole(w):
  """The server ends once the phone has all of an answer: that sounds on to its end, and nothing comes twice"""
  w.says("Count all the files of the project.")
  w.sees("Speaking", "#state")
  time.sleep(5)
  w.dies()
  w.sees("Trying again", "#link")
  w.sees("Connected", "#link", 60)
  w.sees("Listening", "#state", 60)
  time.sleep(5)
  assert len(w.read()) == 1, w.read()

@story('"Tailscale-User-Login" not in request.headers', "False")
def takeover(w):
  """A probe on this machine takes no call that a phone holds"""
  with contextlib.suppress(check.ConnectionClosed), check.connect(f"ws://127.0.0.1:{w.port}/live?client=probe&page=9&call=1&epoch=&got=0") as probe:
    for _ in range(9): probe.recv(timeout=20)
  w.page.wait_for_timeout(3000)
  assert "another window" not in w.page.inner_text("#feed"), "the probe took his call"
  w.sees("Listening", "#state")

def real():
  """What he hears and what another session gets, with its seconds. It asks him twice, once while he paused."""
  with sync_playwright() as on:
    w = Talk(chromium(on), [])
    w.model_ = pathlib.Path(os.environ["FURB_ACCOUNTS"]).expanduser().read_text()
    (w.home / "furb.toml").write_text(f"{w.model_}\n[kits.voice]\non = true\nport = {w.port}\n")
    began, told = time.time(), 0
    def he(text): print(f"      he says: {text}", flush=True); w.says(text, by="Thomas")
    def hears(least=1, most=60, calm=8):
      nonlocal told
      end, last, now = time.time() + most, time.time(), told
      while time.time() < end and (now - told < least or time.time() - last < calm):
        if len(w.read()) != now: now, last = len(w.read()), time.time()
        time.sleep(0.2)
      print(f"{time.time() - began:4.0f} s he hears: {w.read()[told:now]}", flush=True)
      told = now
    try:
      w.step("begin shop")
      w.opens()
      he("Salut, dis-moi bonjour en une phrase."); hears()
      w.step("""in shop: run pick = choose("Which colour does the door get?", {"red": [60, "+ people see it from the street - it fades"], "blue": [55, "+ it stays as it is - it looks cold"]})"""); hears()
      he("Prends la bleue."); hears()
      he("Attends, mets-toi en pause, je dois parler à quelqu'un."); hears()
      he("Bonjour madame, je voudrais deux baguettes."); hears(0, 15, 14)
      w.step("""in shop: run name = ask(str, "What shall the shop be called? See `docs/names.md:12`.", "@people")"""); hears(0, 15, 14)
      w.page.evaluate("call.mic.getTracks()[0].onmute()"); time.sleep(2); w.page.click("#main"); hears()
      he("C'est bon, on peut reprendre."); hears(1, 60, 14)
      he("Appelle-la La Porte Bleue."); hears()
      w.step("$ furb log shop")
      print("the shop got:", *[row for row in w.face.text().splitlines() if "ended: " in row or "Porte Bleue" in row], sep="\n  ")
    finally: w.end()

if __name__ == "__main__":
  names = sys.argv[1:]
  if names == ["real"]: sys.exit(real())
  if len(names) == 1: sys.exit(print(told := play(names[0])) or told[:5] != "holds")
  import concurrent.futures
  with concurrent.futures.ThreadPoolExecutor(3) as pool: sys.exit(any([*pool.map(lambda name: subprocess.run([sys.executable, "-B", __file__, name]).returncode, names or [one for one in STORIES if one not in OWN])]))
