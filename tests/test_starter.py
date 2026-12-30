"""The starter's own tests. Run: python3 -m unittest discover tests

They install the starter in throwaway projects and check what it stops and what it lets through.
Needs git, node and npm. The code-scan and GitHub-setup tests also need semgrep and zizmor on the PATH
(pip install -r files/.starter/tools.txt).
"""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
FILES = REPO / "files"
PW = "pass" + "word"  # split, so this file doesn't look like a leak itself
FAKE = "hunter" + "2"


def run(*args, cwd, ok=None, env=None, stdin=None):
    r = subprocess.run(args, cwd=cwd, text=True, capture_output=True, input=stdin, env={**os.environ, **(env or {})})
    if ok is not None and (r.returncode == 0) != ok:
        raise AssertionError(f"{args} answered {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def git(*args, cwd, ok=True):
    return run("git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args, cwd=cwd, ok=ok)


class Case(unittest.TestCase):
    def folder(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        return pathlib.Path(d.name).resolve()

    def write(self, root, files):
        for name, text in files.items():
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)


class Installed(Case):
    """One project with the starter installed, shared by the tests that only try commits and commands."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.project = pathlib.Path(cls.tmp.name).resolve()
        cls.setup = run("sh", str(REPO / "setup.sh"), ".", cwd=cls.project, ok=True)
        git("add", "-A", cwd=cls.project)
        git("commit", "-qm", "start", cwd=cls.project)


class Setup(Installed):
    def test_says_pass_and_does_not_overclaim(self):
        self.assertIn("PASS", self.setup.stdout)
        self.assertNotIn("can't skip", self.setup.stdout)

    def test_keeps_secrets_out_of_git(self):
        self.assertIn(".env\n", (self.project / ".gitignore").read_text())

    def test_records_its_version(self):
        self.assertRegex((self.project / ".starter/VERSION").read_text(), r"^\d+\.\d+\.\d+\n$")

    def test_never_overwrites(self):
        d = self.folder()
        self.write(d, {".gitleaks.toml": "mine"})
        r = run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=False)
        self.assertIn(".gitleaks.toml", r.stderr)
        self.assertEqual((d / ".gitleaks.toml").read_text(), "mine")
        self.assertFalse((d / ".githooks").exists())

    def test_keeps_a_team_s_own_claude_md_and_dependabot_file(self):
        d = self.folder()
        self.write(d, {"CLAUDE.md": "ours", ".github/dependabot.yml": "version: 2\n"})
        r = run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=True)
        self.assertEqual((d / "CLAUDE.md").read_text(), "ours")
        self.assertEqual((d / ".github/dependabot.yml").read_text(), "version: 2\n")
        self.assertIn(".github/dependabot.yml", r.stdout)

    def test_self_test_fails_when_the_check_is_off(self):
        d = self.folder()
        run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=True)
        git("config", "--unset", "core.hooksPath", cwd=d)
        self.assertIn("FAIL", run("sh", ".starter/self-test.sh", cwd=d, ok=False).stderr)


class Passwords(Installed):
    def stopped(self, text, name="t.txt"):
        (self.project / name).write_text(text + "\n")
        git("add", name, cwd=self.project)
        r = git("commit", "-qm", "try", cwd=self.project, ok=None)
        if r.returncode:
            git("reset", "-q", cwd=self.project)
        (self.project / name).unlink()
        return r.returncode != 0

    def test_stops(self):
        cases = [
            (f'{PW} = "{FAKE}"', "a.py"),
            (f'config["{PW}"] = "{FAKE}2"', "a.py"),
            (f'{PW}: str = "{FAKE}"', "a.py"),
            (f'{PW} := "{FAKE}"', "a.go"),
            (f"'{PW}' => '{FAKE}'", "a.php"),
            (f'const {PW}: string = "{FAKE}"', "a.ts"),
            (f'"{PW}": "{FAKE}"', "a.json"),
            (f"{PW} = `{FAKE}`", "a.js"),
            (f'{PW} = "${{PW:-{FAKE}}}"', "a.sh"),
            (f'DB = "postgres://app:{FAKE}@db.example.com:5432/app"', "a.py"),
            (f"DATABASE_URL=mongodb+srv://app:{FAKE}x@cluster0.example.net/app", "a.txt"),
            (f'const p = process.env.DB_{PW.upper()} || "{FAKE}x"', "a.js"),
            (f'const p = process.env.{PW.upper()} ?? "{FAKE}x"', "a.ts"),
            (f'p = os.environ.get("{PW.upper()}", "{FAKE}x")', "a.py"),
            (f'p = os.getenv("DB_{PW.upper()}", "{FAKE}x")', "a.py"),
            (f"{PW}: {FAKE}x", "a.yml"),
            (f"db_{PW}={FAKE}x", "a.ini"),
        ]
        for text, name in cases:
            with self.subTest(text):
                self.assertTrue(self.stopped(text, name))

    def test_lets_through(self):
        cases = [
            (f'typeof {PW} === "string"', "a.js"),
            (f'{PW} = os.environ["{PW.upper()}"]', "a.py"),
            (f"const {PW} = process.env.{PW.upper()}", "a.js"),
            (f"{PW} = `${{process.env.{PW.upper()}}}`", "a.js"),
            (f'POSTGRES_{PW.upper()}: "${{POSTGRES_{PW.upper()}:-}}"', "a.yml"),
            (f"{PW}: string", "a.ts"),
            (f"  {PW}: string", "a.yml"),
            (f'fields = ["{PW}", "username"]', "a.py"),
            (f'errors.{PW} = "required"', "a.js"),
            (f'labels = {{ {PW}: "Password" }}', "a.js"),
            (f'{{ {PW}: "current-{PW}" }}', "a.js"),
            (f'{PW}: "auth.{PW}.label"', "a.js"),
            (f"  {PW}: Lösenord", "a.yml"),
            (f"  {PW}: ${{{{ secrets.DB }}}}", "a.yml"),
            ("postgres://postgres:postgres@localhost:5432/app", "a.txt"),
            ("postgres://USER:PASSWORD@host:5432/app", "a.txt"),
            ("postgres://app:${DB_PW}@db.example.com/app", "a.txt"),
            ("see https://example.com:8080/a@b", "a.txt"),
        ]
        for text, name in cases:
            with self.subTest(text):
                self.assertFalse(self.stopped(text, name))


class Guard(Installed):
    def answer(self, command):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
        return run("sh", ".claude/hooks/guard.sh", cwd=self.project, stdin=payload).returncode

    def test_blocks(self):
        for c in [
            "cat .env", 'cat ".env"', "cp .env x", "cp .env.example .env; cat .env", "echo .env >> .gitignore; cat .env",
            'git commit -m "$(cat .env)"', "git commit -m \"$(cat <<'EOF'\nhi\nEOF\n)\" && cat .env",
            'git commit -m ".env" && cat .env', "git push -uf origin main", "git push origin main \\\n  --force",
            "git commit \\\n -n -m x", "git push -f", "git push --force", "git push origin +main", "git commit -nm x",
            "git commit --no-verify -m x", "grep -r KEY .", "source .env", "git config core.hooksPath x", "cat .env.staging",
            "echo X=1 >> .env", 'git add . && git commit -m "a" && source .env',
            "rm -rf .githooks", "rm .gitleaks.toml", "mv .claude .old", 'rm -rf "./.starter"', "echo x > .githooks/pre-commit",
            "echo x >> .gitleaks.toml", "sed -i 's/a/b/' .github/workflows/checks.yml", "cd x && rm -r .github",
            "chmod -x .githooks/pre-commit", "cp /tmp/x .claude/settings.json", "echo x | tee .claude/settings.json",
            "git rm -r .githooks", "git checkout HEAD~3 -- .githooks/pre-commit", "git restore --source x .claude",
            "touch .env && cat .env", "ls .env; source .env", "node --env-file=.env a.js && cat .env",
        ]:
            with self.subTest(c):
                self.assertEqual(self.answer(c), 2)

    def test_allows(self):
        for c in [
            "git status", 'echo ".env" >> .gitignore', "echo '.env' >> .gitignore", 'printf ".env\\n" >> .gitignore',
            "cp .env.example .env", "cp .env.example .env && npm i", "git push -u origin main\ntail -f x",
            "git push --follow-tags", 'git commit -m "explain .env setup"', 'git commit -am "a -n note about .env"',
            "git commit -m 'hide .env'", 'git commit -m "x" -m "about .env"',
            "git commit -m \"$(cat <<'EOF'\nKeep .env out of git\n\nmore\nEOF\n)\"", 'git add -A && git commit -m "hide .env"',
            "git commit -m x\ngit log -n 3", "grep -r --exclude='.env*' KEY .", "cat .env.example",
            "sh .starter/self-test.sh", "sh .starter/protect-main.sh 1", "cat .github/workflows/checks.yml",
            "git add .github .claude", 'git commit -m "rm the old .github file"', "ls -la .claude > /tmp/list.txt",
            "rm -rf build && ls .starter", "git diff .githooks",
            "node --env-file=.env app.js", "docker compose --env-file .env up", "ls -la .env", "touch .env", "test -f .env && echo yes",
            # Merging and deploying are the person's choice, so the starter leaves them alone.
            "gh pr merge 3 --squash", "git merge feature", "vercel --prod", "npx wrangler deploy", "npm publish",
        ]:
            with self.subTest(c):
                self.assertEqual(self.answer(c), 0)


class CheckChange(Case):
    """What a pull request changes: weakened checks, deleted tests, code without tests."""

    def judge(self, files, message="change", delete=(), rename=None):
        d = self.folder()
        git("init", "-q", cwd=d)
        self.write(d, {"app.py": "x = 1\n", "tests/test_app.py": "def test_x():\n    assert True\n", "README.md": "hi\n"})
        git("add", "-A", cwd=d)
        git("commit", "-qm", "before", cwd=d)
        self.write(d, files)
        for f in delete:
            (d / f).unlink()
        if rename:
            (d / rename[0]).rename(d / rename[1])
        git("add", "-A", cwd=d)
        git("commit", "-qm", message, cwd=d)
        return run("sh", str(FILES / ".starter/check-change.sh"), "HEAD^1", "HEAD", cwd=d)

    def test_code_with_a_test_passes(self):
        r = self.judge({"app.py": "x = 2\n", "tests/test_app.py": "def test_x():\n    assert 2\n"})
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_code_without_a_test_fails(self):
        for f in ["app.py", "src/page.tsx", "backend/main.go"]:
            with self.subTest(f):
                r = self.judge({f: "x = 2\n"})
                self.assertEqual(r.returncode, 1)
                self.assertIn(f, r.stdout)

    def test_a_text_file_in_the_test_folder_is_not_a_test(self):
        self.assertEqual(self.judge({"app.py": "x = 2\n", "tests/notes.txt": "hi\n"}).returncode, 1)

    def test_no_test_needed_for_text_settings_and_packages(self):
        for f in ["README.md", "package-lock.json", "style.css", "requirements.txt"]:
            with self.subTest(f):
                self.assertEqual(self.judge({f: "x\n"}).returncode, 0)

    def test_weakened_checks_fail(self):
        skip = "sk" + "ip"
        for f, line in [
            ("a.test.js", f"it.{skip}('x', () => {{}})"), ("a.test.js", "describe.only('x', () => {})"), ("a.test.js", "xit('x', f)"),
            ("tests/test_app.py", f"@pytest.mark.{skip}\ndef test_x(): pass"), ("tests/test_app.py", f"@unittest.{skip}('later')\ndef test_y(): pass"),
            ("a.py", "x = 'abc'  # gitleaks" + ":allow"), ("a.py", "eval(x)  # nosem" + "grep"),
            (".github/workflows/checks.yml", "        continue-on-error: true"), (".githooks/pre-commit", "check || true"),
            ("package.json", '{"scripts": {"test": "jest --passWithNoTests"}}'), ("release.sh", "git commit --no-ver" + "ify -m x"),
        ]:
            with self.subTest(line):
                r = self.judge({f: line + "\n", "tests/test_other.py": "def test_z(): assert True\n"})
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(f, r.stdout)

    def test_ordinary_lines_are_not_weakened_checks(self):
        r = self.judge({"app.py": "skip = 3\nlist.only = 1\nexit(0)\n", "tests/test_app.py": "def test_skip_button():\n    assert 1\n", "notes.md": "use --no-ver" + "ify never\n"})
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_deleted_test_file_fails_but_a_moved_one_passes(self):
        self.assertEqual(self.judge({}, delete=["tests/test_app.py"]).returncode, 1)
        self.assertEqual(self.judge({}, rename=("tests/test_app.py", "tests/test_main.py")).returncode, 0)

    def test_a_written_reason_turns_red_into_a_warning(self):
        r = self.judge({"app.py": "x = 2\n"}, message="Tidy up\n\nCheck-exception: only renames a variable")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("only renames a variable", r.stdout)
        self.assertEqual(self.judge({"app.py": "x = 2\n"}, message="Tidy up\n\nCheck-exception:").returncode, 1)

    def test_a_changed_safety_file_is_pointed_out(self):
        r = self.judge({".github/workflows/checks.yml": "name: Checks\n"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("::warning::", r.stdout)
        self.assertIn(".github/workflows/checks.yml", r.stdout)


class RunTests(Case):
    def outcome(self, files):
        d = self.folder()
        self.write(d, files)
        shutil.copytree(FILES / ".starter", d / ".starter")
        r = run("sh", ".starter/run-tests.sh", cwd=d)
        return r.returncode, r.stdout + r.stderr

    def test_nothing_to_test_says_so(self):
        code, out = self.outcome({"a.txt": "x"})
        self.assertEqual(code, 0)
        self.assertIn("no tests", out)

    def test_the_npm_placeholder_is_not_a_test(self):
        code, out = self.outcome({"package.json": '{"scripts": {"test": "echo \\"Error: no test specified\\" && exit 1"}}'})
        self.assertEqual(code, 0)
        self.assertIn("no tests", out)

    def test_npm_scripts(self):
        for name in ["test", "lint", "typecheck"]:
            with self.subTest(name):
                self.assertNotEqual(self.outcome({"package.json": json.dumps({"scripts": {name: "exit 1"}})})[0], 0)
                self.assertEqual(self.outcome({"package.json": json.dumps({"scripts": {name: "exit 0"}})})[0], 0)

    def test_a_failure_in_a_subfolder_is_red(self):
        self.assertNotEqual(self.outcome({"web/package.json": '{"scripts": {"test": "exit 1"}}', "package.json": '{"scripts": {"test": "exit 0"}}'})[0], 0)
        self.assertNotEqual(self.outcome({"api/requirements.txt": "", "api/test_a.py": "def test_a(): assert False\n"})[0], 0)

    def test_python(self):
        self.assertEqual(self.outcome({"test_a.py": "def test_a(): assert True\n"})[0], 0)
        self.assertNotEqual(self.outcome({"tests/test_a.py": "def test_a(): assert False\n"})[0], 0)


class ProtectMain(Case):
    """Asks GitHub to refuse red changes. A stand-in for GitHub's gh command answers here."""

    def ask(self, gh, *args):
        d = self.folder()
        self.write(d, {"bin/gh": "#!/bin/sh\n" + gh})
        (d / "bin/gh").chmod(0o755)
        return run("sh", str(FILES / ".starter/protect-main.sh"), *args, cwd=d, env={"PATH": f"{d}/bin:{os.environ['PATH']}", "OUT": str(d / "sent")}), d

    GOOD = """case "$*" in
  "repo view"*) echo "me/app main" ;;
  *"/rulesets --jq"*|*"/rulesets?"*) ;;
  *"rules/branches/main"*) printf 'pull_request\\nrequired_status_checks\\nnon_fast_forward\\ndeletion\\n' ;;
  *) cat > "$OUT" ;;
esac
"""

    def test_sends_the_rules_and_reads_them_back(self):
        r, d = self.ask(self.GOOD, "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        sent = json.loads((d / "sent").read_text())
        rules = {x["type"]: x.get("parameters") for x in sent["rules"]}
        self.assertEqual(sent["enforcement"], "active")
        self.assertEqual(rules["pull_request"]["required_approving_review_count"], 1)
        self.assertEqual(rules["required_status_checks"]["required_status_checks"][0]["context"], "checks")
        self.assertIn("non_fast_forward", rules)
        self.assertIn("ON", r.stdout)

    def test_does_not_claim_success_when_github_did_not_keep_a_rule(self):
        r, _ = self.ask(self.GOOD.replace("required_status_checks\\n", ""))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("NOT ON", r.stderr)

    def test_says_plainly_when_the_plan_does_not_allow_it(self):
        r, _ = self.ask(self.GOOD.replace('cat > "$OUT"', 'echo "Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)" >&2; exit 1'))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("paid", r.stderr)

    def test_refuses_a_strange_number(self):
        self.assertNotEqual(self.ask(self.GOOD, "lots")[0].returncode, 0)


class CodeRules(Case):
    def test_finds_the_mistakes_ai_built_apps_make(self):
        d = self.folder()
        self.write(d, {
            "bad/a.ts": "const k = process.env.NEXT_PUBLIC_SUPABASE_SERVICE_ROLE_KEY\n",
            "bad/b.js": "const k = import.meta.env.VITE_STRIPE_SECRET_KEY\n",
            "bad/off.sql": "alter table notes disable row level security;\n",
            "bad/open.sql": "create policy p on notes for all using (true);\n",
            "bad/firestore.rules": "match /{d=**} { allow read, write: if true; }\n",
            "bad/supabase/migrations/1.sql": "create table notes (id int);\n",
            "good/a.ts": "const k = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY; const s = process.env.STRIPE_SECRET_KEY\n",
            "good/ok.sql": "create policy p on notes for select using (true);\ncreate policy q on notes for all using (auth.uid() = owner);\n",
            "good/firestore.rules": "match /{d=**} { allow read, write: if request.auth.uid == d; }\n",
            "good/supabase/migrations/1.sql": "create table notes (id int);\nalter table notes enable row level security;\n",
        })
        r = run("semgrep", "scan", "--config", str(FILES / ".starter/code-rules.yml"), "--metrics=off", "--disable-version-check", "--json", "--no-git-ignore", ".", cwd=d)
        found = sorted({x["path"] for x in json.loads(r.stdout)["results"]})
        self.assertEqual(found, ["bad/a.ts", "bad/b.js", "bad/firestore.rules", "bad/off.sql", "bad/open.sql", "bad/supabase/migrations/1.sql"])


class GitHubSetup(Case):
    def test_zizmor_finds_nothing_in_the_starter_s_own_setup(self):
        run("zizmor", "--offline", "--no-progress", str(FILES / ".github"), cwd=REPO, ok=True)

    def test_every_action_and_download_is_pinned(self):
        text = (FILES / ".github/workflows/checks.yml").read_text()
        for line in text.splitlines():
            if "uses:" in line:
                self.assertRegex(line, r"@[0-9a-f]{40} # v")
        self.assertEqual(text.count("curl "), text.count("sha256sum -c"))
        self.assertIn("--require-hashes", text)


class Download(Case):
    def test_the_zip_holds_exactly_these_files(self):
        with zipfile.ZipFile(REPO / "devsecops-starter.zip") as z:
            inside = {n[len("starter/"):]: z.read(n) for n in z.namelist() if not n.endswith("/")}
        want = {str(p.relative_to(REPO)): p.read_bytes() for p in [REPO / "README.md", REPO / "LICENSE", REPO / "setup.sh", *FILES.rglob("*")] if p.is_file()}
        self.assertEqual(sorted(inside), sorted(want))
        self.assertEqual([n for n in want if want[n] != inside[n]], [])


if __name__ == "__main__":
    unittest.main()
