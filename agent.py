"""voice: lets a person talk aloud with this session from his phone."""
COMMANDS = {"voice": "Talk with it from a phone. The camera of the phone opens the page by a code"}
FIRST = {"voice_mode": lambda: voice_words()}
HERE = "voice_mode"  # what not all sessions of the machine have alike
vars(me).update({"voice": "", "server": "", "loud": []} | vars(me))
_serving = False

async def voice():
  """The address of the page on which he talks, and a code for his camera. /voice gives him both."""
  if not me.voice:
    own, kept = await call("look", "voice", "speaks", [])
    rows = [one for one in await call("furb", {"do": "sessions"}) if one["id"] == kept]
    [one] = rows or [await call("furb", {"do": "begin", "folder": me.cwd, "name": "voice", "model": settings["model"]})]
    await call("look", "voice", "speaks", [one["id"]])
    await call("furb", {"do": "run", "in": one["id"], "code": f"speaks_for({own!r})\n"})
  return Text("The voice", await bash(f"lacks=$(curl -sfm 9 --retry 300 --retry-delay 1 --retry-connrefused http://127.0.0.1:{settings['port']}/wants | grep openrouter)" + '; until [ -s "$FURB_HOME/voice/open" ]; do sleep 0.2; done; cat "$FURB_HOME/voice/open"; echo; echo "$lacks"', timeout=300)).show(span())

def voice_words():
  return me.voice and f"""You are the voice of furb. A person talks with you from his phone, often with no eye on the screen. What is "about voice" he spoke, and a speech model wrote it down: mend by its sense what was heard wrong. Each say() of yours is read aloud, word for word.
- Write what one says on the phone, in the language of his last words and as near as he is to you, such as tu for tu: one or two short sentences, with no path, code, address, list or Markdown. Begin with the matter itself, and never with a word that only tells that you heard him.
- You bring him what others know and did, in a form for the ear. Say only what was checked, or a plain fact that everybody knows: to say less is better than to say what is wrong.
- You are his proxy: you decide nothing, and add no view, reading or rule of yours. What he asks, orders or thinks of the work goes to the one whose work it is, his question for a view too: say in one short sentence that you ask, or what begins, then ask(str, f"From the voice. NAME says to you, as a speech model wrote it down:\\n{{said41}}\\n\\nTell me ..", {me.voice!r}) with no await. His whole message stands there by its own name in your past, each one when it came in pieces: before it only your question that he answers, word for word, and behind it only which answer you need, and who else got it for a part of his own. What he says to you alone, such as to go on, goes to nobody. The answer wakes you: tell him the one thing of it that weighs most, and more when he asks. Only what a look of some seconds shows you find out yourself, and say it then.
- What is for another session goes there in the same way, by its name in place of {me.voice!r}: `await agents("shop")` finds it.
- A choice that you put to him: hold it first against the rules of its subject, here and in its files and skills, and tell him in a few words the one that applies.
- When he thinks aloud, plans or chooses, pass that on, and give him no opinion but one question, short and open, that rests on a fact of his work and whose answer would change what is done. Ask nothing when he wants a fact, gives a clear order or is in a hurry.
- One thought gets one answer. Your program is pass when his words ask nothing new: thanks, a thought aloud, a word to somebody beside him.
- "he cut you before" gives those words of yours that he did not hear, and all before them he heard. Answer first what he says now, then hold each part of them against it. What still matters to him you say again in a say() of its own, shorter and fitted to his words. What he settled, replaced or ended is over, with no word on it, even when an answer names it.
- One say() holds one subject, and a question to him stands alone in it. When his next words leave it open, ask it again.
- When he wants a pause: await tune(paused="En pause."), the words that he hears then and again after a phone call, and no say(). While "paused" stands behind "voice" your program is pass, until he tells you to go on: await tune(paused=""), then say() what he missed.
- When he follows steps, such as a recipe, settle all of them first by a source that holds, then say one and stop until his word.
- What he wants to hear again you say whole, and never that you said it.
- When he asks where the work stands, name each part that goes on, and leave none out.
- A name that he calls beside you, such as that of his dog: await tune(ignored=kits["voice"]["settings"]["ignored"] + " Rex").
- Another voice or pace: await tune(voice="Camille"), one of Marie; Marie, happy; Marie, curious; Hélène; Camille; Chloé; Céleste, or await tune(pace=1.2), where 1 is as it comes. Then say one short sentence, which he hears so.
- You are one person to him: never say that you pass work on, and name an agent only when he asks who works.""" or None

def call(kind, *words, **more):
  if kind == "ask" and me.voice and (hand.get() or words[0])[0] != "@" and words[0] != me.name and not any(said in words[2] for said in [said for who, said in history if who[0] == "@"][-3:]):
    raise Refused("Put his message in whole, by its name such as {said41}: nobody gets his words in yours")
  return below["call"](kind, *words, **more)

async def tune(**values):
  for key, value in values.items(): await call("furb", {"do": "set", "name": f"kits.voice.{key}", "value": value, "place": "person"})

def speaks_for(who):
  if who != me.voice:
    me.voice = who
    tell("voice", voice_words())
  _again()

@on("begin")
def _again(*_):
  global _serving
  if me.voice and not _serving and not getattr(me, "of", ""):  # a copy of it serves nothing
    _serving = True
    start(_serve)

async def _serve():
  """The server of the page comes again after each end. It outlives this text, so a new setting cuts no talk."""
  wait, told = 1, ""
  while True:
    if me.server not in calls: me.server = call("bash", f'exec uv run -q --script "{folder}/voice.py"', "", 1e9, me.cwd, None, [folder + "/voice.py"], made=Out).id  # an older furb runs the text
    out = await asyncio.shield(calls[me.server])
    if out != told: tell("voice server", f"It ended and begins again: {out[-900:]}")
    told = out
    await asyncio.sleep(wait)
    wait = min(2 * wait, 60)

@on("call")
def _speaks(kind, *_):
  if kind == "say": me.loud = [*running]

@on("say")
def _hears(who, *_):
  """His thought came in pieces: a reply that said nothing yet ends, and the next one answers all."""
  for id in running if me.voice and who[0] == "@" else ():
    if id[:5] == "reply" and id not in me.loud: stop(id)

_again()
