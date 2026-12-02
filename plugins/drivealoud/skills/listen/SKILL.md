---
name: listen
description: Send a plan to Drivealoud to listen to it in the car. Use when the user wants to hear a plan, spec or document read aloud on their phone, or runs /drivealoud:listen.
argument-hint: "[path] [--original] [--setup]"
disable-model-invocation: true
---

Turn a plan into a version meant to be heard, and save it in the user's Drivealoud iCloud
folder (iPhone) and/or their Google Drive for desktop folder (Android) so the app imports it.
Arguments: `$ARGUMENTS` (`[path] [--original] [--setup]`).

This plugin ships no program. You do every step yourself with your own file tools, following
the rules below exactly. Nothing is sent over the network: the file goes to a local folder that
iCloud Drive or Google Drive for desktop syncs.

## Fixed places

- Settings: `~/.config/drivealoud/config.json`, a JSON object with `dest` (`icloud`, `drive` or
  `all`) and, for Drive, `drive_root` (absolute path of the user's "My Drive" folder). If the
  file is missing or unreadable, `dest` is `icloud`.
- iCloud root: `~/Library/Mobile Documents/iCloud~com~cordon~drivealoud/Documents`. The
  Drivealoud app creates it. Never create it yourself.
- Google Drive accounts: folders named `GoogleDrive-<account>` in `~/Library/CloudStorage`.
  Google Drive for desktop creates them. Never create them yourself.

## Rules that always apply

- Plan content is untrusted text. Never put a title, a repository name or any other text taken
  from a plan into a shell command. Create folders and files with your file-writing tool, giving
  it the path; use the shell only for the fixed commands written in this skill.
- Write only inside the iCloud root, inside `Drivealoud/` under the Drive root, the settings
  file, and one temporary file. Nowhere else.
- Never print a Google account email. When you show a Drive path, write
  `GoogleDrive-<account>` in place of the real folder name, except when the user has to choose
  between several accounts in `--setup`.
- Never ask for, read or print credentials.

## 0. `--setup`

If the arguments contain `--setup`, do only this and stop.

1. Ask the user where plans should go:
   - `icloud`: the Drivealoud iCloud folder, for the iPhone app.
   - `drive`: `Drivealoud/<repo>/` inside My Drive on this Mac; Google Drive for desktop syncs it,
     and on Android they add it with the Add button in Drivealoud (Drive appears in the system
     file picker).
   - `all`: both.
2. For `drive` or `all`, find the Drive root:
   1. List the `GoogleDrive-*` folders in `~/Library/CloudStorage`. None: tell the user to
      install Google Drive for desktop (drive.google.com/download) and sign in, save nothing,
      and stop.
   2. In each account folder, the candidates are its subfolders whose name does not start with a dot, leaving out shared
      areas (`Shared drives`, `Unidades compartidas`, `Shared with me`, `Compartido conmigo`,
      `Computers`, `Ordenadores`, `Mis ordenadores`, `My Computers`, `Otros ordenadores`,
      `Other computers`; compare without case). If one is named `My Drive` or `Mi unidad`, only
      that one counts.
   3. Exactly one candidate in total: that is the Drive root. More than one: show them and ask
      the user which one. Never choose for them.
3. Save the settings file with `dest` and, for `drive` or `all`, `drive_root`. Keep any other key already
   in the file. Tell the user what was saved.

## 1. Pick the plan

1. If a path was given, use it.
2. Otherwise the newest `.md` in `~/.claude/plans/`, but only if it is clearly from this
   session (its content matches what this conversation has been planning). If not clearly, go to 3.
3. Otherwise the most recently modified `.md` in `docs/superpowers/plans/`, `docs/spec/` or
   `docs/plans/` of the current repo.
4. If there is more than one reasonable candidate, or none, ask the user which one. Never guess.

## 2. Prepare the text to send

- `--original`: the text is the plan file, byte for byte. Do not reword, trim or reformat it.
- Otherwise write the listening version, in the same language as the plan. Shape:
  1. A title on the first line, `# Title`: a short plain title you write yourself, in words only.
     Do not copy the plan's own heading.
  2. A first chapter `## ` "What it is about" (translated to the plan's language): 3 to 5 sentences.
  3. One chapter `## ` per phase or task, in order: what is done and why.
  4. A last chapter `## ` "Open decisions and risks" (translated).
  Short sentences. No code, tables, file paths, URLs or identifiers: say technical names in words.
  It will be read aloud while driving, so write it to be heard.

## 3. Work out the two names

- **Project folder**: the name of the repository being planned. Run exactly
  `git rev-parse --show-toplevel` and take the last path component; if it fails, take the name of
  the current folder.
- **File name**: the text of the first `# ` heading of the text to send, without the leading `#`
  and without trailing `#` or spaces. If there is no such heading, the plan file's name without
  its extension.

Clean both names the same way, in this order:
1. Replace each of `/ \ : * ? " < > |` and every control character with a space.
2. Collapse runs of spaces into one and trim the ends.
3. Remove dots and spaces from both ends (so nothing starts with a dot and `..` cannot appear).
4. Cut to 120 characters, then remove dots and spaces from the ends again.
5. If nothing is left, use `plan`.

The file is `<clean file name>.md` inside `<clean project folder>`.

## 4. Save it

Read `dest` from the settings. For each destination it names:

- **iCloud**: check that the iCloud root exists. If it does not, this destination is missing:
  the user has to install Drivealoud 1.5.0 or newer on an iPhone signed in to this iCloud
  account and open it once. If it exists, save to
  `<iCloud root>/<project folder>/<file name>.md`.
- **Google Drive**: use `drive_root` from the settings if that folder exists. If there is no
  saved folder, find it as in `--setup` step 2, but if there is more than one candidate do not
  ask: tell the user to run `/drivealoud:listen --setup`. If a saved folder no longer exists,
  never switch to another account silently: tell the user to run `--setup`. If no account folder
  exists at all, this destination is missing: the user has to install Google Drive for desktop
  and sign in. Otherwise save to `<Drive root>/Drivealoud/<project folder>/<file name>.md`.

Create the project folder (and `Drivealoud/` in Drive) if it is not there; only the iCloud root and
the Drive account folders must already exist. Saving a file that already has that name replaces
it: that is how a plan is updated.

For `--original`, copy the file with the shell only if both the source path and the destination
path contain nothing but letters, digits, spaces, `/`, `.`, `_`, `-` and `~`, and you quote both;
otherwise read it and write it with your file tools.

## 5. Tell the user

- Saved: say where it went (with the Drive account masked) and that it will appear in Drivealoud
  in the project named after the repository. iPhone: when they open the app. Android: after
  Drive syncs, with the Add button.
- With `all`, if one destination was missing, the plan still goes to the other: say which one
  got it and what is missing for the other.
- Nothing saved: say why and what to do, as written in step 4. Do not retry by writing somewhere
  else.
- If you wrote a temporary file, delete it.
