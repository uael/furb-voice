# /// script
# dependencies = ["pyte", "playwright", "websockets", "audioop-lts", "sherpa-onnx==1.13.8"]
# ///
"""The stories of the voice on the real furb, its server and its page in a browser: he speaks into the microphone of the page, and a stand-in for the paid models writes down what he said and reads aloud.

FURB_ROOT=<furb> uv run -q check.py [story]
It wants `playwright install chromium`."""
import array, audioop, base64, concurrent.futures, contextlib, functools, http.server, json, os, pathlib, shutil, socket, struct, subprocess, sys, tempfile, threading, time, urllib.request
import sherpa_onnx  # 2.0 reads no text by itself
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
EAR = """window.ear = []; { const from = call.out.createMediaStreamSource(call.way.stream), node = call.out.createScriptProcessor(2048, 1, 1);
  node.onaudioprocess = ({ inputBuffer }) => { const one = inputBuffer.getChannelData(0); ear.push([Math.max(...one.map(Math.abs)), one.filter((it, n) => n && it * one[n - 1] < 0).length]); };
  from.connect(node).connect(call.out.destination); } 0"""  # what he hears, for each twentieth of a second: how loud, and how often it crosses the middle
CUES = "window.cues = []; for (const [name, tones] of Object.entries(CUES)) Object.defineProperty(CUES, name, { get: () => (cues.push(name), tones) }); 0"
# No page of a test stands in his network, and a wait is long after 3 s in place of 8.
CHANGED = ('shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"', '"none"'), ("WAIT = 8", "WAIT = 3"), ("AWAY = 600", "AWAY = 4")
ANSWER = 'say(json.dumps("{}"), about=re.findall(r"answer \\w+ ask\\d+", str(history))[-1])'
WAITS = 'await bash("touch {0}.waits; until [ -e {0} ]; do sleep 0.1; done")\n'  # work that ends once the story says so
COUNT = "Count all the files of the project."
LONG = 'say("There are forty two of them, " + "and each one has a story of its own " * 9)'

@functools.cache
def people():
  if not (at := CACHE / "vits-piper-en_GB-vctk-medium-int8").exists(): subprocess.run(f"cd $(mktemp -d) && curl -sfL https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{at.name}.tar.bz2 | tar xj && mv {at.name} {CACHE}/", shell=True, check=True)
  model = sherpa_onnx.OfflineTtsVitsModelConfig(model=str(*at.glob("*.onnx")), tokens=f"{at}/tokens.txt", data_dir=f"{at}/espeak-ng-data", noise_scale=0.3, noise_scale_w=0.3, length_scale=1.2)
  return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=model)))

HE, OTHER = 90, 99  # far from each other

@functools.cache
def sound(*texts, by=HE, rest=1.7, later=1):
  """His words, with so many seconds between them."""
  parts = []
  for text in texts:
    got = people().generate(text, sid=by)
    parts.append(audioop.ratecv(array.array("h", [int(one * 32767 * (later if parts else 1)) for one in got.samples]).tobytes(), 2, 1, got.sample_rate, 16000, None)[0])
  return bytes(int(rest * 16000) * 2).join(parts)

class Speech(http.server.BaseHTTPRequestHandler):
  """Writes down the next of `texts` for each piece of sound, and reads a text aloud as a tone, a second for 15 letters."""
  def do_POST(self):
    asked, on = json.loads(self.rfile.read(int(self.headers["Content-Length"]))), self.server
    if no := on.no and on.no.pop(0): return self.send_error(no)
    on.paths.append(self.path)
    if "input" in asked:
      on.read.append(asked)
      return self.gives(b"\0\x10\0\xf0" * (800 * len(asked["input"])), "audio/pcm;rate=24000")
    on.heard.append(sound := base64.b64decode(asked["input_audio"]["data"]))
    if sound not in on.given: on.given[sound] = on.texts.pop(0) if on.texts else ""  # a slow browser breaks a sentence in two, and a server that died asks again
    self.gives(json.dumps({"text": on.given[sound], "usage": {"cost": 0.25}}).encode())
  def do_GET(self):
    if self.headers["Authorization"] != "Bearer " + self.server.key: return self.send_error(401)
    self.gives(json.dumps({"data": {"total_cost": 0.5, "total_usage": 1, "total_credits": self.server.filled}}).encode())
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
    self.speech.texts, self.speech.given, self.speech.heard, self.speech.read, self.speech.no, self.speech.slow, self.speech.key, self.speech.filled, self.speech.paths = [], {}, [], [], [], 0, "none", 2, []
    threading.Thread(target=self.speech.serve_forever, daemon=True).start()
    with socket.create_server(("127.0.0.1", 0)) as free: self.port = free.getsockname()[1]
    self.kit = kit = shutil.copytree(HERE, pathlib.Path(tempfile.mkdtemp(), "voice"), ignore=shutil.ignore_patterns(".git", "check.py", "try.py"))
    for old, new in plant, ("https://openrouter.ai/api/v1", f"http://127.0.0.1:{self.speech.server_port}"), *CHANGED:
      [file, *_] = [one for one in (*kit.glob("*.py"), kit / "page.html") if old in one.read_text()]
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
    self.until(self.stands, 60, "no server")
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
  def counts(self):
    """He asks for something, and the voice begins."""
    self.says(COUNT)
    self.sees("Speaking", "#state")
  def listens(self, seconds=20):
    """The voice speaks to its end."""
    self.sees("Speaking", "#state")
    self.sees("Listening", "#state", seconds)
  def phoned(self):
    """A phone call takes the sound, and he taps to go on."""
    self.page.evaluate("call.mic.getTracks()[0].onmute()")
    self.sees("A phone call", "#now")
    self.page.click("#main")
  def line(self, stands): self.until(lambda: self.page.evaluate("Boolean(on)") == stands, 60, f"the line is not {stands}")
  def read(self): return [one["input"] for one in self.speech.read]
  def reads(self, more, seconds=20): self.until(lambda: len(self.read()) > more, seconds, "no more is read aloud")
  def moments(self): return [json.loads(row)[1] for row in (self.home / "voice/moments.jsonl").read_text().splitlines()]
  def cues(self): return self.page.evaluate("cues")
  def past(self): return str(self.asks()[-1]["history"])

def chromium(on):
  """With no sound output of this Mac, where many plays slow the clock of a page."""
  return on.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--disable-audio-output"])

def story(old, new, *replies):
  def put(law): STORIES[law.__name__] = law, replies, (old, new)
  return put

@story('text[text.rfind(" ", 0, len(text) - left + 1) + 1:]', "text[-left:]", 'say("There are forty two of them: " + "TheStoryOfEachOneIsLongAndItHasNoEndAtAll " * 8)', 'say("I stop.")')
def cuts(w):
  """He is answered at once and can cut in, the agent knows what he did not hear, from the word that was cut, and each moment of his wait is kept"""
  w.says(COUNT)
  w.sees("There are forty two")
  w.sees("Speaking", "#state")
  time.sleep(3)
  w.says("Stop now, that is enough for today.")
  w.sees("I stop.")
  missed = w.past().rpartition("he cut you before: ")[2]
  assert missed.startswith('"TheStoryOfEachOne') and "forty two" not in missed, missed
  assert w.moments()[:7] == ["hears", "writes", "cut", "words", "sent", "furb", "item"], w.moments()

@story('["peak"] / 4', '["peak"] * 0', LONG, 'say("I stop.")')
def car(w):
  """A noise beside him pauses nothing, and a soft word of his does"""
  w.counts()
  time.sleep(2)
  w.says(COUNT, loud=0.2)
  w.speech.texts[-1] = ""
  w.until(lambda: len(w.speech.heard) == 2, 20, "no noise")
  assert w.moments().count("hears") == 1
  w.says("Stop it now.", loud=0.5)
  w.sees("I stop.")
  assert w.moments().count("hears") == 2

@story("left > min(30, len(text) / 4)", "left > 0", LONG.replace("* 9", "* 5"), 'say("I stop.")')
def end(w):
  """He cuts in at the last words of an answer: the agent is told of nothing that he did not hear"""
  sound(stop := "Stop now, that is enough for today.")  # made before, so it begins at once
  w.counts()
  w.until(lambda: 0 < json.loads((w.home / "voice/kept").read_text()).get("begun", [0, 0])[1] < 29, 60, "no last words")
  w.says(stop)
  w.sees("I stop.")
  assert "he cut you before:" not in w.past()

@story(' - {*words(self.settings["kits.voice.ignored"])}', "", LONG)
def nod(w):
  """A nod does not cut the voice, nor does the name of his dog"""
  w.step('set kits.voice.ignored "Rex"')
  w.counts()
  time.sleep(3)
  w.says("Rex! Yes, okay.")
  w.until(lambda: len(w.speech.heard) == 2, 9, "the nod is not heard")
  w.listens(40)
  assert not w.page.query_selector("#feed span") and "okay" not in w.page.inner_text("#feed")
  w.says("Rex! Rex! Rex!")
  w.sees("not sent: “Rex")

@story("quiet = 3.5", "quiet = 0.8", 'say("I look.")')
def pause(w):
  """A pause in the middle of a sentence ends no turn of his, also when he goes on softly"""
  w.says("In this project of today I want you to", "look at all the tests of the project.", rest=2, later=0.1)
  w.sees("In this project of today I want you to look at all the tests of the project.")
  w.sees("I look.")

@story("self.phone.seen > self.fed + 1", "False", 'say("I look.")')
def low(w):
  """The end of his sentence is too low for his microphone, which closes: he is answered all the same"""
  w.says(COUNT)
  w.sees("Hearing", "#state")
  w.page.evaluate("call.muted = 1")
  w.sees("I look.")

BUILD = 'say("I look.")\n' + WAITS.format("built") + 'say("The build is done.")', WAITS.format("noon") + 'say("It is noon.")'
def overtaken(w):
  """A build ends while the model works on his next words."""
  w.says("Look at the build of today.")
  w.reads(0)  # his next word ends what is not
  w.says("And tell me what time it is.")
  w.until(lambda: (w.folder / "noon.waits").exists(), 20, "no ask")
  (w.folder / "built").touch()

@story("(n in self.aside, n)", "n", *BUILD)
def behind(w):
  """What finished work brought comes behind the answer to his last words"""
  overtaken(w)
  w.sees("The build is done.")
  (w.folder / "noon").touch()
  w.reads(2, 30)
  assert w.read() == ["I look.", "It is noon.", "The build is done."]

@story('kind == "ask" and', "0 and", WAITS.format("one") + 'say("I ask the shop.")\ntry: ask(str, "How many tests are red?", "shop")\nexcept Refused: ask(str, str(history), "shop")', WAITS.format("two") + 'answer("Three are red.", [*asks][-1])', 'say("The shop says that three are red.")', "pass")
def late(w):
  """What he says to another session goes there in his words, and the answer comes by itself. He hears that the voice or the shop takes long, and nothing once his words need no answer"""
  late = lambda: w.cues().count("late")
  w.step("begin shop")
  w.says("Ask the shop how many tests are red.")
  w.until(late, 15, "no sound for the voice")
  (w.folder / "one").touch()
  w.sees("I ask the shop.")
  w.sees("shop is at work", "#now")
  before = late()
  w.until(lambda: late() > before, 15, "no sound for the shop")
  (w.folder / "two").touch()
  w.sees("three are red", seconds=30)
  w.says("Thank you for that.")
  w.until(lambda: "Thank you" in w.given(), 20, "no ask")
  time.sleep(1)
  before = late()
  time.sleep(6)
  assert late() == before
  w.step("holds furb log shop | grep 'Ask the shop how'")

@story("sign = 2.5 * long\n", "sign = long\n", WAITS.format("one"))
def calm(w):
  """While others work he hears next to nothing: a low, soft sound now and then, and a long quiet between two"""
  w.page.evaluate(EAR)
  w.says("Ask the shop how many tests are red.")
  w.until(lambda: "late" in w.cues(), 15, "no sound")
  w.page.evaluate("ear.length = 0")
  time.sleep(10)
  parts = w.page.evaluate("ear")
  loud = [turns for peak, turns in parts if peak > 0.004]
  assert len(loud) < len(parts) / 2, parts
  assert max(peak for peak, _ in parts) < 0.12 and max(loud) < 60, parts

@story("(call.hearing ? holds : plays)(call)", "(call.hearing ? now => now.out.suspend() : now => (now.out.resume(), plays(now)))(call)", LONG)
def flows(w):
  """He speaks over the voice: it is still at once, and the stream goes on, since an iPhone repeats the end of one that stands"""
  w.counts()
  time.sleep(2)
  w.page.evaluate(EAR)
  w.says("Wait a moment, I want to say something else about the files of this project.")
  w.sees("Hearing", "#state")
  time.sleep(0.5)
  w.page.evaluate("ear.length = 0")
  before = w.page.evaluate("call.out.currentTime")
  time.sleep(1.5)
  went = w.page.evaluate("call.out.currentTime") - before
  assert went > 1, went
  assert max(peak for peak, _ in w.page.evaluate("ear")) < 0.01, "the voice sounds over his words"

@story("self.back or clock() - self.last > AWAY", "False", 'say("I count them.")', 'say("The red door is painted.")')
def news(w):
  """He comes back after a time away and hears first, with no question of his, what the others told meanwhile, and that once"""
  w.step("begin shop")
  w.says(COUNT)
  w.listens()
  w.page.click("#end")
  w.step('in shop: run say("The door has its red now.")')
  time.sleep(5)
  w.page.click("#main")
  w.reads(1)
  assert "shop rests: The door has its red now." in w.past()
  time.sleep(9)
  assert len(w.read()) == 2

@story("self.file.write(pcm)", "0", 'say("I note all of it.")', 'say("You are back.")')
def lost(w):
  """The server dies in the middle of a word, and furb after it: he hears that, and each word comes once"""
  text = "Please write down each of these words, since not one of them may be lost on its way."
  w.says(text)
  time.sleep(2)
  w.dies()
  w.kill()
  w.sees("I note all of it.", seconds=60)
  assert w.given().count(text) == 1 and w.page.inner_text("#feed").count(text) == 1
  long = sum(len(one) for one in w.speech.heard) / len(sound(text))
  assert long > 0.95, long
  assert {"lost", "back", "taken"} <= {*w.cues()}, w.cues()
  w.phoned()
  w.says("I am here again after that call.")
  w.sees("You are back.")

@story('os.environ["FURB"], "link"', '"sh", "-c", "[ -S $FURB_HOME/socket ] || $FURB serve > /dev/null 2>&1 < /dev/null & sleep 1; exec $FURB link"', 'say("I look.")', 'say("All are green.")')
def half(w):
  """furb ends in the middle of a line, as at an update: the talk goes on in the same server, and furb is no part of the one that began it"""
  w.says("Look at the tests.")
  w.sees("I look.")
  before = w.server()
  w.kill("link")
  (at := w.home / "socket").unlink(missing_ok=True)
  with socket.socket(socket.AF_UNIX) as furb:
    furb.bind(str(at))
    furb.listen()
    one = furb.accept()[0]  # closed at the end, or what it never read takes the half line away
    one.sendall(b'{"rows": [')
    one.shutdown(socket.SHUT_WR)
  at.unlink()
  w.says("And how many of them are green?")
  assert w.server() == before, "the server ended"
  w.sees("All are green.", seconds=60)
  w.dies()  # it began the furb of now, since nobody else was there
  w.until(lambda: w.server() not in ([], before), 60, "no server")
  assert not (said := [one for one in w.home.glob("sessions/*/jobs/*/out") if "still runs after its end" in one.read_text(errors="replace")]), f"furb is a part of the server: {said[0].read_text(errors='replace')[-200:]}"

@story("echo or other and not", "echo or False and not", 'say("Good.")', 'say("It was you.")', 'say("All may talk.")')
def beside(w):
  """Only his voice counts. What others say stands apart, a tap says that it was he, and a switch lets everybody count"""
  w.says("Today I want to look at all the open work, and", "then we choose together what has to come first of it, and", "tomorrow morning we begin with the largest part.")
  w.sees("Good.")
  w.says("Did somebody see where my red coat is?", by=OTHER, loud=0.2)
  w.sees("not sent: “Did somebody")
  w.page.click("text=It was me")
  w.sees("It was you.")
  w.page.click("#set")
  w.page.click("#only")
  w.says("I would like to have some tea now.", by=OTHER, loud=0.2)
  w.sees("All may talk.")

@story('place="person"', 'place="session"', 'say("Good.")', 'await tune(voice="Hélène", pace=2)\nsay("So it is faster by half.")')
def voices(w):
  """He picks another voice on the page, or asks for one and for another pace, and hears it at once and from then on"""
  w.page.click("#set")
  w.page.select_option("#voice", "Camille")
  w.says(COUNT)
  w.reads(0)
  w.says("Please speak faster, and as Hélène.")
  w.sees("So it is faster")
  w.reads(1)
  assert [one["voice"] for one in w.speech.read] == ["Camille", "Hélène"], w.speech.read
  assert "Hélène" in (w.home / "furb.toml").read_text()

@story("call?.ready && lit(call)", "0")
def lit(w):
  """The screen stays on in a call, also after a look at another page"""
  assert w.page.evaluate("asked = 0; WakeLock.prototype.request = async () => (asked++, { release() {} }); document.onvisibilitychange(); asked"), "it goes dark"

@story("wants && asks()", "0")
def wants(w):
  """What his account lacks stands on the page and below the address before he speaks, and goes by itself once he signed in and filled it"""
  w.page.click("#end")
  w.speech.key, w.speech.filled = "new", 1
  w.page.reload()
  w.sees("/login openrouter", "#now")
  assert w.page.is_disabled("#main") and not w.page.is_visible("#mute")
  w.step("run voice()")
  w.step("holds/20 grep 'login openrouter' $FURB_HOME/sessions/*/jobs/*/out")
  (w.home / "key").write_text("new")
  w.step('set kits.providers.accounts [{"name": "openrouter", "key": {"file": "%s"}}]' % (w.home / "key"))
  w.sees("openrouter.ai/settings/credits", "#life[href]")
  w.speech.filled = 2
  w.sees("Tap to talk", "#now")
  w.page.click("#main")
  w.sees("Listening", "#state")

@story("self.pays(model, usd)", "pass", 'say("Good.")')
def cost(w):
  """He sees what all of it cost, and where he fills an empty account, which loses no word. A quiet costs nothing"""
  w.speech.no = [503, 402, 503, 0, 503]
  w.says(COUNT)
  w.sees("openrouter.ai/settings/credits")
  w.sees("Good.", seconds=40)
  w.page.click("#set")
  w.sees("$0.75", "#sheet")
  time.sleep(5)
  assert (len(w.speech.heard), len(w.speech.read)) == (1, 1), "a quiet was paid"

@story("if first:", "if 0:", 'say("I have it.")')
def kept(w):
  """Kept sound is sent, and an unwritten piece holds up none"""
  w.says("No.")
  w.speech.texts[-1] = None
  w.sees("say it again")
  w.speech.no = [503] * 3
  w.says(COUNT)
  time.sleep(5)
  w.dies()
  w.speech.no.clear()
  w.sees("I have it.", seconds=60)

@story("url = common.listed(at)", "url = {}", 'say("Good.")', 'say("Fine.")')
def own(w):
  """A lent computer hears and speaks, and once it is gone OpenRouter does, and he hears why"""
  (kept := w.home / "providers/lists").mkdir(parents=True, exist_ok=True)
  lends = lambda port: (kept / "pc.json").write_text(json.dumps({name: {"url": f"http://127.0.0.1:{port}"} for name in ("ears", "mouth")}))
  lends(w.speech.server_port)
  w.step('set kits.voice.hearing "pc/ears, elevenlabs/scribe-v2"')
  w.step('set kits.voice.speaking "pc/mouth"')
  w.speech.key, key = "out", w.speech.key
  assert not urllib.request.urlopen(f"http://127.0.0.1:{w.port}/wants").read()
  w.speech.key = key
  w.says(COUNT)
  w.sees("Good.", seconds=40)
  w.listens(40)
  assert {"/v1/audio/transcriptions", "/v1/audio/speech"} == set(w.speech.paths) and "voice" not in w.speech.read[0]
  lends((it := socket.create_server(("127.0.0.1", 0))).getsockname()[1])
  w.says("And now?")
  w.sees("pc does not answer", seconds=20)
  w.sees("Fine.", seconds=40)
  assert "/audio/transcriptions" in w.speech.paths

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
  swap, pcm, packets, index = lambda one: bytes(it >> 4 | (it & 15) << 4 for it in one), sound(COUNT) + bytes(64000), [], 0
  for n, at in enumerate(range(0, len(pcm) - 3200, 3200), 1):
    first = struct.unpack_from("<h", pcm, at)[0]
    packed, (_, after) = audioop.lin2adpcm(pcm[at:at + 3200], 2, (first, index))
    packets.append(struct.pack("<IBhH", n, 0, first, index) + swap(packed))
    index = after
  w.speech.texts.append(COUNT)
  told, tone = [], b""
  with connect(f"ws://127.0.0.1:{w.port}/live?client=app&page=1&call=1&epoch=&got=0", additional_headers={"Tailscale-User-Login": ""}) as one:
    for packet in packets: one.send(packet)
    while len(tone) < 24000:
      got = one.recv(timeout=20)
      if isinstance(got, bytes) and got[4] == 1: told.append(json.loads(got[5:])["is_"])
      elif isinstance(got, bytes): tone += audioop.adpcm2lin(swap(got[9:]), 2, struct.unpack_from("<hH", got, 5))[0]
      elif "beat" in got: one.send('{"ack": 0}')
  w.sees("The call goes on in another window", "#now")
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
  w.reads(1, 30)
  w.listens()
  time.sleep(2)
  w.dies()
  w.kill()
  w.line(False)
  w.says("Take the blue one.")
  w.line(True)
  w.reads(2, 40)
  time.sleep(4)
  assert w.read() == ["I count them.", "The shop asks which door you want.", "The shop has it."]
  w.step("holds furb log shop | grep blue")

@story("final and held != said", "False", 'say("Which branch shall go?")', ANSWER.format("old"), 'say("The old branch is deleted for good, yes?")', ANSWER.format("old") + '\nsay("It is gone.")')
def undone(w):
  """What nobody can undo is answered only once he said yes to his own choice, which the voice says back to him"""
  w.step("begin shop")
  w.step('in shop: run gone = choose("Which branch?", {"old": [60, "+ merged"], "new": [55, "+ empty"]}, his="It is gone for good")')
  w.sees("Which branch shall go?", seconds=30)
  w.listens()
  w.says("The old one.")
  w.sees("for good, yes?", seconds=30)
  w.step("holds ! furb log shop | grep -E 'ask[0-9]+ ended'")
  w.reads(1)
  w.sees("Listening", "#state")
  w.says("Yes, that one.")
  w.sees("It is gone.", seconds=30)
  w.step("holds furb log shop | grep -E 'ask[0-9]+ ended.*old'")

@story('  self.held = ""\n', "\n", 'await tune(paused="En pause.")\nawait bash("sleep 5")\nsay("The build is done.")', 'await tune(paused="")\nsay("The build is done, so we go on.")')
def held(w):
  """A pause that he asked for outlives a phone call, which it says in a word, and all else waits until he tells it to go on"""
  w.says("Please pause for a moment.")
  w.sees("The build is done.")
  w.phoned()
  w.reads(1)
  time.sleep(4)
  w.says("Now we can go on.")
  w.reads(2)
  assert w.read() == ["En pause.", "En pause.", "The build is done, so we go on."]
  assert 'voice, paused, he cut you before: "The build is done.' in w.past()

@story('one["id"] == kept', 'one["name"] == "voice"')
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
    for fault in (("", ""), plant)[:2 - touched.ONCE]:
      w, why = Talk(browser, replies, fault), ""
      try:
        w.opens()
        law(w)
      except Exception as x: why = f"{type(x).__name__}: {x}\n{w.tells()}"
      finally: w.end()
      if bool(why) != any(fault): return f"BLIND {name}: it holds with {plant[1]!r} for {plant[0]!r}" if any(fault) else f"RED {name}: {why}"
  return f"holds {name}: {law.__doc__}"

def plays(file, names):
  """Each in a process of its own, three at once: those that fell."""
  with concurrent.futures.ThreadPoolExecutor(3) as pool: return [name for name, code in zip(names, pool.map(lambda name: subprocess.run([sys.executable, "-B", file, name]).returncode, names)) if code]

if __name__ == "__main__":
  if sys.argv[1:]: sys.exit(print(told := play(sys.argv[1])) or told[:5] != "holds")
  fell = plays(__file__, touched.chosen(HERE, {name: (inspect.getsource(law), [plant]) for name, (law, _, plant) in STORIES.items()}))
  tells("voice", STORY.partition(" | ")[2], ", ".join(fell))
  sys.exit(bool(fell))
