import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/drivealoud/scripts/deliver.py"
spec = importlib.util.spec_from_file_location("deliver", SCRIPT)
deliver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deliver)


def run(argv, env):
    old = dict(os.environ)
    os.environ.update(env)
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = deliver.main(argv)
    finally:
        os.environ.clear()
        os.environ.update(old)
    return code, out.getvalue(), err.getvalue()


class SanitizeTests(unittest.TestCase):
    def test_forbidden_characters_become_spaces(self):
        self.assertEqual(deliver.sanitize_title("a/b:c"), "a b c")

    def test_all_forbidden_and_control(self):
        self.assertEqual(deliver.sanitize_title('x\\y*z?"w<v>u|t\x00\x07s'), "x y z w v u t s")

    def test_trim_to_120(self):
        self.assertEqual(len(deliver.sanitize_title("a" * 300)), 120)

    def test_empty_falls_back_to_plan(self):
        self.assertEqual(deliver.sanitize_title(""), "plan")
        self.assertEqual(deliver.sanitize_title(" /:* "), "plan")

    def test_dots_cannot_escape(self):
        self.assertEqual(deliver.sanitize_title(".."), "plan")
        self.assertNotIn("..", deliver.sanitize_title("../../etc"))


class DeliverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "Documents"
        self.cfg = Path(self.tmp.name) / "cfg"
        self.src = Path(self.tmp.name) / "src.md"
        self.src.write_text("# Hola\n\ntexto", encoding="utf-8")
        self.env = {"DRIVEALOUD_ICLOUD_ROOT": str(self.root), "DRIVEALOUD_CONFIG_DIR": str(self.cfg)}

    def args(self, title="Mi plan", repo="app", extra=()):
        return ["deliver", "--repo", repo, "--title", title, "--file", str(self.src), *extra]

    def test_missing_root_exits_2_with_message(self):
        code, out, err = run(self.args(), self.env)
        self.assertEqual(code, 2)
        self.assertIn("Drivealoud 1.5.0", err)
        self.assertFalse(self.root.exists())

    def test_writes_file_and_prints_path(self):
        self.root.mkdir()
        code, out, _ = run(self.args(title="a/b:c", repo="my:repo"), self.env)
        self.assertEqual(code, 0)
        target = self.root / "my repo" / "a b c.md"
        self.assertEqual(target.read_text(encoding="utf-8"), "# Hola\n\ntexto")
        self.assertEqual(out.strip(), str(target))

    def test_overwrites_same_title(self):
        self.root.mkdir()
        run(self.args(), self.env)
        self.src.write_text("v2", encoding="utf-8")
        code, _, _ = run(self.args(), self.env)
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "app" / "Mi plan.md").read_text(), "v2")
        self.assertEqual(len(list((self.root / "app").iterdir())), 1)

    def test_no_temp_files_left(self):
        self.root.mkdir()
        run(self.args(), self.env)
        names = [p.name for p in (self.root / "app").iterdir()]
        self.assertEqual(names, ["Mi plan.md"])

    def test_missing_source_file(self):
        self.root.mkdir()
        self.src.unlink()
        code, _, err = run(self.args(), self.env)
        self.assertEqual(code, 1)
        self.assertTrue(err)

    def test_hostile_title_is_data_not_shell(self):
        self.root.mkdir()
        for title in ["$(echo x)", "`id`", 'say "hi"', "-rf", "--repo"]:
            code, out, err = run(["deliver", "--repo", "app", f"--title={title}", "--file", str(self.src)], self.env)
            self.assertEqual(code, 0, (title, err))
        names = sorted(p.name for p in (self.root / "app").iterdir())
        self.assertIn("$(echo x).md", names)
        self.assertIn("`id`.md", names)
        self.assertIn("say hi.md", names)
        self.assertIn("-rf.md", names)

    def test_title_and_repo_default_from_file_and_cwd(self):
        self.root.mkdir()
        self.src.write_text("intro\n# $(touch pwned) \"Plan\"\n\ntext", encoding="utf-8")
        code, out, _ = run(["deliver", "--file", str(self.src)], self.env)
        self.assertEqual(code, 0)
        target = Path(out.strip())
        self.assertEqual(target.name, "$(touch pwned) Plan.md")
        self.assertEqual(target.parent.parent, self.root)

    def test_title_falls_back_to_file_stem(self):
        self.root.mkdir()
        self.src.write_text("no heading", encoding="utf-8")
        code, out, _ = run(["deliver", "--repo", "app", "--file", str(self.src)], self.env)
        self.assertEqual(Path(out.strip()).name, "src.md")

    def test_usage_error_is_not_exit_2(self):
        code, _, _ = run(["deliver", "--bogus"], self.env)
        self.assertEqual(code, 64)
        code, _, _ = run([], self.env)
        self.assertEqual(code, 64)
        self.assertNotEqual(code, 2)

    def test_setup_stores_choice_and_deliver_reads_it(self):
        code, _, _ = run(["setup", "--dest", "icloud"], self.env)
        self.assertEqual(code, 0)
        data = json.loads((self.cfg / "config.json").read_text())
        self.assertEqual(data["dest"], "icloud")
        self.root.mkdir()
        self.assertEqual(run(self.args(), self.env)[0], 0)


class DriveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.icloud = self.base / "icloud"
        self.cs = self.base / "CloudStorage"
        self.cs.mkdir()
        self.cfg = self.base / "cfg"
        self.src = self.base / "src.md"
        self.src.write_text("# Hola\n\ntexto", encoding="utf-8")
        self.env = {"DRIVEALOUD_ICLOUD_ROOT": str(self.icloud), "DRIVEALOUD_CONFIG_DIR": str(self.cfg),
                    "DRIVEALOUD_CLOUDSTORAGE_DIR": str(self.cs)}
        os.environ.pop("DRIVEALOUD_DRIVE_ROOT", None)

    def account(self, email, *names):
        acc = self.cs / ("GoogleDrive-" + email)
        acc.mkdir()
        for n in names:
            (acc / n).mkdir()
        return acc

    def deliver_args(self, *extra):
        return ["deliver", "--repo", "app", "--title", "Mi plan", "--file", str(self.src), *extra]

    def test_delivers_to_drive_override_root(self):
        root = self.base / "MyDrive"
        root.mkdir()
        env = dict(self.env, DRIVEALOUD_DRIVE_ROOT=str(root))
        code, out, _ = run(self.deliver_args("--dest", "drive"), env)
        self.assertEqual(code, 0)
        target = root / "Drivealoud" / "app" / "Mi plan.md"
        self.assertEqual(target.read_text(encoding="utf-8"), "# Hola\n\ntexto")
        self.assertEqual(out.strip(), str(target))
        self.assertEqual([p.name for p in target.parent.iterdir()], ["Mi plan.md"])

    def test_drive_replaces_same_plan_and_sanitizes(self):
        root = self.base / "MyDrive"
        root.mkdir()
        env = dict(self.env, DRIVEALOUD_DRIVE_ROOT=str(root))
        run(["deliver", "--repo", "my:repo", "--title", "a/b", "--file", str(self.src)] + ["--dest", "drive"], env)
        self.src.write_text("v2", encoding="utf-8")
        code, _, _ = run(["deliver", "--repo", "my:repo", "--title", "a/b", "--file", str(self.src), "--dest", "drive"], env)
        self.assertEqual(code, 0)
        self.assertEqual((root / "Drivealoud" / "my repo" / "a b.md").read_text(), "v2")

    def test_no_drive_exits_2_and_creates_nothing(self):
        code, _, err = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 2)
        self.assertIn("drive.google.com/download", err)
        self.assertEqual(list(self.cs.iterdir()), [])
        self.assertFalse(self.cfg.exists())

    def test_detects_my_drive_next_to_shared_drives(self):
        acc = self.account("me@example.com", "My Drive", "Shared drives")
        code, out, _ = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 0)
        self.assertEqual((acc / "My Drive" / "Drivealoud" / "app" / "Mi plan.md").read_text(), "# Hola\n\ntexto")
        self.assertNotIn("@", out)
        self.assertFalse((acc / "Shared drives" / "Drivealoud").exists())

    def test_detects_spanish_mi_unidad(self):
        acc = self.account("me@example.com", "Unidades compartidas", "Mi unidad")
        code, out, _ = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 0)
        self.assertTrue((acc / "Mi unidad" / "Drivealoud" / "app" / "Mi plan.md").is_file())

    def test_detects_unknown_locale_single_non_shared_folder(self):
        acc = self.account("me@example.com", "Shared drives", "Meine Ablage")
        code, out, _ = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 0)
        self.assertTrue((acc / "Meine Ablage" / "Drivealoud" / "app" / "Mi plan.md").is_file())

    def test_two_accounts_without_choice_asks_and_writes_nothing(self):
        a = self.account("a@example.com", "My Drive")
        b = self.account("b@example.com", "My Drive")
        code, _, err = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 4)
        self.assertIn("--drive-account", err)
        self.assertNotIn("a@example.com", err)  # no emails in deliver output
        self.assertFalse((a / "My Drive" / "Drivealoud").exists())
        self.assertFalse((b / "My Drive" / "Drivealoud").exists())

    def test_setup_two_accounts_lists_and_needs_choice(self):
        self.account("a@example.com", "My Drive")
        self.account("b@example.com", "My Drive")
        code, out, _ = run(["setup", "--dest", "drive"], self.env)
        self.assertEqual(code, 4)
        self.assertIn("a@example.com", out)
        self.assertIn("b@example.com", out)
        self.assertFalse((self.cfg / "config.json").exists())

    def test_setup_with_drive_account_saves_and_deliver_uses_it(self):
        self.account("a@example.com", "My Drive")
        b = self.account("b@example.com", "Mi unidad", "Unidades compartidas")
        code, out, _ = run(["setup", "--dest", "drive", "--drive-account", "b@example.com"], self.env)
        self.assertEqual(code, 0)
        cfg = json.loads((self.cfg / "config.json").read_text())
        self.assertEqual(cfg["dest"], "drive")
        self.assertEqual(cfg["drive_root"], str(b / "Mi unidad"))
        code, out, _ = run(self.deliver_args(), self.env)
        self.assertEqual(code, 0)
        self.assertTrue((b / "Mi unidad" / "Drivealoud" / "app" / "Mi plan.md").is_file())

    def test_setup_with_drive_root_flag(self):
        root = self.base / "elsewhere"
        root.mkdir()
        code, _, _ = run(["setup", "--dest", "drive", "--drive-root", str(root)], self.env)
        self.assertEqual(code, 0)
        code, out, _ = run(self.deliver_args(), self.env)
        self.assertEqual(code, 0)
        self.assertEqual(Path(out.strip()).parents[2], root)

    def test_setup_drive_not_installed_exits_2(self):
        code, _, err = run(["setup", "--dest", "drive"], self.env)
        self.assertEqual(code, 2)
        self.assertIn("drive.google.com/download", err)
        self.assertFalse((self.cfg / "config.json").exists())

    def test_setup_unknown_drive_account_fails(self):
        self.account("a@example.com", "My Drive")
        code, _, _ = run(["setup", "--dest", "drive", "--drive-account", "zzz"], self.env)
        self.assertEqual(code, 1)

    def test_all_with_both(self):
        self.icloud.mkdir()
        root = self.base / "MyDrive"
        root.mkdir()
        env = dict(self.env, DRIVEALOUD_DRIVE_ROOT=str(root))
        code, out, _ = run(self.deliver_args("--dest", "all"), env)
        self.assertEqual(code, 0)
        self.assertTrue((self.icloud / "app" / "Mi plan.md").is_file())
        self.assertTrue((root / "Drivealoud" / "app" / "Mi plan.md").is_file())
        self.assertEqual(len(out.strip().splitlines()), 2)

    def test_all_only_icloud_available_warns_about_drive(self):
        self.icloud.mkdir()
        code, out, err = run(self.deliver_args("--dest", "all"), self.env)
        self.assertEqual(code, 0)
        self.assertTrue((self.icloud / "app" / "Mi plan.md").is_file())
        self.assertIn("drive.google.com/download", err)

    def test_all_only_drive_available_warns_about_icloud(self):
        root = self.base / "MyDrive"
        root.mkdir()
        env = dict(self.env, DRIVEALOUD_DRIVE_ROOT=str(root))
        code, out, err = run(self.deliver_args("--dest", "all"), env)
        self.assertEqual(code, 0)
        self.assertTrue((root / "Drivealoud" / "app" / "Mi plan.md").is_file())
        self.assertIn("iCloud folder was not found", err)
        self.assertFalse(self.icloud.exists())

    def test_all_neither_available_exits_2(self):
        code, _, err = run(self.deliver_args("--dest", "all"), self.env)
        self.assertEqual(code, 2)
        self.assertIn("iCloud", err)
        self.assertIn("drive.google.com/download", err)

    def test_all_drive_ambiguous_still_delivers_icloud(self):
        self.icloud.mkdir()
        self.account("a@example.com", "My Drive")
        self.account("b@example.com", "My Drive")
        code, _, err = run(self.deliver_args("--dest", "all"), self.env)
        self.assertEqual(code, 0)
        self.assertIn("--drive-account", err)

    def test_deliver_never_prints_account_email_or_segment(self):
        acc = self.account("me@example.com", "My Drive")
        code, out, err = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 0)
        self.assertIn("Drivealoud/app/Mi plan.md", out)
        # write failure path: a file where the folder must go
        (acc / "My Drive" / "Drivealoud" / "app").rename(acc / "My Drive" / "Drivealoud" / "old")
        (acc / "My Drive" / "Drivealoud" / "app").write_text("x")
        code, out2, err2 = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 1)
        for text in (out, err, out2, err2):
            self.assertNotIn("@", text)
            self.assertNotIn("me@example", text)
        self.assertIn("GoogleDrive-<account>", err2)

    def test_vanished_saved_root_with_different_account_asks(self):
        old = self.account("old@example.com", "My Drive")
        run(["setup", "--dest", "drive"], self.env)
        import shutil
        shutil.rmtree(old)
        new = self.account("new@example.com", "My Drive")
        code, _, err = run(self.deliver_args(), self.env)
        self.assertEqual(code, 4)
        self.assertNotIn("@", err)
        self.assertFalse((new / "My Drive" / "Drivealoud").exists())

    def test_vanished_saved_root_same_account_recovers(self):
        acc = self.account("me@example.com", "My Drive")
        run(["setup", "--dest", "drive"], self.env)
        (acc / "My Drive").rename(acc / "Mi unidad")
        code, _, _ = run(self.deliver_args(), self.env)
        self.assertEqual(code, 0)
        self.assertTrue((acc / "Mi unidad" / "Drivealoud" / "app" / "Mi plan.md").is_file())

    def test_vanished_saved_root_no_drive_exits_2_creates_nothing(self):
        old = self.account("old@example.com", "My Drive")
        run(["setup", "--dest", "drive"], self.env)
        import shutil
        shutil.rmtree(old)
        code, _, err = run(self.deliver_args(), self.env)
        self.assertEqual(code, 2)
        self.assertEqual(list(self.cs.iterdir()), [])

    def test_other_computers_is_not_a_drive_root(self):
        acc = self.account("me@example.com", "Other computers", "Otros ordenadores", "My Drive")
        code, out, _ = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 0)
        self.assertTrue((acc / "My Drive" / "Drivealoud" / "app" / "Mi plan.md").is_file())

    def test_other_computers_alone_is_not_a_root(self):
        self.account("me@example.com", "Other computers", "Otros ordenadores")
        code, _, _ = run(self.deliver_args("--dest", "drive"), self.env)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
