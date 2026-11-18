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

    def test_drive_not_available(self):
        self.root.mkdir()
        code, _, err = run(self.args(extra=["--dest", "drive"]), self.env)
        self.assertEqual(code, 3)
        self.assertIn("not available yet", err)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_setup_stores_choice_and_deliver_reads_it(self):
        code, _, _ = run(["setup", "--dest", "icloud"], self.env)
        self.assertEqual(code, 0)
        data = json.loads((self.cfg / "config.json").read_text())
        self.assertEqual(data["dest"], "icloud")
        self.root.mkdir()
        self.assertEqual(run(self.args(), self.env)[0], 0)

    def test_setup_drive_is_stored_but_deliver_refuses(self):
        code, _, err = run(["setup", "--dest", "drive"], self.env)
        self.assertEqual(code, 0)
        self.root.mkdir()
        code, _, err = run(self.args(), self.env)
        self.assertEqual(code, 3)
        self.assertIn("not available yet", err)


if __name__ == "__main__":
    unittest.main()
