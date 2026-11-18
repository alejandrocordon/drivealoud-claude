#!/usr/bin/env python3
"""Deliver a Markdown file to the Drivealoud iCloud folder. Standard library only.

  deliver.py deliver --repo NAME --title TITLE --file PATH [--dest icloud|drive|all]
  deliver.py setup [--dest icloud|drive|all]

Exit codes: 0 ok, 1 error, 2 iCloud folder missing, 3 destination not available yet,
64 usage error. --title and --repo are optional: the title comes from the file's first
'# ' heading and the repo from git (or the current folder), so untrusted text never has to
pass through a shell.
Nothing is sent over the network; the file is written to the user's own iCloud folder.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DESTS = ("icloud", "drive", "all")
DEFAULT_ROOT = Path.home() / "Library/Mobile Documents/iCloud~com~cordon~drivealoud/Documents"
FORBIDDEN = re.compile(r'[/\\:*?"<>|\x00-\x1f\x7f]')
MAX_LEN = 120
USAGE_ERROR = 64
MISSING_MSG = (
    "The Drivealoud iCloud folder was not found: {root}\n"
    "Install Drivealoud 1.5.0+ on an iPhone signed in to this iCloud account and open it once."
)


def sanitize_title(title):
    cleaned = FORBIDDEN.sub(" ", title or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = cleaned.strip(". ")  # no hidden files, no "..", no trailing dots
    cleaned = cleaned[:MAX_LEN].strip(". ")
    return cleaned or "plan"


def title_from_file(data, path):
    text = data.decode("utf-8", errors="replace")
    for line in text.splitlines():
        match = re.match(r"#[ \t]+(.+?)[ \t#]*$", line)
        if match:
            return match.group(1)
    return Path(path).stem


def repo_name():
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        top = ""
    return Path(top or os.getcwd()).name


def icloud_root():
    override = os.environ.get("DRIVEALOUD_ICLOUD_ROOT")
    return Path(override) if override else DEFAULT_ROOT


def config_path():
    override = os.environ.get("DRIVEALOUD_CONFIG_DIR")
    base = Path(override) if override else Path.home() / ".config/drivealoud"
    return base / "config.json"


def load_dest():
    try:
        dest = json.loads(config_path().read_text(encoding="utf-8")).get("dest")
    except (OSError, ValueError, AttributeError):
        return "icloud"
    return dest if dest in DESTS else "icloud"


def write_atomic(target, data):
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".drivealoud-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def cmd_deliver(args):
    dest = args.dest or load_dest()
    if dest != "icloud":
        print("Destination '%s' is not available yet. Use icloud." % dest, file=sys.stderr)
        return 3
    try:
        data = Path(args.file).read_bytes()
    except OSError as exc:
        print("Cannot read %s: %s" % (args.file, exc.strerror), file=sys.stderr)
        return 1
    root = icloud_root()
    if not root.is_dir():
        print(MISSING_MSG.format(root=root), file=sys.stderr)
        return 2
    repo = args.repo if args.repo is not None else repo_name()
    title = args.title if args.title is not None else title_from_file(data, args.file)
    folder = root / sanitize_title(repo)
    target = folder / (sanitize_title(title) + ".md")
    try:
        folder.mkdir(exist_ok=True)
        write_atomic(target, data)
    except OSError as exc:
        print("Cannot write %s: %s" % (target, exc.strerror), file=sys.stderr)
        return 1
    print(target)
    return 0


def cmd_setup(args):
    dest = args.dest or "icloud"
    path = config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, json.dumps({"dest": dest}).encode("utf-8"))
    except OSError as exc:
        print("Cannot save settings: %s" % exc.strerror, file=sys.stderr)
        return 1
    print("Destination saved: %s" % dest)
    if dest != "icloud":
        print("Note: '%s' is not available yet; deliveries will be refused until you choose icloud." % dest)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="deliver.py", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("deliver", help="write a Markdown file to the Drivealoud folder")
    p.add_argument("--repo")
    p.add_argument("--title")
    p.add_argument("--file", required=True)
    p.add_argument("--dest", choices=DESTS)
    p.set_defaults(func=cmd_deliver)
    s = sub.add_parser("setup", help="store the destination choice")
    s.add_argument("--dest", choices=DESTS)
    s.set_defaults(func=cmd_setup)
    return parser


def main(argv=None):
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        if exc.code == 2:  # argparse usage error; 2 is reserved for "iCloud folder missing"
            return USAGE_ERROR
        return exc.code if isinstance(exc.code, int) else 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
