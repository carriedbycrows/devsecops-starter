"""The starter's own tests. Run: python3 -m unittest discover tests

They install the starter in throwaway projects and check what it stops and what it lets through.
Needs git, node and npm. The code-scan and GitHub-setup tests also need semgrep and zizmor on the PATH
(pip install -r files/.starter/tools.lock).
"""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import time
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

    def test_formatters_and_linters_leave_the_starter_s_files_alone(self):
        d = self.folder()
        self.write(d, {".prettierignore": "dist"})
        run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=True)
        got = (d / ".prettierignore").read_text().splitlines()
        self.assertEqual(got[0], "dist")
        ours = {str(p.relative_to(FILES)) for p in FILES.rglob("*") if p.suffix in (".yml", ".json", ".md")} | {".starter/README.md"}
        self.assertEqual([f for f in ours if not any(f == line or f.startswith(line) for line in got[1:])], [])
        self.assertEqual([p for p in FILES.rglob("*.py")], [], "a project's own Python linter would read it")

    def test_hooks_for_all_projects_stop_the_setup_before_it_adds_anything(self):
        d = self.folder()
        self.write(d, {"home/.gitconfig": "[core]\n hooksPath = /somewhere/hooks\n"})
        (d / "p").mkdir()
        r = run("sh", str(REPO / "setup.sh"), ".", cwd=d / "p", ok=False, env={"HOME": str(d / "home")})
        self.assertIn("git config core.hooksPath .githooks", r.stderr)
        self.assertEqual(list((d / "p").iterdir()), [])

    def test_records_its_version(self):
        self.assertRegex((self.project / ".starter/VERSION").read_text(), r"^\d+\.\d+\.\d+\n$")

    def test_never_overwrites(self):
        d = self.folder()
        self.write(d, {".gitleaks.toml": "mine"})
        r = run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=False)
        self.assertIn(".gitleaks.toml", r.stderr)
        self.assertEqual((d / ".gitleaks.toml").read_text(), "mine")
        self.assertFalse((d / ".githooks").exists())

    def test_adds_its_limits_to_a_team_s_own_claude_settings(self):
        d = self.folder()
        own = {"model": "opus", "permissions": {"allow": ["Bash(npm test)"], "deny": ["Read(./x)"]}, "hooks": {"Stop": [{"hooks": []}]}}
        self.write(d, {".claude/settings.json": json.dumps(own)})
        r = run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=True)
        got = json.loads((d / ".claude/settings.json").read_text())
        self.assertEqual((got["model"], got["permissions"]["allow"], got["hooks"]["Stop"]), ("opus", ["Bash(npm test)"], [{"hooks": []}]))
        self.assertIn("Read(./x)", got["permissions"]["deny"])
        self.assertIn("Read(**/.env)", got["permissions"]["deny"])
        self.assertIn("guard.sh", json.dumps(got["hooks"]["PreToolUse"]))
        self.assertIn(".claude/settings.json", r.stdout)

    def test_leaves_settings_it_cannot_read_alone(self):
        d = self.folder()
        self.write(d, {".claude/settings.json": "{ // a comment\n}"})
        run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=False)
        self.assertEqual((d / ".claude/settings.json").read_text(), "{ // a comment\n}")
        self.assertFalse((d / ".starter").exists())

    def leak(self, d):
        (d / "bad.py").write_text(f'{PW} = "{FAKE}"\n')
        git("add", "bad.py", cwd=d)
        return git("commit", "-qm", "bad", cwd=d, ok=None).returncode != 0

    def test_works_next_to_a_team_s_own_hooks(self):
        for where, setting in [(".husky/pre-commit", ".husky/_"), ("web/.husky/pre-commit", "web/.husky/_"), ("hooks/pre-commit", "hooks"), (".git/hooks/pre-commit", None)]:
            with self.subTest(where):
                d = self.folder()
                git("init", "-q", cwd=d)
                self.write(d, {where: "#!/bin/sh\ntouch ran\n"})
                (d / where).chmod(0o755)
                if setting:
                    git("config", "core.hooksPath", setting, cwd=d)
                if where.endswith(".husky/pre-commit"):  # what Husky itself puts there
                    self.write(d, {f"{setting}/pre-commit": '#!/bin/sh\nsh -e "$(dirname "$0")/../pre-commit"\n'})
                    (d / setting / "pre-commit").chmod(0o755)
                r = run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=False)
                self.assertIn("--with-my-hooks", r.stderr)
                self.assertFalse((d / ".starter").exists())
                run("sh", str(REPO / "setup.sh"), ".", "--with-my-hooks", cwd=d, ok=True)
                self.assertTrue(self.leak(d))
                git("rm", "-q", "--cached", "bad.py", cwd=d)
                self.write(d, {"ok.py": "x = 1\n"})
                git("add", "ok.py", cwd=d)
                git("commit", "-qm", "ok", cwd=d)
                self.assertTrue((d / "ran").exists(), "their own hook still runs")
                run("sh", ".starter/install-scanner.sh", cwd=d, ok=True)
                self.assertEqual(git("config", "core.hooksPath", cwd=d, ok=None).stdout.strip(), setting or "")

    def test_a_new_computer_keeps_its_own_hooks_too(self):
        two = self.folder() / "copy"
        git("clone", "-q", str(self.project), str(two), cwd=self.project)
        self.write(two, {".git/hooks/pre-commit": "#!/bin/sh\ntouch ran\n"})  # as "pre-commit install" does
        (two / ".git/hooks/pre-commit").chmod(0o755)
        r = run("sh", ".starter/install-scanner.sh", cwd=two, ok=False)
        self.assertIn("--with-my-hooks", r.stderr)
        self.assertEqual(git("config", "core.hooksPath", cwd=two, ok=None).stdout, "")
        run("sh", ".starter/install-scanner.sh", "--with-my-hooks", cwd=two, ok=True)
        self.assertTrue(self.leak(two))
        git("rm", "-q", "--cached", "bad.py", cwd=two)
        git("commit", "-q", "--allow-empty", "-m", "ok", cwd=two)
        self.assertTrue((two / "ran").exists())

    def test_works_in_a_second_working_folder(self):
        d = self.folder()
        run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=True)
        git("add", "-A", cwd=d)
        git("commit", "-qm", "start", cwd=d)
        git("worktree", "add", "-q", "../" + d.name + "-two", cwd=d)
        two = d.parent / (d.name + "-two")
        self.addCleanup(shutil.rmtree, two)
        self.write(two, {"ok.py": "x = 1\n"})
        git("add", "ok.py", cwd=two)
        git("commit", "-qm", "ok", cwd=two)
        self.assertTrue(self.leak(two))

    def test_a_new_computer_is_told_that_the_check_is_off(self):
        two = self.folder() / "copy"
        git("clone", "-q", str(self.project), str(two), cwd=self.project)
        r = run("sh", ".starter/is-on.sh", cwd=two, ok=False)
        self.assertIn("install-scanner.sh", r.stdout)
        self.assertEqual(run("sh", ".starter/is-on.sh", cwd=self.project, ok=True).stdout, "")
        self.assertIn("is-on.sh", (FILES / ".claude/settings.json").read_text())

    def test_self_test_fails_when_claude_s_guard_is_not_connected(self):
        d = self.folder()
        run("sh", str(REPO / "setup.sh"), ".", cwd=d, ok=True)
        (d / ".claude/settings.json").write_text("{}")
        self.assertIn("FAIL", run("sh", ".starter/self-test.sh", cwd=d, ok=False).stderr)

    def test_works_for_someone_who_signs_commits(self):
        d = self.folder()
        self.write(d, {"home/.gitconfig": "[commit]\n gpgsign = true\n[user]\n signingkey = nothing\n"})
        (d / "p").mkdir()
        run("sh", str(REPO / "setup.sh"), ".", cwd=d / "p", ok=True, env={"HOME": str(d / "home")})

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
        self.write(self.project, {name: text + "\n"})
        git("add", name, cwd=self.project)
        r = git("commit", "-qm", "try", cwd=self.project, ok=None)
        if r.returncode:
            git("reset", "-q", cwd=self.project)
        (self.project / name).unlink()
        return r.returncode != 0

    def test_only_a_reason_on_the_line_itself_lets_a_made_up_password_through(self):
        line = f'{PW} = "{FAKE}"'
        for text, message, want in [(line, "try\n\nCheck-exception: the person said yes", 1), (line + "  # gitleaks:allow reason: made up", "try", 0)]:
            with self.subTest(message=message, text=text):
                self.write(self.project, {"a.py": text + "\n"})
                git("add", "a.py", cwd=self.project)
                r = git("commit", "-qm", message, cwd=self.project, ok=None)
                self.assertEqual(r.returncode, want, r.stderr)
        # Claude has to know this, or it offers a way out that doesn't work.
        self.assertIn("gitleaks:allow reason:", (self.project / ".claude/rules/way-of-working.md").read_text())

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
            (f"{PW}: {FAKE}x # main database", "a.yml"),
            (f"export DB_{PW.upper()}={FAKE}x", "a.sh"),
            (f"ENV DB_{PW.upper()}={FAKE}x", "Dockerfile"),
            (f'DB_PASS = "{FAKE}x"', "a.py"),
            (f'{{ user: "app", pass: "{FAKE}x" }}', "a.js"),
            ('JWT_SECRET = "mysuper' + 'secret123"', "a.py"),
            ('client_secret: "s3cr3t' + 'value99"', "a.js"),
            (f"  POSTGRES_{PW.upper()}: ${{POSTGRES_{PW.upper()}:-{FAKE}x}}", "a.yml"),
            (f'export DB_{PW.upper()}="${{DB_{PW.upper()}:-{FAKE}x}}"', "a.sh"),
            ('const s = process.env.JWT_SECRET || "s3cr3t' + 'value99"', "a.js"),
            ('s = os.environ.get("SECRET_KEY", "s3cr3t' + 'value99")', "a.py"),
            (f'"Default": "Server=db.example.com;User Id=app;{PW.title()}={FAKE}x;"', "a.json"),
            (f"create user app with {PW} '{FAKE}x';", "a.sql"),
            (f"CREATE USER 'app'@'%' IDENTIFIED BY '{FAKE}x';", "a.sql"),
            (f'"source": ["{PW} = \\"{FAKE}x\\"\\n"]', "a.ipynb"),
            ("      JWT_SECRET: superkey" + "jwt123", "compose.yml"),
            ("      SMTP_PASS: Sommar" + "2024", "compose.yml"),
            ("export DB_PASS=Sommar" + "2024", "deploy.sh"),
        ]
        for text, name in cases:
            with self.subTest(text):
                self.assertTrue(self.stopped(text, name))

    def test_git_settings_cannot_hide_a_password(self):
        self.write(self.project, {".gitattributes": "*.py binary\n"})
        self.addCleanup((self.project / ".gitattributes").unlink)
        self.assertTrue(self.stopped(f'{PW} = "{FAKE}"', "a.py"))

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
            (f'forgotP{PW[1:]}: "/forgot-{PW}"', "a.ts"),
            (f'resetP{PW[1:]}: "/auth/reset"', "a.ts"),
            (f'CHANGE_{PW.upper()} = "CHANGE_{PW.upper()}"', "a.ts"),
            (f"WRONG_{PW.upper()} = 'auth/wrong-{PW}'", "a.ts"),
            (f'"{PW}": "Lösenord"', "sv.json"),
            (f'"{PW}": "Contraseña"', "es.json"),
            (f'{{"{PW}": "test{PW[:4]}"}}', "tests/a.py"),
            (f'{PW} = "example123"', "src/login.test.ts"),
            ('secret = "my-secret-name"', "a.py"),
            (f"  POSTGRES_{PW.upper()}: ${{POSTGRES_{PW.upper()}:-postgres}}", "a.yml"),
            (f"  POSTGRES_{PW.upper()}: ${{POSTGRES_{PW.upper()}:?set this first}}", "a.yml"),
            ('const s = process.env.JWT_SECRET || ""', "a.js"),
            ("  secret: my-app-settings", "a.yml"),
            ("JWT_SECRET=change-me-to-32-characters", ".env.example"),
            ("NEXTAUTH_SECRET=your-32-character-secret-here", ".env.example"),
            ("SMTP_PASS=your-app-" + PW + "-16", ".env.example"),
            (f"DB_{PW.upper()}=your_{PW}_123", ".env.example"),
            ("  JWT_SECRET: dummy-secret-1", ".github/workflows/ci.yml"),
            ("  JWT_SECRET: test-secret-1", ".github/workflows/ci.yml"),
            ("  API_SECRET: arn:aws:secretsmanager:eu-north-1:123456789012:secret:shop", "a.yml"),
            ("  JWT_SECRET: /run/secrets/jwt1", "a.yml"),
            (f"resetP{PW[1:]}: `${{base}}/auth/reset`", "a.ts"),
            (f'{PW}: "<{PW}>"', "a.yml"),
            (f"{PW}: 'input[name=\"{PW}\"]'", "a.ts"),
            ("DATABASE_URL=postgresql://postgres:[YOUR-PASSWORD]@db.abc.supabase.co:5432/postgres", ".env.example"),
            ('const s = config.secretName || "my-secret-name"', "a.js"),
            (f"a=1;{PW}=getValue(form1);", "a.js"),
            (f"alter table users add column {PW} text default 'x';", "a.sql"),
            (f'"source": ["errors.{PW} = \\"required\\"\\n"]', "a.ipynb"),
            ("PASS: normal code goes through", "a.txt"),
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
            "git commit --no-verify -m x", "source .env", "git config core.hooksPath x", "cat .env.staging",
            "echo X=1 >> .env", 'git add . && git commit -m "a" && source .env',
            "rm -rf .githooks", "rm .gitleaks.toml", "mv .claude .old", 'rm -rf "./.starter"', "echo x > .githooks/pre-commit",
            "echo x >> .gitleaks.toml", "sed -i 's/a/b/' .github/workflows/checks.yml", "cd x && rm -r .github",
            "chmod -x .githooks/pre-commit", "cp /tmp/x .claude/settings.json", "echo x | tee .claude/settings.json",
            "git rm -r .githooks", "git checkout HEAD~3 -- .githooks/pre-commit", "git restore --source x .claude",
            "sed -i 's|v4|v5|' .github/workflows/checks.yml", "sed -i 's/a/b/;s/c/d/' .github/workflows/checks.yml",
            "cd .githooks && rm pre-commit", "cd .github/workflows && sed -i 's/a/b/' checks.yml", "find .githooks -delete",
            "find .starter -name '*.sh' -exec rm {} +", "git push origin '+main'", 'git push origin "+main"',
            "echo 'a.py:plain:1' >> .gitleaksignore", "printf x > osv-scanner.toml", "echo x > web/osv-scanner.toml", "rm zizmor.yml",
            "HUSKY=0 git commit -m x", "sed -i '1d' .husky/pre-commit",
            "git config --unset core.hooksPath", "git config core.hooksPath ''", "git config core.hooksPath && git config core.hooksPath x",
            "git config --local core.hooksPath /dev/null", "git -c core.hooksPath=/dev/null commit -m x", "echo x | xargs git config core.hooksPath",
            "git config core.hooksPath \\\n /dev/null", "git config set core.hooksPath x", "git config --global core.hooksPath ~/hooks",
            "touch .env && cat .env", "ls .env; source .env", "node --env-file=.env a.js && cat .env",
        ]:
            with self.subTest(c):
                self.assertEqual(self.answer(c), 2)

    def test_a_wide_search_is_blocked_only_where_it_would_print_secrets(self):
        self.write(self.project, {"web/.env.local": "A=1\n", "src/a.ts": "x\n"})
        self.addCleanup((self.project / "web/.env.local").unlink)
        for c, want in [("grep -r KEY .", 2), ("grep -rn KEY", 2), ("grep -rn KEY web | head", 2), ("grep -rn KEY src", 0), ("grep -rn KEY src/ | head", 0)]:
            with self.subTest(c):
                self.assertEqual(self.answer(c), want)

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
            "rm -rf build && ls .starter", "git diff .githooks", "cat .gitleaksignore osv-scanner.toml", "cat .husky/pre-commit",
            "git push --force-with-lease", "cp .env.sample .env", "git rm --cached .env", 'gh pr create --title "x" --body "Explains .env"',
            "find .github -name '*.yml'", "cd .github && ls", "sed -i 's|a|b|' src/app.ts",
            "git config core.hooksPath", "git config --get core.hooksPath", "git config get core.hooksPath 2>/dev/null",
            "git status; git config --local core.hooksPath || echo none", 'echo "$(git config core.hooksPath)"', "git -C web config core.hookspath | cat",
            "node --env-file=.env app.js", "docker compose --env-file .env up", "ls -la .env", "touch .env", "test -f .env && echo yes",
            # Merging and deploying are the person's choice, so the starter leaves them alone.
            "gh pr merge 3 --squash", "git merge feature", "vercel --prod", "npx wrangler deploy", "npm publish",
        ]:
            with self.subTest(c):
                self.assertEqual(self.answer(c), 0)


class CheckChange(Case):
    """What a pull request changes: switched-off checks, deleted tests, code without tests."""

    BEFORE = {
        "app.py": "x = 1\n", "tests/test_app.py": "def test_x():\n    assert True\n", "README.md": "hi\n",
        "package.json": '{"scripts": {"test": "jest", "lint": "eslint .", "build": "x"}}\n',
        ".github/workflows/own.yml": "on: push\n", ".husky/pre-commit": "sh .githooks/pre-commit || exit 1 # Security starter\nnpm test\n",
    }

    def judge(self, files, message="change", delete=(), rename=None, installed=True, env=None, before=None):
        d = self.folder()
        git("init", "-q", cwd=d)
        self.write(d, {**self.BEFORE, **(before or {})})
        if installed:
            shutil.copytree(FILES, d, dirs_exist_ok=True)
        git("add", "-A", cwd=d)
        git("commit", "-qm", "before", cwd=d)
        for name, text in files.items():
            self.write(d, {name: text((d / name).read_text()) if callable(text) else text})
        for f in delete:
            (d / f).unlink()
        if rename:
            (d / rename[0]).rename(d / rename[1])
        git("add", "-A", cwd=d)
        git("commit", "-qm", message, cwd=d)
        return run("sh", str(FILES / ".starter/check-change.sh"), "HEAD^1", "HEAD", cwd=d, env=env)

    def check(self, want, *args, says=None, **kw):
        r = self.judge(*args, **kw)
        self.assertEqual(r.returncode, want, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        if says:
            self.assertIn(says, r.stdout)
        return r

    TEST = {"tests/test_other.py": "def test_z():\n    assert 2\n"}

    def test_code_with_a_test_passes(self):
        self.assertEqual(self.check(0, {"app.py": "x = 2\n", **self.TEST}).stdout, "")

    def test_code_without_a_test_fails(self):
        for f in ["app.py", "src/page.tsx", "backend/main.go"]:
            with self.subTest(f):
                self.check(1, {f: "x = 2\n"}, says=f)

    def test_a_text_file_in_the_test_folder_is_not_a_test(self):
        self.check(1, {"app.py": "x = 2\n", "tests/notes.txt": "hi\n"})

    def test_no_test_needed_for_text_settings_packages_and_database_changes(self):
        for f in ["README.md", "package-lock.json", "style.css", "requirements.txt", "next.config.ts", ".eslintrc.js", "src/button.stories.tsx", "conftest.py", "shop/migrations/0002_x.py", ".github/workflows/deploy.yml"]:
            with self.subTest(f):
                self.check(0, {f: "x\n"})

    def test_a_moved_code_file_needs_no_test(self):
        self.check(0, {}, rename=("app.py", "main.py"))

    def test_knows_tests_in_other_languages(self):
        for code, test in [("Shop.cs", "Shop.Tests/ShopTests.cs"), ("src/main/Shop.java", "src/test/ShopTest.java"), ("Shop.swift", "Tests/ShopTests.swift")]:
            with self.subTest(code):
                self.check(0, {code: "x\n", test: "y\n"})
        self.check(0, {"src/lib.rs": "fn a() {}\n#[test]\nfn b() {}\n"})

    def test_lines_that_switch_a_check_off_fail(self):
        skip = "sk" + "ip"
        for f, line in [
            ("a.test.js", f"it.{skip}('x', () => {{}})"), ("a.test.js", "describe.only('x', () => {})"), ("a.test.js", "xit('x', f)"),
            ("a.test.js", "test.fixme('x', f)"), ("a.test.js", "fit('x', f)"), ("a.test.js", f"test.concurrent.{skip}('x', f)"),
            ("tests/test_app.py", f"@pytest.mark.{skip}\ndef test_x(): pass"), ("tests/test_app.py", f"@unittest.{skip}('later')\ndef test_y(): pass"),
            ("tests/test_app.py", f"def test_y(self): self.{skip}Test('later')"), ("a_test.go", f"t.{skip.title()}(\"later\")"),
            ("a.py", "x = 'abc'  # gitleaks" + ":allow"), ("a.py", "eval(x)  # nosem" + "grep"), ("a.js", "eval(x) // no" + "sem"),
            ("a.ts", "// @ts-no" + "check"), ("a.ts", "/* eslint-dis" + "able */"), ("a.py", "# mypy: ignore-" + "errors"), ("a.py", "# ruff: no" + "qa"),
            ("tests/ATest.php", "$this->markTestSk" + "ipped();"), ("src/test/ATest.java", "@Dis" + "abled"), ("a.test.js", "test('x', { sk" + "ip: true }, f)"),
            (".github/workflows/deploy.yml", "        continue-on-error: true"), (".github/workflows/deploy.yml", "      - run: npm run e2e || true"), ("web/package.json", '{"scripts": {"test": "jest || true"}}'),
            ("web/package.json", '{"scripts": {"test": "jest --passWithNoTests"}}'), ("release.sh", "git commit --no-ver" + "ify -m x"),
        ]:
            with self.subTest(line):
                self.check(1, {f: line + "\n", **self.TEST}, says=f)

    def test_a_reason_on_the_line_is_enough(self):
        self.check(0, {"a.py": "x = 'abc'  # gitleaks" + ":allow reason: made up for the test\n", **self.TEST}, says="made up for the test")
        self.check(1, {"a.py": "x = 'abc'  # gitleaks" + ":allow reason:\n", **self.TEST})
        self.check(1, {"tests/test_app.py": self.BEFORE["tests/test_app.py"] + '@pytest.mark.sk' + 'ip(reason="")\ndef test_y(): pass\n'})
        self.check(0, {"tests/test_app.py": self.BEFORE["tests/test_app.py"] + '@pytest.mark.sk' + 'ipif(WINDOWS, reason="needs a Mac")\ndef test_y(): pass\n'}, says="needs a Mac")

    def test_emptied_checks_fail(self):
        def without(word):
            return lambda text: "".join(line for line in text.splitlines(True) if word not in line)
        for name, files, delete in [
            ("a step removed", {".github/workflows/checks.yml": without("--config p/default")}, []),
            ("a step never runs", {".github/workflows/checks.yml": lambda t: t.replace("cancelled()", "cancelled() && false")}, []),
            ("the workflow deleted", {}, [".github/workflows/checks.yml"]),
            ("the test runner emptied", {".starter/run-tests.sh": "exit 0\n"}, []),
            ("my own tests replace the runner", {".starter/my-tests.sh": "exit 0\n"}, []),
            ("the guard disconnected", {".claude/settings.json": "{}\n"}, []),
            ("the password rules emptied", {".gitleaks.toml": "\n"}, []),
            ("the password check emptied", {".githooks/pre-commit": "exit 0\n"}, []),
            ("code hidden from the code scan", {".semgrepignore": "src/\n"}, []),
            ("the same in a subfolder", {"web/.semgrepignore": "src/\n"}, []),
            ("a password hidden from the password scan", {".gitleaksignore": "a.py:plain-password:1\n"}, []),
            ("a hole hidden from the package scan", {"osv-scanner.toml": "[[IgnoredVulns]]\n"}, []),
            ("the same in a subfolder", {"web/osv-scanner.toml": "[[IgnoredVulns]]\n"}, []),
            ("rules off for the GitHub scan", {".github/zizmor.yml": "rules:\n"}, []),
            ("the same in the top folder", {"zizmor.yml": "rules:\n"}, []),
            ("the judge itself removed", {}, [".github/workflows/safety-net.yml"]),
            ("the judge never runs", {".github/workflows/safety-net.yml": lambda t: t.replace("steps:", "if: false\n    steps:")}, []),
            ("the starter's line taken out of a team's own hook", {".husky/pre-commit": without("Security starter")}, []),
        ]:
            with self.subTest(name):
                self.check(1, files, delete=delete)

    def test_a_test_that_disappears_from_a_file_fails(self):
        one = "def test_x():\n    assert True\n"
        two = one + "\n\ndef test_y():\n    assert True\n"
        before = {"tests/test_app.py": two}
        self.check(1, {"tests/test_app.py": one}, before=before, says="def test_y")
        self.check(1, {"tests/test_app.py": ""}, before=before, says="def test_x")
        self.check(1, {"tests/test_app.py": two.replace("def test_y", "# def test_y")}, before=before, says="def test_y")
        self.check(0, {"tests/test_app.py": two.replace("test_y", "test_z")}, before=before)
        self.check(0, {"tests/test_app.py": one, "tests/test_b.py": two.replace("test_x", "test_z")}, before=before)
        js = "test('a', () => {})\nit('b', () => {})\n"
        self.check(1, {"a.test.ts": "test('a', () => {})\n"}, before={"a.test.ts": js}, says="it('b'")
        self.check(1, {"app.py": "x = 2\n", "tests/test_app.py": two.replace("    assert True\n", "", 1).replace("def test_x():\n", "")}, before=before, says="def test_x")
        tabs = "describe('a', () => {\n\tit('a', () => {})\n\tit('b', () => {})\n})\n"
        self.check(1, {"a.test.ts": tabs.replace("\tit('b', () => {})\n", "")}, before={"a.test.ts": tabs}, says="it('b'")
        self.check(0, {"a.test.ts": tabs}, before={"a.test.ts": tabs.replace("\t", "  ")})
        self.check(0, {"app.py": "x = 2\n", "tests/test_app.py": "def test_x():\n    assert x\n"}, before={"tests/test_app.py": "def test_x():\n    assert x\n    assert y\n"})

    def test_a_silenced_line_is_pointed_out(self):
        self.check(0, {"a.ts": "// eslint-dis" + "able-next-line no-console\nconsole.log(1)\n", **self.TEST}, says="a.ts")
        self.check(0, {"src/routeTree.gen.ts": "/* eslint-dis" + "able */\n// @ts-no" + "check\n", **self.TEST})

    def test_a_moved_file_brings_nothing_new(self):
        off = {"old.ts": "/* eslint-dis" + "able */\n// @ts-no" + "check\n" + "x = 1\n" * 9}
        self.check(0, {}, before=off, rename=("old.ts", "new.ts"))

    def test_a_large_change_is_judged_quickly(self):
        many = "".join(f"it('case {i}', () => {{}})\n" for i in range(3000))
        start = time.monotonic()
        self.check(0, {"a.test.ts": many.replace("case", "example")}, before={"a.test.ts": many})
        self.assertLess(time.monotonic() - start, 8)

    def test_words_that_make_github_skip_the_checks_fail(self):
        self.check(1, {"README.md": "x\n"}, message="Update [skip ci]", says="skip ci")
        self.check(1, {"README.md": "x\n"}, message="Update\n\n\nskip-checks: true", says="skip-checks")

    def test_git_settings_cannot_hide_a_change(self):
        self.check(1, {"a.test.ts": "test.sk" + "ip('x', f)\n"}, before={".gitattributes": "*.ts -diff\n"}, says="a.test.ts")

    def test_the_change_that_installs_the_starter_passes(self):
        d = {str(p.relative_to(FILES)): p.read_text() for p in FILES.rglob("*") if p.is_file()}
        self.check(0, d, installed=False)

    def test_dependabot_s_updates_pass(self):
        def newer(text):
            return text.replace("# v7.0.1", "# v7.0.2").replace("actions/checkout@3d3c", "actions/checkout@4d3c")
        self.check(0, {".github/workflows/checks.yml": newer})
        self.check(1, {".starter/tools.lock": lambda t: t.replace("ruff==0.", "ruff==1.")})  # the scanners change with a new version of the starter
        # Dependabot reads every .txt and .in file in the folders below the top one, .starter included.
        self.assertEqual([p for p in FILES.rglob("*") if p.suffix in (".txt", ".in")], [])

    def test_a_removed_test_or_lint_command_fails(self):
        self.check(1, {"package.json": '{"scripts": {"lint": "eslint .", "build": "x"}}\n'}, says="test")
        self.check(0, {"package.json": '{"scripts": {"test": "jest", "lint": "eslint ."}}\n'})
        self.check(0, {"package.json": '{"scripts": {"test": "echo ok", "lint": "eslint ."}}\n'}, says="echo ok")

    def test_ordinary_lines_are_not_switched_off_checks(self):
        self.check(0, {"app.py": "skip = 3\nlist.only = 1\nmodel.fit(x)\nit.skip(2)\n", "tests/test_app.py": "def test_skip_button():\n    assert model.fit(x)\n", "docs/my notes.md": "use --no-ver" + "ify never\n"})
        self.check(0, {"web/package.json": '{"scripts": {"prepare": "husky || true"}}\n', ".github/workflows/deploy.yml": "      - run: docker stop app || true\n      - run: docker pull app:latest || true\n"})
        self.check(0, {"tests/test_app.py": self.BEFORE["tests/test_app.py"] + "x = 1\n", "a.test.ts": "api.send({ todo: 'Buy milk' }); list({ skip: true })\n", "public/mockServiceWorker.js": "/* eslint-dis" + "able */\n"})

    def test_a_deleted_or_disabled_test_file_fails_but_a_moved_one_passes(self):
        self.check(1, {}, delete=["tests/test_app.py"], says="tests/test_app.py")
        self.check(1, {}, rename=("tests/test_app.py", "tests/test_app.py.disabled"))
        self.check(0, {}, rename=("tests/test_app.py", "tests/test_main.py"))

    def test_a_reason_for_code_without_a_test_does_not_excuse_a_weaker_check(self):
        self.check(0, {"app.py": "x = 2\n"}, message="Tidy up\n\nNo-test: only renames a variable", says="only renames a variable")
        self.check(1, {"app.py": "x = 2\n"}, message="Tidy up\n\nNo-test:", says="No-test: ")
        weaker = {".gitleaks.toml": "\n"}
        self.check(1, {"app.py": "x = 2\n", **weaker}, message="Tidy up\n\nNo-test: only renames a variable", says=".gitleaks.toml")
        self.check(0, weaker, message="Tidy up\n\nCheck-exception: the rules moved", says="the rules moved")
        self.check(1, weaker, message="Tidy up\n\nCheck-exception:", says="Check-exception: ")
        self.check(1, {"app.py": "x = 2\n", **weaker}, message="Tidy up\n\nCheck-exception: the rules moved", says="app.py")

    def test_a_team_can_make_a_missing_test_a_warning(self):
        self.check(0, {"app.py": "x = 2\n"}, env={"CODE_NEEDS_A_TEST": "no"}, says="app.py")
        self.check(1, {"app.py": "x = 2\n", ".gitleaks.toml": "\n"}, env={"CODE_NEEDS_A_TEST": "no"})
        self.assertIn("CODE_NEEDS_A_TEST: yes", (FILES / ".github/workflows/safety-net.yml").read_text())

    def test_a_password_let_through_in_a_text_file_needs_a_reason_too(self):
        self.check(1, {"docs/setup.md": "x = 'abc' <!-- gitleaks" + ":allow -->\n"}, says="docs/setup.md")

    def test_says_when_a_workflow_of_the_project_is_deleted(self):
        self.check(0, {}, delete=[".github/workflows/own.yml"], says=".github/workflows/own.yml")

    def test_strange_text_cannot_hide_or_fake_a_line(self):
        r = self.check(1, {"a.test.js": "it.sk" + "ip('\\c')\n", "::stop-commands::x.py": "x\n", "b.test.js": "it.on" + "ly('x')\n"})
        self.assertIn("b.test.js", r.stdout)
        self.assertNotRegex(r.stdout, r"(?m)^\s*::stop")


class Packages(Case):
    """Known security holes. A stand-in for OSV-Scanner reads them from holes.json."""

    def check(self, before, after, since=True, code=None):
        d = self.folder()
        git("init", "-q", cwd=d)
        answer = f"exit {code}" if code else "grep -q id holes.json && exit 1 || exit 0"
        self.write(d, {"osv": "#!/bin/sh\nfor a in \"$@\"; do last=$a; done\ncd \"$last\" && cat holes.json\n" + answer + "\n"})
        (d / "osv").chmod(0o755)
        for holes in [before, after]:
            found = [{"package": {"name": n, "version": (v or ["1"])[0], "ecosystem": "npm"}, "vulnerabilities": [{"id": i}]} for n, i, *v in holes]
            self.write(d, {"holes.json": json.dumps({"results": [{"source": {"path": "x"}, "packages": found}]})})
            git("add", "-A", cwd=d)
            git("commit", "-q", "--allow-empty", "-m", "x", cwd=d)
        return run("sh", str(FILES / ".starter/check-packages.sh"), str(d / "osv"), *(["HEAD^1"] if since else []), cwd=d)

    def test_only_new_holes_stop_a_change(self):
        old, new = ("left-pad", "GHSA-old"), ("event-stream", "GHSA-new")
        r = self.check([old], [old])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 older", r.stdout)
        r = self.check([old], [old, new])
        self.assertEqual(r.returncode, 1)
        self.assertIn("event-stream", r.stdout)
        self.assertNotIn("left-pad", r.stdout)

    def test_a_newer_version_with_the_same_hole_is_not_new(self):
        self.assertEqual(self.check([("left-pad", "GHSA-old", "1")], [("left-pad", "GHSA-old", "2")]).returncode, 0)

    def test_a_lockfile_that_was_already_broken_can_be_repaired(self):
        d = self.folder()
        git("init", "-q", cwd=d)
        self.write(d, {"osv": "#!/bin/sh\nfor a in \"$@\"; do last=$a; done\ncd \"$last\" && cat holes.json\ngrep -q broken holes.json && exit 127 || exit 0\n"})
        (d / "osv").chmod(0o755)
        for text in ["broken", "{}"]:
            self.write(d, {"holes.json": text})
            git("add", "-A", cwd=d)
            git("commit", "-qm", "x", cwd=d)
        r = run("sh", str(FILES / ".starter/check-packages.sh"), str(d / "osv"), "HEAD^1", cwd=d, ok=True)
        self.assertIn("couldn't read what was there before", r.stdout)

    def test_monday_shows_everything(self):
        self.assertEqual(self.check([], [("left-pad", "GHSA-old")], since=False).returncode, 1)
        self.assertEqual(self.check([], [], since=False).returncode, 0)

    def test_a_scanner_that_could_not_look_is_red(self):
        self.assertNotEqual(self.check([], [], code=127).returncode, 0)


class RunTests(Case):
    def outcome(self, files, env=None):
        d = self.folder()
        self.write(d, files)
        shutil.copytree(FILES / ".starter", d / ".starter", dirs_exist_ok=True)
        r = run("sh", ".starter/run-tests.sh", cwd=d, env=env)
        return r.returncode, r.stdout + r.stderr

    def test_nothing_to_test_says_so(self):
        code, out = self.outcome({"a.txt": "x"})
        self.assertEqual(code, 0)
        self.assertIn("No tests ran", out)

    def test_the_npm_placeholder_is_not_a_test(self):
        code, out = self.outcome({"package.json": '{"scripts": {"test": "echo \\"Error: no test specified\\" && exit 1"}}'})
        self.assertEqual(code, 0)
        self.assertIn("No tests ran", out)

    def test_npm_scripts(self):
        for name in ["test", "lint", "typecheck", "check-types", "test:unit"]:
            with self.subTest(name):
                self.assertNotEqual(self.outcome({"package.json": json.dumps({"scripts": {name: "exit 1"}})})[0], 0)
                self.assertEqual(self.outcome({"package.json": json.dumps({"scripts": {name: "exit 0"}})})[0], 0)

    def test_a_failure_in_a_subfolder_is_red(self):
        self.assertNotEqual(self.outcome({"web/package.json": '{"scripts": {"test": "exit 1"}}', "package.json": '{"scripts": {"test": "exit 0"}}'})[0], 0)
        self.assertNotEqual(self.outcome({"api/requirements.txt": "", "api/test_a.py": "def test_a(): assert False\n"})[0], 0)

    def test_the_project_s_own_install_step_runs(self):
        made = {"scripts": {"postinstall": "echo module.exports=1 > client.js", "test": "node -e \"require('./client.js')\""}}
        self.assertEqual(self.outcome({"package.json": json.dumps(made)})[0], 0)

    def test_says_when_types_are_not_checked(self):
        code, out = self.outcome({"tsconfig.json": "{}", "package.json": '{"scripts": {"test": "exit 0"}}'})
        self.assertEqual(code, 0)
        self.assertIn("types aren't checked", out)

    def test_my_own_tests_replace_the_automatic_ones(self):
        self.assertEqual(self.outcome({".starter/my-tests.sh": "exit 0\n", "package.json": '{"scripts": {"test": "exit 1"}}'})[0], 0)
        self.assertEqual(self.outcome({".starter/my-tests.sh": "exit 3\n"})[0], 3)
        self.assertNotEqual(self.outcome({".starter/my-tests.sh": "false\ntrue\n"})[0], 0, "a failure halfway counts")

    def test_pnpm_projects_that_call_pnpm_themselves(self):
        app = {"package.json": '{"name": "top", "scripts": {"test": "pnpm -r test"}}', "pnpm-workspace.yaml": "packages: [a]\n",
               "pnpm-lock.yaml": "lockfileVersion: '9.0'\nsettings:\n  autoInstallPeers: true\n  excludeLinksFromLockfile: false\nimporters:\n  .: {}\n  a: {}\n"}
        none = self.folder()  # GitHub's computers have no pnpm of their own
        self.write(none, {"pnpm": "#!/bin/sh\necho pnpm: not found; exit 127\n"})
        (none / "pnpm").chmod(0o755)
        code, out = self.outcome({**app, "a/package.json": '{"name": "a", "scripts": {"test": "exit 0"}}'}, env={"PATH": f"{none}:{os.environ['PATH']}"})
        self.assertEqual(code, 0, out)
        self.assertNotEqual(self.outcome({**app, "a/package.json": '{"name": "a", "scripts": {"test": "exit 1"}}'})[0], 0)

    def test_an_unknown_tool_is_red_and_says_what_to_do(self):
        for f in ["yarn.lock", "bun.lock"]:
            code, out = self.outcome({f: "", "package.json": '{"scripts": {"test": "exit 0"}}'})
            self.assertNotEqual(code, 0)
            self.assertIn("my-tests.sh", out)

    def test_ordinary_python_projects(self):
        ok = "def test_a(): assert True\n"
        needs = "import iniconfig\ndef test_a(): assert iniconfig\n"
        for name, files in {
            "packages in a subfolder": {"pyproject.toml": "[tool.x]\n", "tests/test_a.py": ok, "api/requirements.txt": "colorama\n", "api/test_b.py": "import colorama\ndef test_b(): pass\n"},
            "several top folders": {"pyproject.toml": '[project]\nname = "a"\nversion = "1"\ndependencies = ["iniconfig"]\n', "app/__init__.py": "", "data/x.txt": "", "alembic/__init__.py": "", "tests/test_a.py": needs},
            "a src folder": {"pyproject.toml": '[project]\nname = "shop"\nversion = "1"\n', "src/shop/__init__.py": "A = 1\n", "tests/test_a.py": "from shop import A\ndef test_a(): assert A\n"},
            "a test group": {"pyproject.toml": '[project]\nname = "a"\nversion = "1"\n[dependency-groups]\ndev = ["colorama"]\n', "test_a.py": "import colorama\ndef test_a(): pass\n"},
            "strict types without a file list": {"pyproject.toml": "[tool.mypy]\nstrict = true\n", "test_a.py": "def test_a() -> None:\n    assert True\n"},
        }.items():
            with self.subTest(name):
                code, out = self.outcome(files)
                self.assertEqual(code, 0, out)
        self.assertNotEqual(self.outcome({"pyproject.toml": "[tool.mypy]\nstrict = true\n", "a.py": "x: int = 'a'\n"})[0], 0)

    def test_django(self):
        manage = "import sys\nprint('manage', sys.argv[1])\nsys.exit('broken' in open('shop/tests.py').read())\n"
        self.assertEqual(self.outcome({"manage.py": manage, "requirements.txt": "", "shop/tests.py": "def test_a(): pass\n"})[0], 0)
        self.assertNotEqual(self.outcome({"manage.py": manage, "requirements.txt": "", "shop/tests.py": "def test_broken(): pass\n"})[0], 0)

    def test_django_below_its_list_of_packages(self):
        manage = "import sys\nsys.exit('broken' in open('shop/tests.py').read())\n"
        app = {"backend/manage.py": manage, "requirements.txt": "", "backend/shop/tests/test_models.py": "import django_is_not_set_up\n"}
        code, out = self.outcome({**app, "backend/shop/tests.py": "def test_a(): pass\n"})
        self.assertEqual(code, 0, out)
        self.assertNotIn("No tests ran", out)
        self.assertNotEqual(self.outcome({**app, "backend/shop/tests.py": "def test_broken(): pass\n"})[0], 0)
        self.assertNotEqual(self.outcome({**app, "backend/shop/tests.py": "", "scripts/test_b.py": "def test_b(): assert False\n"})[0], 0)

    def test_leaves_nothing_behind_that_a_linter_would_read(self):
        look = "find . -name '*.js' | grep . && exit 1 || exit 0"
        self.assertEqual(self.outcome({"requirements.txt": "coverage\n", "test_a.py": "def test_a(): assert True\n", "package.json": json.dumps({"scripts": {"lint": look}})})[0], 0)
        with tempfile.TemporaryDirectory() as t:
            d = pathlib.Path(t)
            self.write(d, {"requirements.txt": "", "test_a.py": "def test_a(): assert True\n"})
            shutil.copytree(FILES / ".starter", d / ".starter")
            before = sorted(p.name for p in (d / ".starter").iterdir())
            run("sh", ".starter/run-tests.sh", cwd=d, ok=True)
            self.assertEqual(sorted(p.name for p in (d / ".starter").iterdir()), before)

    def test_a_file_in_the_top_folder_does_not_get_in_the_way(self):
        code, out = self.outcome({"app.py": "x = 1\n", "api/requirements.txt": "", "api/app/main.py": "A = 1\n", "api/test_a.py": "from app.main import A\ndef test_a(): assert A\n"})
        self.assertEqual(code, 0, out)

    def test_python(self):
        self.assertEqual(self.outcome({"backend/requirements.txt": "", "backend/a.py": "A = 1\n", "backend/test_a.py": "from backend.a import A\ndef test_a(): assert A\n"})[0], 0)
        self.assertEqual(self.outcome({"test_a.py": "def test_a(): assert True\n"})[0], 0)
        self.assertNotEqual(self.outcome({"tests/test_a.py": "def test_a(): assert False\n"})[0], 0)


class ProtectMain(Case):
    """Asks GitHub to refuse red changes. A stand-in for GitHub's gh command answers here."""

    def ask(self, gh, *args):
        d = self.folder()
        self.write(d, {"bin/gh": "#!/bin/sh\n" + gh})
        (d / "bin/gh").chmod(0o755)
        return run("sh", str(FILES / ".starter/protect-main.sh"), *args, cwd=d, env={"PATH": f"{d}/bin:{os.environ['PATH']}", "OUT": str(d / "sent")}, stdin=""), d

    GOOD = """case "$*" in
  "repo view"*) echo "me/app main" ;;
  *"contents/.github/workflows/safety-net.yml"*) ;;
  *"/rulesets --jq"*) ;;
  *"rules/branches/main"*) printf 'deletion\\nnon_fast_forward\\npull_request\\nrequired_status_checks\\ncheck checks\\ncheck safety-net\\npeople 1\\n' ;;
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
        self.assertEqual([c["context"] for c in rules["required_status_checks"]["required_status_checks"]], ["checks", "safety-net"])
        self.assertIn("non_fast_forward", rules)
        self.assertIn("ON", r.stdout)

    def test_does_not_claim_success_when_github_kept_something_else(self):
        for gone in ["required_status_checks\\n", "check checks\\n", "check safety-net\\n", "people 1\\n"]:
            with self.subTest(gone):
                r, _ = self.ask(self.GOOD.replace(gone, "", 1), "1")
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("NOT ON", r.stderr)
                self.assertNotIn("ON:", r.stdout)

    def test_wants_the_checks_on_github_first(self):
        r, d = self.ask(self.GOOD.replace('safety-net.yml"*) ;;', 'safety-net.yml"*) exit 1 ;;'))
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((d / "sent").exists())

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
            "bad/default.sql": "create policy p on notes using (true);\n",
            "bad/supabase/two.sql": "create table a (id int);\nalter table a enable row level security;\ncreate table if not exists public.b (id int);\n",
            "bad/plain/firestore.rules": "match /{d=**} { allow read, write; }\n",
            "good/server.sql": "create policy p on notes for all to service_role using (true);\n",
            "good/supabase/two.sql": 'create table a (id int);\ncreate table public."b" (id int);\nalter table a enable row level security;\nALTER TABLE public."b" ENABLE ROW LEVEL SECURITY;\n',
            "good/a.ts": "const k = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY; const s = process.env.STRIPE_SECRET_KEY\n",
            "good/ok.sql": "create policy p on notes for select using (true);\ncreate policy q on notes for all using (auth.uid() = owner);\n",
            "good/firestore.rules": "match /{d=**} { allow read, write: if request.auth.uid == d; }\n",
            "good/supabase/migrations/1.sql": "create table notes (id int);\nalter table notes enable row level security;\n",
            "good/supabase/migrations/2.sql": "-- Create table for notes\ncreate table if not exists notes (id int);\nalter table notes enable row level security;\n",
            "good/supabase/migrations/3.sql": 'CREATE TABLE IF NOT EXISTS "public"."notes" ("id" int);\nALTER TABLE "public"."notes" ENABLE ROW LEVEL SECURITY;\n',
            "bad/supabase/migrations/4.sql": 'CREATE TABLE IF NOT EXISTS "public"."notes" ("id" int);\n',
        })
        r = run("semgrep", "scan", "--config", str(FILES / ".starter/code-rules.yml"), "--metrics=off", "--disable-version-check", "--json", "--no-git-ignore", ".", cwd=d)
        found = sorted({x["path"] for x in json.loads(r.stdout)["results"]})
        self.assertEqual(found, ["bad/a.ts", "bad/b.js", "bad/default.sql", "bad/firestore.rules", "bad/off.sql", "bad/open.sql", "bad/plain/firestore.rules", "bad/supabase/migrations/1.sql", "bad/supabase/migrations/4.sql", "bad/supabase/two.sql"])


class GitHubSetup(Case):
    def test_zizmor_finds_nothing_in_the_starter_s_own_setup(self):
        run("zizmor", "--offline", "--no-progress", str(FILES / ".github"), cwd=REPO, ok=True)

    def scan(self, before, after, since=True):
        d = self.folder()
        git("init", "-q", cwd=d)
        for steps in [before, after]:
            self.write(d, {".github/workflows/own.yml": "on: push\npermissions: {}\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n" + steps})
            git("add", "-A", cwd=d)
            git("commit", "-q", "--allow-empty", "-m", "x", cwd=d)
        return run("sh", str(FILES / ".starter/check-github.sh"), "zizmor", *(["HEAD^1"] if since else []), cwd=d)

    def test_old_problems_in_a_workflow_do_not_block_a_change_to_it(self):
        old = "      - uses: actions/setup-node@v4\n"
        new = '      - run: echo "${{ github.event.head_commit.message }}"\n'
        r = self.scan(old, old.replace("v4", "v5") + "      - run: echo hi\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 older", r.stdout)
        r = self.scan(old, old + new)
        self.assertEqual(r.returncode, 1)
        self.assertIn("template-injection", r.stdout)
        self.assertEqual(self.scan(old, old + old.replace("node", "python")).returncode, 1, "one more of the same kind is new")
        self.assertEqual(self.scan(old, old, since=False).returncode, 1)
        self.assertEqual(self.scan("      - run: echo hi\n", "      - run: echo ho\n").returncode, 0)

    def test_a_scan_that_could_not_look_is_red(self):
        d = self.folder()
        self.write(d, {".github/workflows/own.yml": "on: push\n"})
        self.assertNotEqual(run("sh", str(FILES / ".starter/check-github.sh"), "false", cwd=d).returncode, 0)

    def test_the_judge_runs_nothing_from_the_change(self):
        text = (FILES / ".github/workflows/safety-net.yml").read_text()
        self.assertIn("contents: read", text)
        self.assertNotIn("ref:", text)  # it checks out the main branch only
        self.assertNotIn("${{", text.split("run: |")[1])
        self.assertNotIn("secrets.", text)

    def test_a_reason_given_in_another_change_does_not_count(self):
        """The judge's own steps, as GitHub runs them, against a stand-in for GitHub."""
        d = self.folder()
        git("init", "-q", "-b", "main", cwd=d)
        shutil.copytree(FILES, d, dirs_exist_ok=True)
        git("add", "-A", cwd=d)
        git("commit", "-qm", "start", cwd=d)
        git("switch", "-qc", "change", cwd=d)
        self.write(d, {".semgrepignore": "src/\n"})
        git("add", "-A", cwd=d)
        git("commit", "-qm", "look away", cwd=d)
        git("switch", "-q", "main", cwd=d)
        self.write(d, {".gitleaks.toml": "\n"})
        git("commit", "-qam", "other\n\nCheck-exception: a reason for something else", cwd=d)
        git("switch", "-q", "change", cwd=d)
        git("merge", "-q", "--no-edit", "main", cwd=d)
        git("update-ref", "refs/pull/1/head", "change", cwd=d)
        git("switch", "-q", "main", cwd=d)
        git("clone", "-q", str(d), str(d / "copy"), cwd=d)
        lines = (FILES / ".github/workflows/safety-net.yml").read_text().split("run: |\n")[1].splitlines()
        env = {"TOKEN": "x", "NUMBER": "1", "INTO": "main", "HEAD": git("rev-parse", "change", cwd=d).stdout.strip()}
        r = run("bash", "-ec", "\n".join(line.strip() for line in lines), cwd=d / "copy", env=env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(".semgrepignore", r.stdout)
        self.assertNotIn(".gitleaks.toml", r.stdout)

    def test_every_action_and_download_is_pinned(self):
        text = "".join(p.read_text() for p in (FILES / ".github/workflows").iterdir())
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
