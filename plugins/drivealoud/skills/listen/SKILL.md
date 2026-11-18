---
name: listen
description: Send a plan to Drivealoud to listen to it in the car. Use when the user wants to hear a plan, spec or document read aloud on their iPhone, or runs /drivealoud:listen.
argument-hint: "[path] [--original] [--setup]"
disable-model-invocation: true
---

Turn a plan into a version meant to be heard, and drop it in the user's Drivealoud iCloud
folder so the iPhone app imports it. Arguments: `$ARGUMENTS` (`[path] [--original] [--setup]`).

## 0. `--setup`

If the arguments contain `--setup`: ask the user where plans should go (`icloud`; `drive` is
not available yet), then run
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/deliver.py" setup --dest <choice>` and stop.

## 1. Pick the plan

1. If a path was given, use it.
2. Otherwise the most recently modified `.md` in `~/.claude/plans/`.
3. Otherwise the most recently modified `.md` in `docs/superpowers/plans/`, `docs/spec/` or
   `docs/plans/` of the current repo.
4. If there is more than one reasonable candidate, or none, ask the user which one. Never guess.

## 2. Write the file to send

- `--original`: send the plan as it is (use the plan file itself).
- Otherwise write the listening version to a temporary file (for example with `mktemp`). Same
  language as the plan. Shape:
  1. A title (first line, `# Title`).
  2. A first chapter `## ` "What it is about" (translated to the plan's language): 3 to 5 sentences.
  3. One chapter `## ` per phase or task, in order: what is done and why.
  4. A last chapter `## ` "Open decisions and risks" (translated).
  Short sentences. No code, tables, file paths, URLs or identifiers: say technical names in words.
  It will be read aloud while driving, so write it to be heard.

## 3. Deliver

- `<repo>` is the name of the folder returned by `git rev-parse --show-toplevel`, or of the
  current folder if that fails.
- `<title>` is the plan's title (its first heading, or the file name without extension).
- Run:
  `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/deliver.py" deliver --repo "<repo>" --title "<title>" --file "<file>"`
- Exit 0: it printed the destination path; tell the user it will appear in Drivealoud, in the
  project named after the repo, when they open the app.
- Exit 2: the iCloud folder does not exist. Tell the user to install Drivealoud 1.5.0+ on an
  iPhone signed in to the same iCloud account and open it once. Create nothing by hand.
- Exit 3: the chosen destination is not available yet; suggest `/drivealoud:listen --setup` and `icloud`.
- Never write anywhere except through `deliver.py`, and never print or ask for credentials.
