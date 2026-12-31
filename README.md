# Voice

Lets you talk with a session from your phone. You speak out loud and hear its answers while the work goes on.

<img src="window.webp" width="300" alt="A call on a phone: two questions, and the voice answers the second one.">

It's a kit for [furb](https://github.com/uael/furb). In a session, type:

```
/install voice
```

You also need:

- [uv](https://docs.astral.sh/uv/) on your computer
- [Tailscale](https://tailscale.com) on your computer and your phone, signed in as the same person
- an [OpenRouter](https://openrouter.ai) account with some credit, connected by `/login openrouter`

## Start a call

Type `/voice` in the session you want to talk with, point your phone's camera at the code and tap the page that opens. The first time takes longer: it installs about 270 MB of Python packages and 35 MB of models.

When you stop talking, it answers. When you talk while it's speaking, it stops and listens. After ten minutes or more away, it first tells you what happened.

A session of its own, called `voice`, answers you. It hands your words to the session where you typed `/voice` and tells you the result in a sentence or two, so you can keep talking meanwhile. Your words count like what you type there: that session can run commands and change files because of them. If a session asks you about something nobody can undo, the voice repeats your choice and waits for a second yes.

| You say | What happens |
| --- | --- |
| "Ask the shop session which tests fail" | that session gets the question, and you hear its answer when it's ready |
| "Speak slower", "Take the voice of Camille" | that changes, for later calls too |
| "Pause until I'm back" | it stays quiet until you tell it to go on, even if you hang up in between |

It learns your voice during the call, so somebody talking next to you is shown on the page but not answered. If it got you wrong, tap `It was me, send it`. `Hear only me` turns this off.

## What it costs

OpenRouter bills you for writing down your speech and reading the answers aloud. In December 2026, 22 minutes of speech cost $0.08, and 9,930 characters read aloud $0.13. Silence costs nothing, and the page shows your total. The answers come from the model in the kit's settings, `opus/low` unless you change it, on your own account.

## What to expect

- It answers in your language, but the voices are made for French.
- An answer takes several seconds to begin.
- A locked iPhone turns the microphone off, so the page keeps the screen on.
- It's tested on macOS and an iPhone, not yet on Linux or Android.

## What leaves your computer

Your speech, in short pieces, and the text of each answer go to OpenRouter, which may use only providers that don't collect them (`data_collection: deny`). `elevenlabs/scribe-v2` writes your speech down. A model from Mistral speaks as Marie, one from Inworld as the others. Your computer itself works out when you've finished speaking and whose voice it is.

The page opens only for the Tailscale account that owns the computer. A recording is deleted once your words are in the session. The times and costs of your calls stay in furb's own folder, under `voice`.

To remove the kit, press `delete` on Voice in `/kits`. The models stay in `~/.cache/furb-voice`, the packages in the cache of uv.
