# Drivealoud for Claude Code

Turn a Claude Code plan into a version made for listening and drop it in your Drivealoud
folder in iCloud (iPhone) and/or in Google Drive (Android). The Drivealoud app imports it, so
you can hear the plan read aloud in the car. Run `/drivealoud:listen [path] [--original] [--setup]`: it picks the
plan (the path you give, or the most recent one), writes a spoken-style summary with no code,
tables or paths, and saves it under a folder named after your repository. With `--original`
it sends the plan unchanged.

## Install

```
/plugin marketplace add alejandrocordon/drivealoud-claude
/plugin install drivealoud@drivealoud-claude
```

(From a shell: `claude plugin marketplace add alejandrocordon/drivealoud-claude` and
`claude plugin install drivealoud@drivealoud-claude`.)

## Examples

- `/drivealoud:listen` sends the most recent plan as a spoken-style summary.
- `/drivealoud:listen docs/spec/PLAN-15.md` sends that file instead of the latest plan.
- `/drivealoud:listen --original` sends the plan unchanged, without rewriting it.
- `/drivealoud:listen --setup` chooses where plans go: iCloud, Google Drive or both.

## Requirements

- Drivealoud 1.5.0 or newer on an iPhone signed in to the same iCloud account.
- A Mac with iCloud Drive (the plugin writes to
  `~/Library/Mobile Documents/iCloud~com~cordon~drivealoud/Documents/`). Open Drivealoud once
  so that folder exists.
- Python 3 (standard library only).

### Android: Google Drive for desktop

Install Google Drive for desktop on the Mac (drive.google.com/download) and sign in, then run
`/drivealoud:listen --setup` and choose `drive` (or `all` for iCloud and Drive). The plugin saves
the file in `Drivealoud/<repo>/` inside My Drive (under `~/Library/CloudStorage/GoogleDrive-<account>/`);
Drive for desktop syncs it to your Drive. On the phone, open Drivealoud and use the Add button:
Drive shows up in the system file picker. No Google Cloud project, sign-in or network access is
involved on the plugin's side. If you have several Google accounts, setup asks which one
(`--drive-account`, `--drive-root` in scripts). With `all`, if one destination is missing the
plan still goes to the other and the missing one is reported.

## Where your data goes

What runs on your machine: one Python script (`scripts/deliver.py`, standard library only), started
by Claude when you type the command. It reads the plan file, calls `git rev-parse` to get the
repository name, and writes one Markdown file. It downloads nothing and installs nothing.

Only to your own iCloud and/or Google Drive account, as one Markdown file in a local folder that
iCloud Drive or Google Drive for desktop syncs. The plugin itself makes no network connection and
nothing is sent to any server of the developer or of third parties. The only settings stored are
your destination choice and the Drive folder path, in `~/.config/drivealoud/config.json`.

## Development

`python3 -m unittest discover -s tests` and `claude plugin validate --strict plugins/drivealoud`.

MIT license.
