#!/usr/bin/env -S uv run -q --script
# /// script
# requires-python = ">=3.13,<3.15"
# dependencies = ["aiohttp", "audioop-lts", "numpy", "onnxruntime", "python-stretch", "segno", "sherpa-onnx", "transformers"]
# ///
"""One more face of furb, between his phone and the session that speaks. agent.py runs it there.

What he says stands in `sound-<n>` from before his phone forgets it until message <n> of him is in the log, so a kill loses no word and says none twice."""
import asyncio, base64, collections, contextlib, difflib, io, itertools, json, os, pathlib, re, secrets, shutil, struct, subprocess, sys, time, types, urllib.request, wave
import aiohttp, audioop, numpy as np, onnxruntime, python_stretch, segno, sherpa_onnx
from aiohttp import web
from transformers import WhisperFeatureExtractor
sys.path.append(os.path.join(os.environ["FURB_ROOT"], "kits/providers"))
import common

HERE, HOME, SESSION = pathlib.Path(__file__).parent, pathlib.Path(os.environ["FURB_HOME"]), os.environ["FURB_SESSION"]
PAGE = (HERE / "page.html").read_text()
KEPT = HOME / "voice"
SOUND, EVENT, BEHIND = 0, 1, 2
MARIE, INWORLD = "mistralai/voxtral-mini-tts-3-1", "inworld/inworld-tts-2-flash"
VOICES = {"Marie": (MARIE, "fr_marie_neutral"), "Marie, happy": (MARIE, "fr_marie_happy"), "Marie, curious": (MARIE, "fr_marie_curious"),
  "Hélène": (INWORLD, "Hélène"), "Camille": (INWORLD, "Camille"), "Chloé": (INWORLD, "Chloe"), "Céleste": (INWORLD, "Celeste")}
MODELS = ["https://github.com/k2-fsa/sherpa-onnx/releases/download/" + one for one in ("asr-models/silero_vad.onnx", "speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx")] + ["https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/f766f81d3cfdf7737ac64aad813d91bbfd56bf93/smart-turn-v3.2-cpu.onnx"]
HOST = "https://openrouter.ai/api/v1"
WANTS = {401: "The voice needs your account of OpenRouter: in furb, type /login openrouter", 402: "OpenRouter holds your credit back for a while, or it is used up: openrouter.ai/settings/credits"}
QUIET = 0.8  # ends a piece
WAIT = 8  # so long he waits before a sound says that somebody works
AWAY = 600  # so long with no word of his, and what the others told is news
OPEN = re.compile(r"(\.\.\.|…|,|\b(euh|hum|et|mais|que|qui|de|du|des|le|la|les|un|une|donc|alors|pour|si|ou|parce|a|en|dans|avec|je|tu|il|ce|mon|ma|um|uh|and|but|the|an|to|of|so|because|or|if|with|my)\W*)$", re.I)
UNDONE = re.compile(r"undo|for good|delet|remov|irrevers|\bpay|supprim|effac|définiti", re.I)
NODS = set("oui ouais ok okay d accord voila mm mmh mhm ah bon tres bien super parfait exact yes yeah yep right sure good of course".split())
clock = time.monotonic
words = lambda text: re.findall(r"\w+", text.lower().replace("è", "e").replace("à", "a"))
floats = lambda pcm: np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
swap = lambda packed: bytes(one >> 4 | (one & 15) << 4 for one in packed)

def fetch(url):
  path = pathlib.Path.home() / ".cache/furb-voice" / url.rpartition("/")[2]
  if not path.exists():
    path.parent.mkdir(parents=True, exist_ok=True)
    os.replace(urllib.request.urlretrieve(url, f"{path}.part")[0], path)
  return str(path)

class Kept(dict):
  """Plain values that outlive this process."""
  def __init__(self): super().__init__(json.loads((KEPT / "kept").read_text()) if (KEPT / "kept").exists() else {})
  def __setitem__(self, name, value):
    super().__setitem__(name, value)
    (KEPT / "part").write_text(json.dumps(self))
    os.replace(KEPT / "part", KEPT / "kept")

class Ears:
  """What hears him on this machine: where speech is, whether he finished, and whose voice it is."""
  def __init__(self):
    vad, who, turn = map(fetch, MODELS)
    how = sherpa_onnx.VadModelConfig(sample_rate=16000)
    how.silero_vad.model, how.silero_vad.min_silence_duration, how.silero_vad.min_speech_duration, how.silero_vad.max_speech_duration = vad, QUIET, 0.16, 30
    self.vad = sherpa_onnx.VoiceActivityDetector(how, buffer_size_in_seconds=60)
    self.who = sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=who))
    self.turn, self.bands = onnxruntime.InferenceSession(turn), WhisperFeatureExtractor(chunk_length=8)
  def ended(self, sound):
    """How likely he finished, by a sound that ends 0.2 s after his last word."""
    got = self.bands(sound[-128000:], sampling_rate=16000, return_tensors="np", padding="max_length", max_length=128000, truncation=True, do_normalize=True)
    return self.turn.run(None, {"input_features": got.input_features.astype(np.float32)})[0].item()
  def voice(self, sound):
    one = self.who.create_stream()
    one.accept_waveform(16000, sound)
    one.input_finished()
    got = np.array(self.who.compute(one))
    return got / np.linalg.norm(got)

class Furb:
  """The link to the daemon. After a loss each line that had no answer is said again, and counts once."""
  def __init__(self, told): self.told, self.waits, self.out, self.on = told, {}, None, False
  def say(self, do, key="", **more):
    key = key or secrets.token_hex(8)
    line = json.dumps({"key": key, "in": SESSION, "do": do, **more}).encode() + b"\n"
    self.waits[key] = line, asyncio.get_running_loop().create_future()
    if self.on: self.out.write(line)
    return self.waits[key][1]
  async def run(self):
    while True:
      with contextlib.suppress(OSError):
        link = await asyncio.create_subprocess_exec(os.environ["FURB"], "link", cwd=HOME, stdin=-1, stdout=-1, stderr=-3, limit=1 << 26)
        self.out, self.on = link.stdin, True
        for line, _ in self.waits.values(): self.out.write(line)
        self.told("linked", None)
        async for row in link.stdout:
          if row[-1:] != b"\n": break  # furb died in it
          [(kind, what)] = json.loads(row).items()
          if kind not in ("kept", "given", "refused"): self.told(kind, what)
          elif (one := self.waits.pop(what["key"], None)) and not one[1].done():
            if kind == "refused": one[1].set_exception(ValueError(what["why"]))
            else: one[1].set_result(what.get("value", what.get("row")))
      self.on = False
      await asyncio.sleep(0.5)

class Phone:
  """What goes to the phone stands here until the phone has it, over each loss of its line."""
  def __init__(self, heard):
    self.heard, self.epoch, self.socket, self.line, self.page, self.raw, self.seen, self.calm = heard, secrets.token_hex(4), None, None, "", False, 0, 0
    self.out, self.last, self.sent, self.index, self.wake = collections.deque(), 0, 0, 0, asyncio.Event()
  def put(self, kind, payload, row=0):
    self.last += 1
    self.out.append((self.last, kind, payload, row))
    self.wake.set()
  def tell(self, is_, row=0, **more):
    with (KEPT / "moments.jsonl").open("a") as file: file.write(json.dumps([time.time(), is_]) + "\n")  # his waits, without words
    self.put(EVENT, json.dumps({"is_": is_, **more}).encode(), row)
  def has(self, number):
    while self.out and self.out[0][0] <= number:
      if row := self.out.popleft()[3]: self.heard(row)
    self.wake.set()
  def hush(self): self.out = collections.deque(one for one in self.out if one[1] == EVENT or one[0] <= self.sent)
  async def now(self, is_, **more):
    """What is true for this moment alone, and needs no number."""
    with contextlib.suppress(ConnectionError, RuntimeError):
      if self.socket: await self.socket.send_json({"is_": is_, **more})
  async def pump(self):
    while True:
      await self.wake.wait()
      self.wake.clear()
      flying = sum(len(one[2]) for one in self.out if one[0] <= self.sent)
      for number, kind, payload, _ in [one for one in self.out if one[0] > self.sent]:
        if not self.socket or flying > 144000: break  # 3 s: more on its way would hold up a cut on a slow network
        self.sent, flying = number, flying + len(payload)
        if kind == SOUND and not self.raw:
          first = struct.unpack_from("<h", payload)[0]
          packed, (_, index) = audioop.lin2adpcm(payload, 2, (first, self.index))
          payload, self.index = struct.pack("<hH", first, self.index) + swap(packed), index
        with contextlib.suppress(ConnectionError, RuntimeError): await self.socket.send_bytes(struct.pack("<IB", number, kind) + payload)

async def comes(got):
  while part := await asyncio.to_thread(got.read1, 1 << 16): yield part

class Refused(Exception): """For good, such as a model that is gone: sent again, it only holds back what follows."""
class Speech:
  """His lent model, else a paid one at a host that keeps nothing."""
  def __init__(self, talk): self.talk, self.http, self.paid, self.mute = talk, aiohttp.ClientSession(), KEPT / "paid.jsonl", {}
  def lent(self, names):
    for name in filter(None, map(str.strip, names.split(","))):
      at, _, model = name.partition("/")
      url = common.listed(at).get(model, {}).get("url")
      if url and clock() >= self.mute.get(at, 0): yield at, model, url
  @contextlib.asynccontextmanager
  async def his(self, names, path, **body):
    for at, model, url in self.lent(names):
      answer = common.opened(url + "/v1" + path, {**body, "model": model}, {}, 5)
      try: got = await asyncio.to_thread(answer.__enter__)
      except OSError:
        if at not in self.mute: self.talk.phone.tell("error", text=f"{at} does not answer: OpenRouter takes over, which costs")
        self.mute[at] = clock() + 30
        continue
      self.mute.pop(at, None)
      try: yield got
      finally: answer.__exit__(None, None, None)
      return
    yield None
  def head(self):
    place = next((one.get("key") for one in self.talk.settings.get("kits.providers.accounts") or [] if one.get("of", one["name"]) == "openrouter"), None) or {"env": "OPENROUTER_API_KEY"}
    key = os.environ.get(place["env"], "") if "env" in place else subprocess.run(["cat", os.path.expanduser(place["file"])] if "file" in place else ["security", "find-generic-password", "-w", "-s", place["keychain"]], capture_output=True, text=True).stdout
    return {"Authorization": f"Bearer {key.strip()}"}
  def ask(self, path, **body): return self.http.post(HOST + path, json={**body, "provider": {"data_collection": "deny"}}, headers=self.head(), timeout=aiohttp.ClientTimeout(total=90))
  def pays(self, model, usd):
    with self.paid.open("a") as file: file.write(json.dumps({"at": time.time(), "model": model, "usd": usd}) + "\n")
  def sum(self): return sum(json.loads(row)["usd"] or 0 for row in self.paid.read_text().splitlines()) if self.paid.exists() else 0
  async def wants(self, _):
    if all(any(self.lent(self.talk.settings["kits.voice." + way])) for way in ("hearing", "speaking")): return web.Response()
    with contextlib.suppress(aiohttp.ClientError, OSError, KeyError, ValueError):
      async with self.http.get(HOST + "/credits", headers=self.head(), timeout=aiohttp.ClientTimeout(total=5)) as got:
        code = got.status
        if code == 200: code = 402 * ((has := (await got.json())["data"])["total_usage"] >= has["total_credits"])
        return web.Response(text=WANTS.get(code, ""))
    return web.Response()
  async def surely(self, work):
    """Until it works, more and more rarely. He is told when it fails twice."""
    for n in itertools.count(1):
      try: return await work()
      except (aiohttp.ClientError, OSError, TimeoutError) as no:
        print(f"speech: {type(no).__name__} {getattr(no, 'status', '')}", flush=True)  # never its repr, which holds the key
        if n == 2: self.talk.phone.tell("error", text=f"{WANTS.get(getattr(no, 'status', 0)) or f'The models of speech do not answer: {no}'}. Nothing is lost: it is tried again.")
        await asyncio.sleep(min(2 ** n, 60))
  async def takes(self, what, request, *also):
    got = await request
    if got.status in (400, 404, 413, 422, *also): raise Refused(f"{what}: {got.status} {(await got.text())[:200]}")
    got.raise_for_status()
    return got
  async def writes(self, pcm):
    with wave.open(out := io.BytesIO(), "wb") as file:
      file.setparams((1, 2, 16000, 0, "NONE", None))
      file.writeframes(pcm)
    names = self.talk.settings["kits.voice.hearing"]
    async def work():
      body = {"input_audio": {"data": base64.b64encode(out.getvalue()).decode(), "format": "wav"}, "prompt": "\n".join(self.talk.said) or "furb", "keyterms": [one for one in self.talk.others if len(one) < 30][:100]}
      async with self.his(names, "/audio/transcriptions", **body) as own:
        if own: told = json.loads(await asyncio.to_thread(own.read))
        else:
          model = names.split(",")[-1].strip()
          async with await self.takes("the model that hears", self.ask("/audio/transcriptions", model=model, **body)) as got: told = await got.json()
          self.pays(model, (told.get("usage") or {}).get("cost"))
      return re.sub(r"\([^)]*\)|\[[^]]*\]", " ", told["text"]).strip()
    return await self.surely(work)
  async def reads(self, text, name, pace=1):
    """The sound of a text, as (samples, rate) while it comes. A pace needs the whole of it."""
    model, voice = VOICES.get(name) or VOICES["Marie"]
    body = {"input": text, "response_format": "pcm"}
    async with self.his(self.talk.settings["kits.voice.speaking"], "/audio/speech", **body) as own, contextlib.nullcontext(own) if own else await self.surely(lambda: self.takes("The voice cannot speak", self.ask("/audio/speech", model=model, voice=voice, **body), 403)) as got:
      if not own: self.talk.begins(self.price(model, got.headers.get("X-Generation-Id")))
      rate, held = int((re.search(r"rate=(\d+)", got.headers.get("Content-Type", "")) or [0, 24000])[1]), b""
      async for part in comes(own) if own else got.content.iter_any():
        held += part
        while pace == 1 and len(held) >= rate // 5 * 2: part, held = held[:rate // 5 * 2], held[rate // 5 * 2:]; yield part, rate
      if pace != 1 and held:
        slow = python_stretch.Signalsmith.Stretch()
        slow.preset(1, rate)
        slow.timeFactor = pace
        held = (slow.process(floats(held[:len(held) & ~1])[None])[0].clip(-1, 1) * 32767).astype(np.int16).tobytes()
      for at in range(0, len(held) & ~3, rate // 5 * 2): yield held[at:at + rate // 5 * 2], rate
  async def price(self, model, id):
    """The price of a sound stands there only some seconds after it."""
    usd = None
    for _ in range(30 * bool(id)):
      with contextlib.suppress(aiohttp.ClientError, KeyError, ValueError):
        async with self.http.get(HOST + "/generation", params={"id": id}, headers=self.head()) as got: usd = (await got.json())["data"]["total_cost"]
        break
      await asyncio.sleep(20)
    self.pays(model, usd)

class Talk:
  """His sound becomes messages, and what the session says becomes sound."""
  def __init__(self):
    self.kept, self.phone, self.ears, self.furb, self.speech = Kept(), Phone(self.heard), Ears(), Furb(self.told), Speech(self)
    self.settings, self.states, self.others, self.said = {}, {SESSION: {"runs": [], "cost": 0}}, {}, collections.deque(maxlen=12)
    self.held, self.passed = "", self.kept.setdefault("passed", {})  # the pause heard, and per question: row, whether final, what he must say yes to
    self.pieces, self.sounds, self.speaks, self.amid, self.behind, self.hurry = [], *[False] * 5
    self.owed, self.queue, self.aside, self.missed, self.mouth, self.row = {}, [], set(), [], None, 0  # unheard, by row
    self.fed = self.broke = self.ended = self.calm = self.last = self.first = self.until = self.sung = self.spoke = self.asked = self.back = 0
    self.kept.setdefault("news", time.time())  # up to when he knows what the others told
    self.text, self.whole, self.echo, self.begun = "", 1, [], (0, 0)  # what sounds now, its seconds, the words that sounded as he began to speak, and the letters that an earlier call left of a row
    self.seen, self.sound, self.base = self.kept.get("told"), bytearray(), 0
    self.n = max([int(one.name[6:]) for one in KEPT.glob("sound-*")], default=1)
    self.file = open(KEPT / f"sound-{self.n}", "ab+", 0)

  def hears(self, pcm):
    self.sound, self.fed, vad = self.sound + pcm, clock(), self.ears.vad
    vad.accept_waveform(floats(pcm))
    sounds = vad.is_speech_detected()
    loud = sounds and abs(floats(self.sound[-9600:])).max() > (self.kept.get("mine") or {"peak": 0})["peak"] / 4  # his softest words have 0.28 of it, a car 0.06
    if not self.hears_him: self.broke = clock()
    if not self.sounds and (sounds or not vad.empty()):
      sounded, near = self.sounded() if self.broke < self.until + 1 else ("", "")
      self.echo = [] if "?" in sounded else words(near)
      self.amid = bool(self.echo) and self.first + 1 < self.broke < self.until - 1
    if loud and not self.speaks: self.phone.tell("hears")
    while not vad.empty():
      start, end = max(vad.front.start - 4800, self.base), vad.front.start + len(vad.front.samples) + 3200
      vad.pop()
      self.ended = clock()
      self.pieces.append(types.SimpleNamespace(start=start, end=end, amid=self.amid, echo=self.echo, text=None, sure=0))
      self.phone.tell("writes")
      self.begins(self.writes(self.pieces[-1]))
    self.speaks, self.sounds = sounds and (self.speaks or loud), sounds

  @property
  def paused(self): return self.settings.get("kits.voice.paused", "")

  @property
  def hears_him(self): return self.speaks or any(one.text is None for one in self.pieces)

  async def writes(self, piece):
    """A nod, a noise or somebody beside him lets the voice go on."""
    cut = lambda start: bytes(self.sound[2 * (start - self.base):2 * (piece.end - self.base)])
    pcm, turn = cut(piece.start), floats(cut(self.pieces[0].start))
    try: text, piece.sure, voice = await asyncio.gather(self.speech.writes(pcm), asyncio.to_thread(self.ears.ended, turn), asyncio.to_thread(self.ears.voice, floats(pcm)))
    except Exception as no:
      self.phone.tell("error", text=f"Not written down, say it again: {no if isinstance(no, Refused) else type(no).__name__}")
      text, voice = "", None  # goes as noise
    other = voice is not None and self.other(floats(pcm), voice)
    said = words(text)
    nod = not (left := self.meant(text)) or piece.amid and NODS >= left
    run = difflib.SequenceMatcher(None, said, piece.echo, False).find_longest_match().size
    echo = run > 2 and run > 0.7 * len(said)  # the voice itself, which a loudspeaker brings back. One or two words of it can be his answer
    if nod or echo or other and not self.kept.get("all"):
      self.pieces.remove(piece)
      if said and not (nod and left): self.phone.tell("beside", text=text)
      if not self.hears_him:
        self.phone.tell("goes")
        if self.until > self.broke: self.until += clock() - self.broke
      return
    self.hush()
    piece.text = text
    self.phone.tell("words", text=text)
    if self.speaks: self.phone.tell("hears")

  def meant(self, text): return {*words(text)} - {*words(self.settings["kits.voice.ignored"])}

  def other(self, sound, voice):
    """Whether somebody beside him said it: far from his voice and faint. His long and loud pieces teach his voice, and some that are far teach it anew."""
    mine, peak = self.kept.get("mine") or {"voice": [0] * 256, "count": 0, "peak": 0}, float(abs(sound).max())
    old, count, faint = np.array(mine["voice"]), mine["count"], peak < mine["peak"] / 2
    far = count >= 3 and voice @ old / np.linalg.norm(old) < 0.25  # two people came to 0.31 at most, one to 0.33 at least
    if len(sound) > 32000 and not faint:
      share = 1 / (count + 1)
      self.kept["mine"] = {**mine, "count": count - 1} if far else {"voice": [*(old + (voice - old) * share)], "count": min(count + 1, 20), "peak": mine["peak"] + (peak - mine["peak"]) * share}
    return far and faint

  async def turns(self):
    """A quiet ends his turn and sends it, and only then its sound goes."""
    while True:
      await asyncio.sleep(0.05)
      if self.sounds and clock() - self.fed > 1:
        if self.phone.seen > self.fed + 1 or clock() - self.fed > 60: self.hears(bytes(32000))
        else: await self.phone.now("beat")
      if self.hears_him or self.sounds or self.behind and clock() - self.fed < 3: continue
      if not self.pieces:
        if len(self.sound) > 2_000_000: self.drop(self.base + len(self.sound) // 2 - 16000)
        continue
      last = self.pieces[-1]
      quiet = 3.5 if OPEN.search(last.text) or last.sure < 0.5 else QUIET
      self.calm = self.ended + (1.4 if last.sure > 0.97 else 2.2) - QUIET
      if clock() - self.ended < quiet - QUIET and not self.hurry: continue
      if self.phone.socket and self.phone.seen < self.ended + quiet - QUIET - 0.2:  # more of him can be on its way over a slow network, and stands before the answer
        await self.phone.now("beat")
        continue
      text, about = " ".join(one.text for one in self.pieces), "voice" + ", paused" * bool(self.paused) + f', he cut you before: "{" ".join(self.missed)}"' * bool(self.missed)
      self.pieces, self.missed, self.hurry = [], [], False
      self.back, self.asked, self.last = self.back or clock() - self.last > AWAY, True, clock()
      self.phone.tell("sent" if self.furb.on else "waits", text=text)
      await self.furb.say("say", f"voice-{self.n}", text=text, about=about)
      self.drop(last.end)

  def drop(self, end):
    rest = self.sound[2 * (end - self.base):]
    (KEPT / "part").write_bytes(rest)
    os.replace(KEPT / "part", KEPT / f"sound-{self.n + 1}")
    os.unlink(self.file.name)
    self.n, self.sound, self.base, self.file = self.n + 1, rest, end, open(KEPT / f"sound-{self.n + 1}", "ab", 0)

  def begins(self, work):
    """A task that nobody awaits: he hears that it failed."""
    def ends(task):
      if not task.cancelled() and (no := task.exception()):
        self.phone.tell("error", text=f"The voice failed: {type(no).__name__}")
        task.result()
    task = asyncio.create_task(work)
    task.add_done_callback(ends)
    return task

  def told(self, kind, what):
    if kind == "linked":
      self.furb.say("open", after=self.seen, most=1)
      self.begins(self.asks())
    if kind == "settings":
      first, self.settings = not self.settings, {one["key"]: one["value"] for one in what["keys"]}
      if first:  # kept sound waits for them
        self.file.seek(0)
        while part := self.file.read(3200): self.hears(part)
    if kind == "state":
      self.states[what["id"]] = what
      if what["id"] == SESSION and what["read"] >= self.spoke and not any(one["name"][:5] == "reply" for one in what["runs"]): self.asked = False  # a message can end with no word to him
    if kind == "sessions":
      self.others |= {one[by]: one for one in what for by in ("id", "name")}
      for one in what:
        if one["id"] != SESSION and one["said"] and one["said"]["who"][0] == "@" and one["said"]["at"] > self.kept["news"]: self.kept["news"] = one["said"]["at"]  # typed there: seen
        if one.get("question") and one["id"] != SESSION: self.furb.say("open", most=1, **{"in": one["id"]})
    for row in what["rows"] if kind == "rows" and what["in"] == SESSION else ():
      if row["row"] <= (self.seen or 0): continue
      self.seen = row["row"]
      if row["did"] == "said" and row["who"][0] == "@": self.spoke, self.asked, self.last = row["row"], True, clock()
      if row["did"] == "call" and row["kind"] == "say" and row["words"][0][:1] in ("", "@"):
        if row["words"][1][:7] == "answer ": self.begins(self.answers(row["row"], *row["words"][1:]))
        else: self.says(row["row"], row["by"], row["words"][2])

  async def asks(self):
    for one in ("sessions", "settings"): self.told(one, await self.furb.say(one))

  def says(self, n, by, text):
    """A reply begun before his last words waits for the answer to them."""
    if 0 < int((re.fullmatch(r"reply(\d+)", by) or [0, 0])[1]) < self.spoke: self.aside.add(n)
    else: self.asked = False
    self.owed[n] = text
    self.queue.append(n)
    self.said.append(text[:300])
    self.phone.tell("furb", n=n, text=text)

  def passes(self):
    """What other sessions ask him goes to the one that speaks. The key holds each question to once, also after a kill."""
    for id, one in self.states.items():
      while id != SESSION and one["asks"]:
        ask = one["asks"].pop()
        text = f"""It asks him: {ask["text"]}\nHe sees no screen. Read it to him in a say() of its own, with who asks and what he can choose, and again when he spoke over it. Once he answered, say(json.dumps(value), about="answer {id} {ask["name"]}") gives it there, and he does not hear that. The value is one for {json.dumps(ask["form"])[:2000]}"""
        self.passed.setdefault(f"answer {id} {ask['name']}", [self.seen or 0, bool(ask["form"].get("final") or UNDONE.search(ask["text"])), None])
        self.furb.say("run", f"asked-{id}-{ask['name']}", code=f"tell({one['name']!r}, {text!r}, 'reply')\n")

  def brings(self):
    """After a time away he hears first what the others told people meanwhile."""
    since = self.kept["news"]
    new = [f"{one['name']} {one['does']}: {one['why'] if one['does'] == 'halted' else one['said']['text']}" for id, one in self.others.items() if id == one["id"] != SESSION and one["said"] and not one.get("question")
      and (one["said"]["at"] > since and one["said"]["who"][0] != "@" or one["does"] == "halted" and one["since"] > since)]
    if new and time.time() - since > AWAY and (self.back or clock() - self.last > AWAY):
      self.back, self.kept["news"] = 0, time.time()
      text = f"He was away. Since {time.strftime('%H:%M', time.localtime(since))} the others told people:\n" + "\n".join(new) + "\nTell him in one short say() what ended, broke or needs him, what weighs most first. What he knows from you stays unsaid."
      self.furb.say("run", f"news-{since}", code=f"tell('news', {text!r}, 'reply')\n")

  async def answers(self, n, about, said):
    """Only what he said after a question answers it, and what nobody can undo he says twice."""
    try:
      row, final, held = self.passed.get(about) or (1 << 60, None, None)
      if self.spoke <= row: raise ValueError("he said nothing since it came")
      if final and held != said:
        self.passed[about] = self.seen, final, said
        raise ValueError("nobody can undo this. Say his choice back to him, and give it again once he said yes to that")
      _, id, name = about.split()
      await self.furb.say("answer", f"voice-{n}-{name}", name=name, value=json.loads(said), **{"in": id})
    except ValueError as no: self.furb.say("run", f"voice-{n}-no", code=f"tell('voice server', {f'His answer did not go: {no}'!r}, 'reply')\n")

  def heard(self, n):
    self.owed.pop(n, None)
    self.kept["told"] = min(self.owed, default=self.seen + 1) - 1

  def left(self, wait):
    """The letters that sound now which he has not heard."""
    return round(len(self.text) * min(1, (self.whole - self.sung + max(wait, 0)) / (self.whole or 1)))

  def sounded(self):
    """What he heard as he began to speak, and the end of that."""
    at = len(self.text) - self.left(self.until - self.broke)
    end = re.compile(r"[.!?…]|$").search(self.text, at).end()
    return self.text[:end], self.text[max(at - 60, 0):end]

  def rest(self, n):
    """All of an answer, or what follows the phrase where it broke off."""
    text, (row, left) = self.owed[n], self.begun
    at = len(text) - left
    if n != row or at <= 0: return text
    if left < min(30, len(text) / 4): return ""
    phrases = [one.end() for one in re.finditer(r"[.!?…,;:]\s+", text[:at + 1])]
    return text[phrases[-1] if phrases and at - phrases[-1] < 90 else text.rfind(" ", 0, max(at - 30, 0)) + 1:]

  def hush(self):
    """His words end the voice. What he did not hear goes to the session."""
    left, text, self.text = self.left(self.until - self.broke), self.text, ""
    if self.mouth: self.mouth.cancel()
    self.owed.pop(self.row, None)
    self.missed += [text[text.rfind(" ", 0, len(text) - left + 1) + 1:]] * (left > min(30, len(text) / 4)) + [*self.owed.values()]
    self.owed, self.queue, self.until = {}, [], 0
    self.phone.hush()
    self.phone.tell("cut", n=self.row, left=left)
    self.heard(0)

  async def speak(self):
    while True:
      await asyncio.sleep(0.05)
      self.held = self.held and self.paused
      word = "" if self.held else self.paused
      if self.hears_him or self.pieces or not (word or self.queue and not self.paused) or not self.phone.socket or clock() < max(self.phone.calm, self.calm): continue
      n = 0 if word else min(self.queue, key=lambda n: (n in self.aside, n))
      if n in self.aside and self.asked and clock() < self.last + 10: continue
      if n: self.queue.remove(n)
      self.text = word or self.rest(n)
      if not self.text:
        self.heard(n)
        continue
      self.held, self.row, self.sung, self.whole, self.mouth = self.paused, n, 0, 1, asyncio.create_task(self.utter())
      await asyncio.wait([self.mouth])
      if not self.mouth.cancelled() and self.mouth.exception(): self.phone.tell("error", text=str(self.mouth.exception()))
      if n in self.owed and n not in self.queue: self.phone.tell("rests", n)
      self.mouth = None

  async def utter(self):
    pace = min(max(self.settings["kits.voice.pace"], 0.6), 2)
    async for pcm, rate in self.speech.reads(re.sub(r"[`*_#]", "", self.text), self.settings["kits.voice.voice"], pace):
      if not self.sung:
        self.first = clock()
        self.phone.tell("item", rate=rate)
      self.sung, self.until = self.sung + len(pcm) / 2 / rate, max(self.until, clock()) + len(pcm) / 2 / rate
      self.whole = max(self.sung, len(self.text) / 14 / pace)  # by its letters while a part of it has no sound yet
      self.phone.put(SOUND, pcm)
    self.whole = self.sung
    while self.until > clock() or self.hears_him: await asyncio.sleep(0.05)

  def works(self):
    """Who works on what he waits for, and since when. What waits for a person is no work."""
    for one in self.states[SESSION]["runs"]:
      if one["name"][:5] == "reply": yield "furb", one["since"]
      elif one["by"] and one.get("to", "")[:1] != "@" and self.others.get(one.get("to"), {"does": "works"})["does"] in ("works", "waits"): yield self.others.get(one.get("to"), {"name": "furb"})["name"], one["since"]

  async def pulse(self):
    """Each second how it stands, and a soft sound when he waits long."""
    life, was, sign = None, 0, WAIT
    for n in itertools.count():
      await asyncio.sleep(1)
      phone, now, works = self.phone, time.time(), [*self.works()]
      if clock() - phone.seen > 12: phone.socket = None
      if n % 3 == 0 or self.mouth: await phone.now("beat")
      names = [*dict.fromkeys(who for who, _ in works)]
      why = f"{len(names)} agents are at work" if names[2:] else f"{' and '.join(names)} {'are' if names[1:] else 'is'} at work" if names else None
      new = {"down": None if self.furb.on else "it does not answer", "works": bool(works), "owes": bool(works and self.asked), "waits": int(not self.furb.on and bool(self.sound)), "why": self.paused or why, "long": f"{long // 60:.0f} min so far. " if (long := max((now - since for _, since in works), default=0)) > 60 else None, "voice": self.settings.get("kits.voice.voice"), "cost": round(self.speech.sum() + self.states[SESSION]["cost"], 2)}
      if new != life or n % 10 == 0: await phone.now("life", **new)
      life = new
      if self.speaks or self.paused or not phone.socket: continue
      if not self.pieces:
        self.passes()
        if not (self.asked or self.queue or self.mouth): self.brings()
      at = self.ended if self.pieces else self.last if self.asked else clock()
      long = max(clock() - at, *(now - since for who, since in works if who != "furb"), 0)
      if long < was: sign = max(WAIT, 2.5 * long)
      was = long
      if long > sign and not self.mouth and self.furb.on:
        sign = 2.5 * long
        await phone.now("late")

  async def taps(self, event):
    if "voice" in event: await self.furb.say("set", name="kits.voice.voice", value=event["voice"], place="person")
    if "stop" in event:
      self.broke = clock()
      self.hush()
      self.phone.tell("goes")
    if "all" in event: self.kept["all"] = event["all"]
    if "mine" in event:
      if self.meant(event["mine"]): self.kept["mine"] = None
      self.hurry = True
      self.pieces.append(types.SimpleNamespace(start=self.base, end=self.base, text=event["mine"], sure=1))
    self.hurry |= "done" in event and bool(self.pieces or self.speaks)

  async def live(self, request):
    """The line to a phone, which the page and the iPhone app speak.

    ?client names the phone for good, page this window of it. With call=1 it takes the call, with the epoch and got of its last line, but none that another window holds with an epoch, or from this machine. With raw=1 sound is plain 16 bits, else IMA ADPCM, low half first, behind its first sample and its index.
    A packet, both ways: its number (uint32), its kind (a byte) and its bytes. 0 is sound, 16 kHz from the phone and at the rate of the last `item` to it, 1 an event in JSON, 2 sound with more behind it. Each side keeps a packet until {"ack": number}, and says it again on the next line. The numbers to the phone begin anew with each epoch.
    To the phone, for this moment: ready (epoch, got, voices, all), life, late, beat. As events: hears, goes (it was no word), writes, words, sent, waits, beside, furb (n, text), item (rate), rests, cut (n, left: so many letters were not heard), error.
    From the phone: {"ack": n, "left": seconds that wait to sound}, and the events voice, stop, done, mine (the text of a beside), all. The code 4000 says that another window took the call."""
    socket, given, phone, got = web.WebSocketResponse(max_msg_size=1 << 20), request.query, self.phone, "got " + request.query["client"]
    await socket.prepare(request)
    await socket.send_json({"is_": "ready", "epoch": phone.epoch, "got": self.kept.get(got, 0), "voices": [*VOICES], "all": bool(self.kept.get("all"))})
    if "call" in given and phone.socket and given["page"] != phone.page and (given["epoch"] or "Tailscale-User-Login" not in request.headers):
      await socket.close(code=4000)
      return socket
    if "call" in given:
      if phone.socket: asyncio.create_task(phone.socket.close(code=1000 if phone.page == given["page"] else 4000))
      if given["epoch"] == phone.epoch: phone.has(int(given["got"]))
      else:
        if self.mouth: self.mouth.cancel()
        phone.out.clear()
        row, unheard, unsent = self.kept.get("begun") or (0, 0, 0)
        self.begun = row, unsent if given["epoch"] else unheard  # a phone in a call all along keeps its sound
        self.queue, self.text, self.until = [*self.owed], "", 0
        self.held = ""
        for n, text in self.owed.items(): phone.tell("furb", n=n, text=text)
      phone.line, phone.socket, phone.seen, phone.page, phone.raw, phone.calm = socket, socket, clock(), given["page"], "raw" in given, clock() + 1
      phone.sent = int(given["got"]) if given["epoch"] == phone.epoch else 0
    with contextlib.suppress(ConnectionError):
      async for message in socket:
        if phone.line is socket:
          phone.socket, phone.seen = socket, clock()
          phone.wake.set()
        if message.type == aiohttp.WSMsgType.TEXT:
          said = json.loads(message.data)
          if phone.line is not socket: continue
          phone.has(said["ack"])
          if "left" in said and self.mouth and not self.hears_him:
            unsent = sum(len(one[2]) / 48000 for one in phone.out if one[1] == SOUND)
            self.until = clock() + said["left"] + unsent
            if self.row: self.kept["begun"] = self.row, self.left(said["left"] + unsent), self.left(unsent)
        elif message.type == aiohttp.WSMsgType.BINARY:
          number, kind = struct.unpack_from("<IB", message.data)
          data = message.data[5:]
          if number > self.kept.get(got, 0):
            if kind == EVENT: await self.taps(json.loads(data))
            else:
              pcm = data if "raw" in given else audioop.adpcm2lin(swap(data[4:]), 2, struct.unpack_from("<hH", data))[0]
              self.file.write(pcm)
              self.behind = kind == BEHIND
              self.hears(pcm)
            self.kept[got] = number
          await socket.send_json({"ack": self.kept.get(got, 0)})
    if phone.line is socket: phone.socket = None
    return socket

class Site:
  """The page: on this machine, and by Tailscale to the phones of the one whose machine this is."""
  def __init__(self, talk): self.talk, self.name, self.owner = talk, "", ""
  async def serve(self):
    while "kits.voice.port" not in self.talk.settings: await asyncio.sleep(0.05)
    app = web.Application(middlewares=[self.guard])
    app.add_routes([web.get("/", self.page), web.get("/live", self.talk.live), web.get("/wants", self.talk.speech.wants)])
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    while True:
      port = int(self.talk.settings["kits.voice.port"])
      with contextlib.suppress(OSError):
        await web.TCPSite(runner, "127.0.0.1", port, shutdown_timeout=0.5).start()
        break
      (KEPT / "open").write_text(f"Another program holds port {port} of this machine: `lsof -i :{port}` names it. End it, or change kits.voice.port in /settings: the page then opens by itself.")
      await asyncio.sleep(2)
    self.newer = self.talk.begins(newer(self.talk))
    local, program = f"http://127.0.0.1:{port}", shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    while True:
      why = "install Tailscale on it and on your phone"
      if os.path.exists(program):
        asked = await asyncio.create_subprocess_exec(program, "status", "--json", stdout=-1, stderr=-2)
        why = (await asked.communicate())[0].decode()
        with contextlib.suppress(ValueError, KeyError):
          state = json.loads(why)
          self.name, self.owner = state["Self"]["DNSName"].rstrip("."), state["User"][str(state["Self"]["UserID"])]["LoginName"]
          subprocess.run(["pkill", "-f", f"serve --https={port} {local}"])  # a signal to tailscale's shell on a Mac leaves it alive
          serving = await asyncio.create_subprocess_exec(program, "serve", f"--https={port}", local, stdin=subprocess.DEVNULL, stdout=-1, stderr=-2)
          url = f"https://{self.name}:{port}"
          (KEPT / "open").write_text(f"Open {url} on your phone, signed in to Tailscale as {self.owner}. On this machine: {local}\n\n{code(url)}")
          why = (await serving.communicate())[0].decode()
      (KEPT / "open").write_text(f"The page stands on this machine alone, at {local}. To reach it from your phone: {why[-300:]}")
      await asyncio.sleep(10)
  @web.middleware
  async def guard(self, request, handler):
    """Who opens the page speaks as the person of this machine, so no other login of the network and no page of another site may."""
    head = request.headers
    host, login = head.get("X-Forwarded-Host", request.host), head.get("Tailscale-User-Login")
    if host.partition(":")[0] not in ("127.0.0.1", "localhost", self.name) or head.get("Origin", "//" + host).partition("//")[2] != host or ("X-Forwarded-For" in head or login) and login != (self.owner or None):
      raise web.HTTPForbidden(text="Only the page of this server may talk here, for the owner of this machine.")
    return await handler(request)
  async def page(self, _): return web.Response(text=PAGE.replace("{{voices}}", "".join(f"<option>{one}</option>" for one in VOICES)), content_type="text/html", headers={"Cache-Control": "no-store"})

def code(url):
  rows = [[1 - bit for bit in row] for row in segno.make(url, error="l").matrix_iter(border=2)]
  return "\n".join("".join(" ▀▄█"[high + 2 * low] for high, low in zip(*two)) for two in itertools.zip_longest(rows[::2], rows[1::2], fillvalue=[0] * len(rows)))

async def newer(talk):
  """A new text or port counts once no phone is there: the agent begins the server again. What is new stands in the kit."""
  kit = HOME / "kits/voice"
  texts = lambda at: [talk.settings["kits.voice.port"], *((at / one).read_bytes() for one in ("voice.py", "page.html"))]
  old = texts(HERE)
  while texts(kit if (kit / "page.html").exists() else HERE) == old or talk.phone.socket or talk.pieces: await asyncio.sleep(2)
  os._exit(0)

async def main():
  KEPT.mkdir(parents=True, exist_ok=True)
  (KEPT / "open").unlink(missing_ok=True)
  talk = Talk()
  await asyncio.gather(talk.furb.run(), talk.turns(), talk.speak(), talk.pulse(), talk.phone.pump(), Site(talk).serve())

asyncio.run(main())
