# Drivealoud for Claude Code

Turn a Claude Code plan into a version made for listening and drop it in your Drivealoud
folder in iCloud. The Drivealoud iPhone app imports it on its own, so you can hear the plan
read aloud in the car. Run `/drivealoud:listen [path] [--original] [--setup]`: it picks the
plan (the path you give, or the most recent one), writes a spoken-style summary with no code,
tables or paths, and saves it under a folder named after your repository. With `--original`
it sends the plan unchanged.

## Install

```
/plugin marketplace add alejandrocordon/drivealoud-claude
/plugin install drivealoud@drivealoud-claude
```

(From a shell: `claude plugin marketplace add alejandrocordon/drivealoud-claude` and
`claude plugin install drivealoud@drivealoud-claude`.) While the repository is private you need
GitHub access to it.

## Requirements

- Drivealoud 1.5.0 or newer on an iPhone signed in to the same iCloud account.
- A Mac with iCloud Drive (the plugin writes to
  `~/Library/Mobile Documents/iCloud~com~cordon~drivealoud/Documents/`). Open Drivealoud once
  so that folder exists.
- Python 3 (standard library only).

## Where your data goes

Only to your own iCloud account, as one Markdown file in that folder. Nothing is sent to any
server of the developer or of third parties. The only setting stored is your destination
choice, in `~/.config/drivealoud/config.json`. Google Drive is not available yet.

## Development

`python3 -m unittest discover -s tests` and `claude plugin validate --strict plugins/drivealoud`.

MIT license.
