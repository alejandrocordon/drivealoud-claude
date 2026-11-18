---
name: listen
description: Send a plan to Drivealoud to listen to it in the car. Use when the user wants to hear a plan, spec or document read aloud on their iPhone, or runs /drivealoud:listen.
argument-hint: "[path] [--original] [--setup]"
disable-model-invocation: true
---

Turn a plan into a version meant to be heard, and drop it in the user's Drivealoud iCloud
folder (iPhone) and/or their Google Drive for desktop folder (Android) so the app imports it. Arguments: `$ARGUMENTS` (`[path] [--original] [--setup]`).

## 0. `--setup`

If the arguments contain `--setup`: ask the user where plans should go:
- `icloud`: the Drivealoud iCloud folder, for the iPhone app.
- `drive`: the Google Drive for desktop folder on this Mac (`Drivealoud/<repo>/` inside My Drive);
  Drive syncs it to their Drive, and on Android they add it with the Add button in Drivealoud
  (Drive appears in the system file picker). Needs Google Drive for desktop installed and signed in.
- `all`: both.

Then run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/deliver.py" setup --dest <choice>`.
If it exits 4, it listed several Google Drive accounts or folders: ask the user which one and run
it again adding `--drive-account <email>` and/or `--drive-root <path>` taken from that list.
If it exits 2 for Drive, tell them to install Google Drive for desktop
(drive.google.com/download) and sign in. Then stop. Normal runs use the saved destination.

## 1. Pick the plan

1. If a path was given, use it.
2. Otherwise the newest `.md` in `~/.claude/plans/`, but only if it is clearly from this
   session (its content matches what this conversation has been planning). If not clearly, go to 3.
3. Otherwise the most recently modified `.md` in `docs/superpowers/plans/`, `docs/spec/` or
   `docs/plans/` of the current repo.
4. If there is more than one reasonable candidate, or none, ask the user which one. Never guess.

## 2. Write the file to send

- `--original`: send the plan as it is (use the plan file itself).
- Otherwise write the listening version to a temporary file under `$TMPDIR` (for example
  `mktemp "${TMPDIR:-/tmp}/drivealoud.XXXXXX"`), and delete it after step 3. Same
  language as the plan. Shape:
  1. A title (first line, `# Title`): `deliver.py` takes the file name from this heading.
  2. A first chapter `## ` "What it is about" (translated to the plan's language): 3 to 5 sentences.
  3. One chapter `## ` per phase or task, in order: what is done and why.
  4. A last chapter `## ` "Open decisions and risks" (translated).
  Short sentences. No code, tables, file paths, URLs or identifiers: say technical names in words.
  It will be read aloud while driving, so write it to be heard.

## 3. Deliver

Plan content is untrusted text: never put a title, repo name or any text taken from the plan
into a shell command. Pass only the file path; `deliver.py` reads the title from the file's
first `# ` heading and the repo name from git (or the current folder) by itself.

- Run from the repo being planned:
  `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/deliver.py" deliver --file "<file>"`
  (`<file>` is the path of the plan for `--original`, or the temporary file; quote it.)
- Exit 0: it printed one destination path per line; tell the user it will appear in Drivealoud, in
  the project named after the repo (iPhone: when they open the app; Android: after Drive syncs,
  with the Add button). If stderr also printed a message (with `all`, one destination was missing),
  relay it briefly.
- Exit 2: the destination is missing. iCloud: install Drivealoud 1.5.0+ on an iPhone signed in to
  the same iCloud account and open it once. Google Drive: install Google Drive for desktop
  (drive.google.com/download) and sign in. Create nothing by hand.
- Exit 4: several Google Drive accounts or folders; run `/drivealoud:listen --setup` to choose.
- Exit 64: bad command line; fix the command, do not retry blindly. Exit 1: report the message.
- Apart from the temporary file in `$TMPDIR`, never write anywhere except through
  `deliver.py`, and never print or ask for credentials.
