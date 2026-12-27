# /// script
# dependencies = ["pyte", "playwright", "websockets", "audioop-lts"]
# ///
"""The stories of the voice on the real furb, with its real server and its real page in a browser: he speaks into the microphone of the page, and a stand-in for the paid models writes down what he said and reads aloud. Each story has to fail once a fault is planted.

FURB_ROOT=<furb> uv run -q check.py [story]
It wants a Mac for its voices, and `playwright install chromium`."""
import audioop, base64, concurrent.futures, contextlib, functools, http.server, json, os, pathlib, shutil, socket, struct, subprocess, sys, tempfile, threading, time, urllib.request, wave
sys.path.insert(0, os.environ["FURB_ROOT"] + "/check")
import inspect, touched
from play import World, tells
from playwright.sync_api import sync_playwright
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

STORY = "voice model 9 | He talks with a session from his phone, is answered at once, can cut in, and only his voice counts"

HERE, CACHE, STORIES = pathlib.Path(__file__).resolve().parent, pathlib.Path.home() / ".cache/furb-voice", {}
MIC = """navigator.mediaDevices.getUserMedia = async () => {
  const out = new AudioContext(), to = out.createMediaStreamDestination();
  window.speak = ([sound, loud]) => {
    const pcm = new Int16Array(Uint8Array.from(atob(sound), one => one.charCodeAt(0)).buffer), from = out.createBufferSource(), gain = out.createGain();
    gain.gain.value = loud;
    from.buffer = out.createBuffer(1, pcm.length, 16000);
    from.buffer.copyToChannel(Float32Array.from(pcm, one => one / 32768), 0);
    from.connect(gain).connect(to);
    from.start();
  };
  return to.stream;
};"""
CUES = "window.cues = []; for (const [name, tones] of Object.entries(CUES)) Object.defineProperty(CUES, name, { get: () => (cues.push(name), tones) }); 0"
# No page of a test stands in his network, and what is late after 30 s is so after 3.
CHANGED = ('shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"', '"none"'), ("30 * 3 **", "3 * 3 **")
ANSWER = 'say(json.dumps("{}"), about=re.findall(r"answer \\w+ ask\\d+", str(history))[-1])'
WAITS = 'await bash("touch {0}.waits; until [ -e {0} ]; do sleep 0.1; done")\n'  # work that ends once the story says so
LONG = 'say("There are forty two of them, " + "and each one has a story of its own " * 9)'

@functools.cache
def sound(*texts, by="Samantha", rest=1.7):
  """His words, with so many seconds between them."""
  parts = []
  for text in texts:
    with tempfile.NamedTemporaryFile(suffix=".wav") as file:
      subprocess.run(["say", "-v", by, "-o", file.name, "--data-format=LEI16@16000", text], check=True)
      with wave.open(file.name) as one: parts.append(one.readframes(one.getnframes()))
  return bytes(int(rest * 16000) * 2).join(parts)

class Speech(http.server.BaseHTTPRequestHandler):
  """Writes down the next of `texts` for each piece of sound, and reads a text aloud as a tone, a second for 15 letters."""
  def do_POST(self):
    asked, on = json.loads(self.rfile.read(int(self.headers["Content-Length"]))), self.server
    if no := on.no and on.no.pop(0): return self.send_error(no)
    if "input" in asked:
      on.read.append(asked)
      return self.gives(b"\0\x10\0\xf0" * (800 * len(asked["input"])), "audio/pcm;rate=24000")
    on.heard.append(base64.b64decode(asked["input_audio"]["data"]))
    self.gives(json.dumps({"text": on.texts.pop(0), "usage": {"cost": 0.25}}).encode())
  def do_GET(self): self.gives(b'{"data": {"total_cost": 0.5}}')
  def gives(self, body, kind="application/json"):
    self.send_response(200)
    for name, value in {"Content-Type": kind, "Content-Length": len(body), "X-Generation-Id": "one"}.items(): self.send_header(name, str(value))
    self.end_headers()
    with contextlib.suppress(OSError):  # who asked can be gone
      for at in range(0, len(body), 24000):
        self.wfile.write(body[at:at + 24000])
        time.sleep(self.server.slow)
  def log_message(self, *_): pass

class Talk(World):
  def __init__(self, browser, replies, plant=("", "")):
    self.browser, self.page, self.speech = browser, None, http.server.ThreadingHTTPServer(("127.0.0.1", 0), Speech)
    self.speech.texts, self.speech.heard, self.speech.read, self.speech.no, self.speech.slow = [], [], [], [], 0
    threading.Thread(target=self.speech.serve_forever, daemon=True).start()
    with socket.create_server(("127.0.0.1", 0)) as free: self.port = free.getsockname()[1]
    self.kit = kit = shutil.copytree(HERE, pathlib.Path(tempfile.mkdtemp(), "voice"), ignore=shutil.ignore_patterns(".git", "check.py", "try.py"))
    for old, new in plant, ("https://openrouter.ai/api/v1", f"http://127.0.0.1:{self.speech.server_port}"), *CHANGED:
      [file, *_] = [one for one in kit.glob("*.*") if old in one.read_text()]
      file.write_text(file.read_text().replace(old, new))
    super().__init__(kits=[kit])
    (toml := self.home / "furb.toml").write_text(toml.read_text().replace("[kits.voice]", f'[kits.voice]\nmodel = "scripted/{self.model}/model.py"\nport = {self.port}'))
    CACHE.mkdir(parents=True, exist_ok=True)
    (self.at / "u/.cache/furb-voice").symlink_to(CACHE)
    self.env |= {"UV_CACHE_DIR": str(CACHE.parent / "uv"), "UV_PYTHON_INSTALL_DIR": str(pathlib.Path.home() / ".local/share/uv/python"), "OPENROUTER_API_KEY": "none"}
    for one in replies: self.step("model " + one)
  def server(self): return subprocess.run(["lsof", "-ti", f"tcp:{self.port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout.split()  # its path names no home
  def dies(self): subprocess.run(["kill", "-9", *self.server()])
  def end(self):
    self.dies()  # it begins a daemon that is gone
    own = subprocess.run(["uv", "python", "find", "--script", self.home / "kits/voice/voice.py"], env=self.env, capture_output=True, text=True).stdout
    super().end()
    if "/environments-v2/voice-" in own: shutil.rmtree(pathlib.Path(own.strip()).parents[1])  # uv keeps one for each path
    shutil.rmtree(self.kit.parent)
  def opens(self):
    """He opens the page and taps."""
    self.step("begin voice")
    self.step("run voice()")
    self.until(self.stands, 60, "the server never stands")
    self.page = self.browser.new_page()
    self.page.add_init_script(MIC)
    self.page.goto(f"http://127.0.0.1:{self.port}")
    self.page.evaluate(CUES)
    self.page.click("#main")
    self.sees("Listening", "#state")
  def stands(self):
    with socket.socket() as one: return not one.connect_ex(("127.0.0.1", self.port))
  def tells(self):
    """What stood there at a fault."""
    jobs = sorted(self.home.glob("sessions/*/jobs/*/out"), key=os.path.getmtime)
    return "\n".join([f"Read aloud: {self.read()}", self.page.inner_text("body") if self.page else "no page yet", *[one.read_text(errors="replace")[-900:] for one in jobs[-2:]]])
  def says(self, *texts, loud=1, **by):
    self.speech.texts += texts
    self.page.evaluate("one => speak(one)", [base64.b64encode(sound(*texts, **by)).decode(), loud])
  def sees(self, text, where="#feed", seconds=20): self.until(lambda: text in self.page.inner_text(where), seconds, f"the page never shows: {text}")
  def read(self): return [one["input"] for one in self.speech.read]
  def cues(self): return self.page.evaluate("cues")

def chromium(on):
  """With no sound output of this Mac, where many plays slow the clock of a page."""
  return on.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--disable-audio-output"])

def story(old, new, *replies):
  def put(law): STORIES[law.__name__] = law, replies, (old, new)
  return put

@story('text[text.rfind(" ", 0, len(text) - left + 1) + 1:]', "text[-left:]", 'say("There are forty two of them: " + "TheStoryOfEachOneIsLongAndItHasNoEndAtAll " * 8)', 'say("I stop.")')
def cuts(w):
  """He is answered at once and can cut in, the agent knows what he did not hear, from the word that was cut, and each moment of his wait is kept"""
  w.says("Count all the files of the project.")
  w.sees("There are forty two")
  w.sees("Speaking", "#state")
  time.sleep(3)
  w.says("Stop now, that is enough for today.")
  w.sees("I stop.")
  missed = str(w.asks()[-1]["history"]).rpartition("he cut you before: ")[2]
  assert missed.startswith('"TheStoryOfEachOne') and "forty two" not in missed, missed
  moments = [json.loads(row)[1] for row in (w.home / "voice/moments.jsonl").read_text().splitlines()]
  assert moments[:7] == ["hears", "writes", "cut", "words", "sent", "furb", "item"], moments

@story("left > min(30, len(text) / 4)", "left > 0", LONG.replace("* 9", "* 5"), 'say("I stop.")')
def end(w):
  """He cuts in at the last words of an answer: the agent is told of nothing that he did not hear"""
  sound(stop := "Stop now, that is enough for today.")  # made before, so it begins at once
  w.says("Count all the files of the project.")
  w.sees("Speaking", "#state")
  w.until(lambda: 0 < json.loads((w.home / "voice/kept").read_text()).get("begun", [0, 0])[1] < 29, 60, "it never comes to its last words")
  w.says(stop)
  w.sees("I stop.")
  assert "he cut you before:" not in str(w.asks()[-1]["history"])

@story("NODS.issuperset(said)", "False", LONG)
def nod(w):
  """A nod does not cut the voice"""
  w.says("Count all the files of the project.")
  w.sees("Speaking", "#state")
  time.sleep(3)
  w.says("Yes, okay.")
  w.until(lambda: len(w.speech.heard) == 2, 9, "the nod is not heard")
  w.sees("Speaking", "#state")
  w.sees("Listening", "#state", 40)
  assert not w.page.query_selector("#feed span") and "okay" not in w.page.inner_text("#feed"), "the nod cut the voice"

@story("quiet = 3.5", "quiet = 0.8", 'say("I look.")')
def pause(w):
  """A pause in the middle of a sentence does not end his turn"""
  w.says("I want you to", "look at all the tests.", rest=2.9)
  w.sees("I want you to look at all the tests.")
  w.sees("I look.")

@story("self.phone.seen > self.fed + 1", "False", 'say("I look.")')
def low(w):
  """The end of his sentence is too low for his microphone, which closes: he is answered all the same"""
  w.says("Count all the files of the project.")
  w.sees("Hearing", "#state")
  w.page.evaluate("call.muted = 1")
  w.sees("I look.")

@story("(n in self.aside, n)", "n", 'say("I look.")\n' + WAITS.format("built") + 'say("The build is done.")', WAITS.format("noon") + 'say("It is noon.")')
def behind(w):
  """What finished work brought comes behind the answer to his last words"""
  w.says("Look at the build of today.")
  w.until(w.read, 20, "nothing is read")  # his next word ends what is not
  w.says("And tell me what time it is.")
  w.until(lambda: (w.folder / "noon.waits").exists(), 20, "the model is not asked")
  (w.folder / "built").touch()
  w.sees("The build is done.")
  (w.folder / "noon").touch()
  w.until(lambda: len(w.read()) == 3, 30, "not all is read aloud")
  assert w.read() == ["I look.", "It is noon.", "The build is done."], w.read()

@story('await phone.now("late")', "pass", 'say("I ask the shop.")\nred = ask(str, "How many tests are red?", "shop")', 'await bash("sleep 8")\nanswer("Three are red.", [*asks][-1])', 'say("The shop says that three are red.")')
def late(w):
  """What he says to another session goes there, he sees and hears who works on it, and the answer comes by itself"""
  w.step("begin shop")
  w.says("Ask the shop how many tests are red.")
  w.sees("I ask the shop.")
  w.sees("shop works on it", "#life")
  w.until(lambda: "late" in w.cues(), 9, "no sound says that it takes long")
  w.sees("three are red", seconds=30)

@story("self.file.write(pcm)", "0", 'say("I note all of it.")', 'say("You are back.")')
def lost(w):
  """The server dies in the middle of a word, and furb after it: he hears that, and each word comes once"""
  text = "Please write down each of these words, since not one of them may be lost on its way."
  w.says(text)
  time.sleep(2)
  w.dies()
  w.kill()
  w.sees("I note all of it.", seconds=60)
  assert w.given().count(text) == 1 and w.page.inner_text("#feed").count(text) == 1, w.given()[-600:]
  long = sum(len(one) for one in w.speech.heard) / len(sound(text))
  assert long > 0.95, f"only {long:.0%} of his sound was heard"
  assert {"lost", "back", "taken"} <= {*w.cues()}, w.cues()
  w.page.evaluate("call.mic.getTracks()[0].onmute()")
  w.sees("A phone call")
  w.page.click("#main")
  w.says("I am here again after that call.")
  w.sees("You are back.")

@story("echo or other and not", "echo or False and not", 'say("Good.")', 'say("It was you.")', 'say("All may talk.")')
def beside(w):
  """Only his voice counts. What others say stands apart, a tap says that it was he, and a switch lets everybody count"""
  w.says("Today I want to look at all the open work, and", "then we choose together what has to come first of it, and", "tomorrow morning we begin with the largest part.")
  w.sees("Good.")
  w.says("Did somebody see where my red coat is?", by="Daniel", loud=0.2)
  w.sees("Beside you: Did somebody")
  w.page.click("text=That was me")
  w.sees("It was you.")
  w.page.click("#set")
  w.page.click("#only")
  w.page.click("text=Done")
  w.says("I would like to have some tea now.", by="Daniel", loud=0.2)
  w.sees("All may talk.")

@story('place="person"', 'place="session"', 'say("Good.")', 'await tune(voice="Hélène", pace=2)\nsay("So it is faster by half.")')
def voices(w):
  """He picks another voice on the page, or asks for one and for another pace, and hears it at once and from then on"""
  w.page.click("#set")
  w.page.select_option("#voice", "Camille")
  w.page.click("text=Done")
  w.says("Count all the files of the project.")
  w.until(w.read, 20, "nothing is read")
  w.says("Please speak faster, and as Hélène.")
  w.sees("So it is faster")
  w.until(lambda: len(w.speech.read) == 2, 9, "it is not read")
  assert [one["voice"] for one in w.speech.read] == ["Camille", "Hélène"], w.speech.read
  assert "Hélène" in (w.home / "furb.toml").read_text()

@story("self.pays(model, usd)", "pass", 'say("Good.")')
def cost(w):
  """He sees what all of it cost, and where he fills an empty account, which loses no word. A quiet costs nothing"""
  w.speech.no = [402, 402, 0, 503]
  w.says("Count all the files of the project.")
  w.sees("openrouter.ai/settings/credits")
  w.sees("Good.")
  w.page.click("#set")
  w.sees("cost $0.75", "#sheet")
  time.sleep(5)
  assert (len(w.speech.heard), len(w.speech.read)) == (1, 1), "a quiet was paid"

@story("raise web.HTTPForbidden", "web.HTTPForbidden")
def guard(w):
  """No page of another site and nobody else of his network talks in his name"""
  def asks(**head):
    try: return urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{w.port}/", headers={name.replace("_", "-"): value for name, value in head.items()})).status
    except urllib.error.HTTPError as no: return no.code
  assert [asks(), asks(Host="evil.example"), asks(Origin="http://evil.example"), asks(X_Forwarded_For="100.1.1.1", Tailscale_User_Login="eve@example.com")] == [200, 403, 403, 403]

@story("swap(data[4:])", "data[4:]", 'say("I hear the app.")')
def app(w):
  """The iPhone app takes the call from the page, and talks on the same line with four bits for each sample"""
  swap, pcm, packets, index = lambda one: bytes(it >> 4 | (it & 15) << 4 for it in one), sound("Count all the files of the project.") + bytes(64000), [], 0
  for n, at in enumerate(range(0, len(pcm) - 3200, 3200), 1):
    first = struct.unpack_from("<h", pcm, at)[0]
    packed, (_, after) = audioop.lin2adpcm(pcm[at:at + 3200], 2, (first, index))
    packets.append(struct.pack("<IBhH", n, 0, first, index) + swap(packed))
    index = after
  w.speech.texts.append("Count all the files of the project.")
  told, tone = [], b""
  with connect(f"ws://127.0.0.1:{w.port}/live?client=app&page=1&call=1&epoch=&got=0", additional_headers={"Tailscale-User-Login": ""}) as one:
    for packet in packets: one.send(packet)
    while len(tone) < 24000:
      got = one.recv(timeout=20)
      if isinstance(got, bytes) and got[4] == 1: told.append(json.loads(got[5:])["is_"])
      elif isinstance(got, bytes): tone += audioop.adpcm2lin(swap(got[9:]), 2, struct.unpack_from("<hH", got, 5))[0]
      elif "beat" in got: one.send('{"ack": 0}')
  w.sees("The call goes on in another window.")
  assert {"hears", "words", "sent", "furb", "item"} <= {*told}, told
  assert 3000 < audioop.rms(tone, 2) < 5000, audioop.rms(tone, 2)
  assert audioop.rms(w.speech.heard[0][44:], 2) < 1.2 * audioop.rms(pcm[:-64000], 2), "his sound came as noise"

@story("self.passes()", "pass", 'say("I count them.")\nif "shop" in dict(history): print("The shop asks too.")', 'say("The shop asks which door you want.")', ANSWER.format("blue") + '\nsay("The shop has it.")', "pass")
def road(w):
  """A question of another session is read aloud once, with who asks and never over his words, and what he answers goes there"""
  # On a busy Mac both come in one turn, and a reply of the stand-in says one thing.
  w.step("begin shop")
  w.says("Please count all the files of the", "project and of each kit.")
  w.sees("Hearing", "#state")
  w.step('in shop: run door = ask(str, "Which door?", "@people")')
  w.until(lambda: len(w.read()) > 1, 30, "the question is not read aloud")
  w.sees("Speaking", "#state")
  w.sees("Listening", "#state")
  time.sleep(2)
  w.dies()
  w.kill()
  w.sees("Trying again", "#link")
  w.says("Take the blue one.")
  w.sees("Connected", "#link", 60)
  w.until(lambda: len(w.read()) > 2, 40, "nothing says that the answer went")
  time.sleep(4)
  assert w.read() == ["I count them.", "The shop asks which door you want.", "The shop has it."], w.read()
  w.step("holds furb log shop | grep blue")

@story("final and held != said", "False", 'say("Which branch shall go?")', ANSWER.format("old"), 'say("The old branch is deleted for good, yes?")', ANSWER.format("old") + '\nsay("It is gone.")')
def undone(w):
  """What nobody can undo is answered only once he said yes to his own choice, which the voice says back to him"""
  w.step("begin shop")
  w.step('in shop: run gone = choose("Which branch?", {"old": [60, "+ merged"], "new": [55, "+ empty"]}, his="It is gone for good")')
  w.sees("Which branch shall go?", seconds=30)
  w.sees("Speaking", "#state")
  w.sees("Listening", "#state")
  w.says("The old one.")
  w.sees("for good, yes?", seconds=30)
  w.step("holds ! furb log shop | grep -E 'ask[0-9]+ ended'")
  w.until(lambda: len(w.read()) > 1, 20, "his choice is not read aloud")
  w.sees("Listening", "#state")
  w.says("Yes, that one.")
  w.sees("It is gone.", seconds=30)
  w.step("holds furb log shop | grep -E 'ask[0-9]+ ended.*old'")

@story('  self.held = ""\n', "\n", 'await tune(paused="En pause.")\nawait bash("sleep 5")\nsay("The build is done.")', 'await tune(paused="")\nsay("The build is done, so we go on.")')
def held(w):
  """A pause that he asked for outlives a phone call, which it says in a word, and all else waits until he tells it to go on"""
  w.says("Please pause for a moment.")
  w.sees("The build is done.")
  w.page.evaluate("call.mic.getTracks()[0].onmute()")
  w.sees("A phone call")
  w.page.click("#main")
  w.until(lambda: len(w.read()) > 1, 9, "nothing says that it still pauses")
  time.sleep(4)
  w.says("Now we can go on.")
  w.until(lambda: len(w.read()) > 2, 20, "it does not go on")
  assert w.read() == ["En pause.", "En pause.", "The build is done, so we go on."], w.read()
  assert 'voice, paused, he cut you before: "The build is done.' in str(w.asks()[-1]["history"])

@story('one["id"] in kept', 'one["name"] == "voice"')
def named(w):
  """A session that he named voice stays his, and a copy of the one that speaks begins no server"""
  w.step('in voice2: run await fork("twin")')
  w.step("holds furb run twin 'print(40 + 2)' | grep 42")
  w.step("set kits.voice.pace 1.5")  # so the kit runs anew
  w.step("""holds/20 furb run twin 'print(kits["voice"]["settings"]["pace"])' | grep 1.5""")
  time.sleep(1)
  w.step("holds ! furb log twin | sed '1,/You are twin/d' | grep voice.py")

def play(name):
  law, replies, plant = STORIES[name]
  with sync_playwright() as on:
    browser = chromium(on)
    for fault in ("", ""), plant:
      w, why = Talk(browser, replies, fault), ""
      try:
        w.opens()
        law(w)
      except Exception as x: why = f"{type(x).__name__}: {x}\n{w.tells()}"
      finally: w.end()
      if bool(why) != any(fault): return f"BLIND {name}: it holds with {plant[1]!r} for {plant[0]!r}" if any(fault) else f"RED {name}: {why}"
  return f"holds {name}: {law.__doc__}"

if __name__ == "__main__":
  if sys.argv[1:]: sys.exit(print(told := play(sys.argv[1])) or told[:5] != "holds")
  those = touched.chosen(HERE, {name: (inspect.getsource(law), [plant]) for name, (law, _, plant) in STORIES.items()})
  with concurrent.futures.ThreadPoolExecutor(3) as pool: fell = [name for name, code in zip(those, pool.map(lambda name: subprocess.run([sys.executable, "-B", __file__, name]).returncode, those)) if code]
  tells("voice", STORY.partition(" | ")[2], ", ".join(fell))
  sys.exit(bool(fell))
