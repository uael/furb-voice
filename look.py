import os, pathlib

def speaks(*new):
  """The session that asks, and the one that speaks for this machine, since any can bear the name `voice`."""
  kept = pathlib.Path(os.environ["FURB_HOME"], "voice/session")
  kept.parent.mkdir(exist_ok=True)
  if new: kept.write_text(*new)
  return os.environ["FURB_SESSION"], kept.exists() and kept.read_text().strip()
