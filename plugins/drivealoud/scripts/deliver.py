#!/usr/bin/env python3
"""Deliver a Markdown file to the Drivealoud iCloud folder and/or the Google Drive for desktop
folder. Standard library only.

  deliver.py deliver --repo NAME --title TITLE --file PATH [--dest icloud|drive|all]
  deliver.py setup [--dest icloud|drive|all] [--drive-account ACCOUNT] [--drive-root PATH]

Exit codes: 0 ok (with --dest all, at least one destination got the file), 1 error,
2 destination missing (iCloud folder or Google Drive for desktop; with all, neither is there),
4 Google Drive needs a choice (several accounts or "My Drive" candidates: use setup
--drive-account / --drive-root), 64 usage error. --title and --repo are optional: the title
comes from the file's first '# ' heading and the repo from git (or the current folder), so
untrusted text never has to pass through a shell.
Nothing is sent over the network; the file is written to a local folder (iCloud Drive or
Google Drive for desktop), which those apps sync to the user's own account.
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
NEEDS_CHOICE = 4
SHARED_NAMES = {"shared drives", "unidades compartidas", "shared with me", "compartido conmigo",
                "computers", "ordenadores", "mis ordenadores", "my computers",
                "otros ordenadores", "other computers"}
MY_DRIVE_NAMES = {"my drive", "mi unidad"}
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


DRIVE_MISSING_MSG = (
    "Google Drive for desktop was not found. Install it (drive.google.com/download) and sign in, "
    "then try again."
)
DRIVE_CHOICE_MSG = (
    "Several Google Drive folders were found. Run setup and choose one with --drive-account "
    "and/or --drive-root."
)


def redact(value):
    """Mask the GoogleDrive-<email> path segment so the account email is never printed."""
    return re.sub(r"GoogleDrive-[^/\\]*", "GoogleDrive-<account>", str(value))


def cloudstorage_dir():
    override = os.environ.get("DRIVEALOUD_CLOUDSTORAGE_DIR")
    return Path(override) if override else Path.home() / "Library/CloudStorage"


def my_drive_candidates(account):
    try:
        subdirs = [p for p in sorted(account.iterdir()) if p.is_dir() and not p.name.startswith(".")]
    except OSError:
        return []
    subdirs = [p for p in subdirs if p.name.lower() not in SHARED_NAMES]
    known = [p for p in subdirs if p.name.lower() in MY_DRIVE_NAMES]
    return known or subdirs


def detect_drive(account_filter=None):
    """Return {'accounts': [...], 'roots': [...]}: Google Drive account folders found and the
    candidate "My Drive" folders in the selected accounts."""
    try:
        accounts = sorted(p for p in cloudstorage_dir().glob("GoogleDrive-*") if p.is_dir())
    except OSError:
        accounts = []
    if account_filter:
        accounts = [a for a in accounts
                    if account_filter in (a.name, a.name[len("GoogleDrive-"):])]
    roots = []
    for account in accounts:
        roots.extend(my_drive_candidates(account))
    return {"accounts": accounts, "roots": roots}


def resolve_drive():
    """Return (root, None) or (None, (exit_code, message))."""
    override = os.environ.get("DRIVEALOUD_DRIVE_ROOT")
    if override:
        root = Path(override)
        return (root, None) if root.is_dir() else (None, (2, DRIVE_MISSING_MSG))
    saved = load_config().get("drive_root")
    if isinstance(saved, str) and Path(saved).is_dir():
        return Path(saved), None
    found = detect_drive()
    if not found["roots"]:
        return None, (2, DRIVE_MISSING_MSG)
    if isinstance(saved, str):  # the saved folder disappeared: never switch account silently
        saved_account = next((part for part in Path(saved).parts if part.startswith("GoogleDrive-")), None)
        if saved_account is None or any(r.parent.name != saved_account for r in found["roots"]):
            return None, (NEEDS_CHOICE, "The saved Google Drive folder is gone. " + DRIVE_CHOICE_MSG)
    if len(found["roots"]) > 1:
        return None, (NEEDS_CHOICE, DRIVE_CHOICE_MSG)
    return found["roots"][0], None


def config_path():
    override = os.environ.get("DRIVEALOUD_CONFIG_DIR")
    base = Path(override) if override else Path.home() / ".config/drivealoud"
    return base / "config.json"


def load_config():
    try:
        data = json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_dest():
    dest = load_config().get("dest")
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


def deliver_to_icloud(data, repo, title):
    root = icloud_root()
    if not root.is_dir():
        return 2, MISSING_MSG.format(root=root)
    folder = root / sanitize_title(repo)
    target = folder / (sanitize_title(title) + ".md")
    try:
        folder.mkdir(exist_ok=True)
        write_atomic(target, data)
    except OSError as exc:
        return 1, "Cannot write %s: %s" % (target, exc.strerror)
    return 0, target


def deliver_to_drive(data, repo, title):
    root, problem = resolve_drive()
    if problem:
        return problem
    folder = root / "Drivealoud" / sanitize_title(repo)
    target = folder / (sanitize_title(title) + ".md")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        write_atomic(target, data)
    except OSError as exc:
        return 1, "Cannot write %s: %s" % (redact(target), exc.strerror)
    return 0, target


def cmd_deliver(args):
    dest = args.dest or load_dest()
    try:
        data = Path(args.file).read_bytes()
    except OSError as exc:
        print("Cannot read %s: %s" % (args.file, exc.strerror), file=sys.stderr)
        return 1
    repo = args.repo if args.repo is not None else repo_name()
    title = args.title if args.title is not None else title_from_file(data, args.file)
    steps = []
    if dest in ("icloud", "all"):
        steps.append(("iCloud", deliver_to_icloud))
    if dest in ("drive", "all"):
        steps.append(("Google Drive", deliver_to_drive))
    results = [(name,) + fn(data, repo, title) for name, fn in steps]
    delivered = [r for r in results if r[1] == 0]
    failed = [r for r in results if r[1] != 0]
    for _, _, target in delivered:
        print(redact(target))
    for name, code, message in failed:
        prefix = "%s: " % name if delivered or len(steps) > 1 else ""
        print(prefix + redact(message), file=sys.stderr)
    if delivered:
        return 0
    codes = {f[1] for f in failed}
    for code in (NEEDS_CHOICE, 1, 2):  # most actionable first
        if code in codes:
            return code
    return 1


def cmd_setup(args):
    dest = args.dest or "icloud"
    config = load_config()
    config["dest"] = dest
    if dest in ("drive", "all"):
        if args.drive_root:
            root = Path(args.drive_root).expanduser()
            if not root.is_dir():
                print("Not a folder: %s" % root, file=sys.stderr)
                return 1
        else:
            found = detect_drive(args.drive_account)
            if args.drive_account and not found["accounts"]:
                print("No Google Drive account matches --drive-account.", file=sys.stderr)
                return 1
            if not found["roots"]:
                print(DRIVE_MISSING_MSG, file=sys.stderr)
                return 2
            if len(found["roots"]) > 1:
                print("Several Google Drive folders were found; choose one with --drive-account "
                      "and/or --drive-root:")
                for root in found["roots"]:
                    print("  account %s  root %s" % (root.parent.name[len("GoogleDrive-"):], root))
                return NEEDS_CHOICE
            root = found["roots"][0]
        config["drive_root"] = str(root)
    path = config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, json.dumps(config).encode("utf-8"))
    except OSError as exc:
        print("Cannot save settings: %s" % exc.strerror, file=sys.stderr)
        return 1
    print("Destination saved: %s" % dest)
    if "drive_root" in config and dest in ("drive", "all"):
        print("Google Drive folder: %s" % config["drive_root"])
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
    s.add_argument("--drive-account", help="Google Drive account (email or GoogleDrive-<email> folder name)")
    s.add_argument("--drive-root", help="the 'My Drive' folder of Google Drive for desktop")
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
