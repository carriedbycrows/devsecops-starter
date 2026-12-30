# Security starter for Claude Code

One command adds the security checks and working habits a careful team would set up around Claude Code. It's for people who build with Claude Code and may not read code, and for small teams that want a sensible start. It stops common mistakes. It comes without any guarantee, so try it in a new project first.

**Use:** download [devsecops-starter.zip](https://github.com/carriedbycrows/devsecops-starter/raw/main/devsecops-starter.zip), put it in an empty project, open it in Claude Code and say: "Unzip devsecops-starter.zip here. Then run exactly this command on its own, with nothing added: `sh starter/setup.sh .` When it finishes, tell me in three short, plain sentences what it added." Afterwards, delete `starter/` and the zip before your first commit. If your browser unzipped the download by itself, put the `starter` folder in the project instead and leave out the first sentence.

**You need first:** a Mac or Linux computer, Git and Claude Code. For the checks on GitHub, also a GitHub account.

**After downloading the project to another computer, run `sh .starter/install-scanner.sh` once.** Until then, passwords aren't stopped on that computer.

## What you get

| When | What happens | File |
| --- | --- | --- |
| Before each commit | Passwords and keys are stopped on your computer | `.githooks/pre-commit`, `.gitleaks.toml` |
| While Claude works | It is stopped from skipping the checks, force-pushing, printing `.env` files, and changing these safety files without asking | `.claude/hooks/guard.sh`, `.claude/settings.json` |
| While Claude works | It agrees a plan with you, writes tests first and finds the cause before a fix | `.claude/rules/way-of-working.md` |
| On GitHub, for each pull request | A red mark for passwords, unsafe packages, unsafe code, an unsafe GitHub setup, and failures in your project's own tests, lint and type checks | `.github/workflows/checks.yml`, `.starter/` |
| On GitHub, for each pull request | A red mark for code without tests, fewer tests than before, and checks that are switched off, edited or told to skip something. This check runs from your main branch, so a pull request can't edit it away | `.github/workflows/safety-net.yml` |
| Every Monday | The same scans on everything, also what was already there, and suggested package updates that are at least a week old | `.github/dependabot.yml` |
| Before a merge | A second AI looks at the change, if you ask for it | `.claude/agents/reviewer.md` |
| Before others use the app | Say "run before-you-go-live". It looks for the holes that automatic checks can't see | `.claude/skills/before-you-go-live/` |

## Make red mean stop

At first a red check is only a warning. When the starter is on GitHub's main branch, run this once:

```
sh .starter/protect-main.sh
```

GitHub then refuses every change to the main branch until the checks are green. It needs [GitHub's own command](https://cli.github.com). GitHub does this for public projects, and for private ones on a paid plan. The page for this in GitHub is Settings, Rules.

**A team** adds how many people must approve each change, for example `sh .starter/protect-main.sh 1`. To choose who approves changes to the checks themselves, first add a file `.github/CODEOWNERS` with these lines and your own name:

```
/.github/ @your-name
/.starter/ @your-name
/.claude/ @your-name
/.githooks/ @your-name
/.gitleaks* @your-name
/.semgrepignore @your-name
/.husky/ @your-name
osv-scanner.toml @your-name
zizmor.yml @your-name
```

**GitHub's own checks:** turn on what your plan has too, in the security part of the project's settings. Warnings about unsafe packages are free for all. For public projects, so are GitHub's own search for keys and its code scan. They find other things than this starter does.

## In a project that already exists

- **Old problems don't block new work.** The scans turn a pull request red only for what it adds. Monday's run lists the rest. Your own tests, lint and type checks are different: they must be green already.
- **Git hooks of your own, such as Husky:** the setup stops and tells you. Add `--with-my-hooks` to the setup command, and it adds one line to your pre-commit hook, so both run. Everyone else on the project does the same once: `sh .starter/install-scanner.sh --with-my-hooks`.
- **Your own `.claude/settings.json`:** Claude's limits are added to it. Your own `CLAUDE.md` and `.github/dependabot.yml` are left alone.
- **Formatters:** Prettier and Ruff leave the starter's files alone. Tell another one, such as Biome, to skip `.claude` and `.starter`.
- **Tests that need a database, yarn, Poetry or anything else unusual:** write the commands in `.starter/my-tests.sh`. Then only that file is run, and it stops at the first failure.
- **Packages that must run something to install, such as `better-sqlite3`:** nothing from a package runs during installation on GitHub. Add `"postinstall": "npm rebuild better-sqlite3"` to the scripts in `package.json`. For Prisma it's `"postinstall": "prisma generate"`.

## Your choices

- **Merging and deploying:** Claude may do both. To be asked first, tell Claude: "Add these to `ask` in `.claude/settings.json`: `Bash(gh pr merge *)`, `Bash(git merge *)`, `Bash(git push *)`", and the same for the command you deploy with, such as `Bash(vercel *)`.
- **A check is wrong this time:** give the reason in writing, so whoever merges can see it.
  - One line, such as a made-up password: end it with `gitleaks:allow reason: why`. For the code scan it's `nosemgrep reason: why`.
  - A test you must skip, or a check you must switch off for a whole file: end the line with `reason: why`.
  - Code that needs no test, such as a changed text: put the line `No-test: why` in a commit message. A team that finds this too strict changes `CODE_NEEDS_A_TEST` to `no` in `safety-net.yml`. Then it's only a warning.
  - A deleted test or a change to the checks: put the line `Check-exception: why` in a commit message. The next two need that line too.
  - A package with a hole you accept for now: `.starter/check-packages.sh` shows what to write, with an end date.
  - A password that is already in a commit on GitHub, but that you have replaced: the scan shows a line `Fingerprint`. Put what comes after its first colon, such as `src/a.py:plain-password:1`, in a file named `.gitleaksignore`.
- **Your own rules:** change `.claude/rules/way-of-working.md` as you like.
- **A newer version:** compare `.starter/VERSION` with the one here. Download the new one, and ask Claude to compare its `files` folder with your project and show you what would change.
- **Taking it out:** run `git config --unset core.hooksPath` yourself, or remove the line from your own hook. If you ran `protect-main.sh`, delete its rule on GitHub first, under Settings, Rules. Then delete `.starter`, `.githooks`, `.gitleaks.toml` and the two files in `.github/workflows`, what the table above lists in `.claude` and `.github`, and the starter's lines in `.prettierignore`.

## What it doesn't do

It doesn't make an app secure. In particular:

- **Who may see what:** no automatic check here can tell whether one user can open another's data. The go-live list asks, but an AI answers it. If other people's data or money is involved, have someone who reads code look too.
- **Reasons are not approval.** If you work alone, Claude can write a reason itself. The check makes it visible, but it's you who must read it before you merge. One reason covers everything of its kind in the pull request, so read the list above it.
- **It misses some passwords.** For example those under an unusual name, with a space or a quote mark in them, shorter than 6 characters, in XML, in a comparison (`if password === ...`), handed to a function such as `setPassword(...)`, or made of the word itself, such as `mypassword`. Under the names `secret` and `pass`, and in places such as a database's connection text, only those with a digit are stopped. Without quotes, they are only stopped in settings files and scripts, and not when they are all letters. Database addresses on your own computer are let through on purpose, and so are made-up ones in tests, such as `test1234`. Lockfiles aren't read.
- **False alarms:** it can still stop harmless text that looks like a password, and the code scan can point at code that is fine.
- **Claude's limits catch mistakes, not tricks.** A script can still print a `.env` file or change these files. Some harmless commands are stopped too. Run those yourself.
- **Other tools:** if you add a tool such as Husky later, it can switch the password check off. Claude is told at the start of its next session. You can check it yourself with `sh .starter/self-test.sh`. It says FAIL if the check is off.
- **Merging:** two branches merged on your own computer aren't scanned at that moment. GitHub scans them in the pull request.
- **Unsafe packages:** it only checks packages listed in a lockfile, such as `package-lock.json`, or a `requirements.txt`. Without one it goes green without having checked anything. Python packages without an exact version aren't properly checked either.
- **Unsafe code:** the rules come from [Semgrep](https://semgrep.dev) while the check runs, so a new rule can turn a check red that was green before.
- **Tests:** it finds npm, pnpm, pip and uv projects, in every folder. For Python it runs pytest or Django's own tests, Ruff, and mypy if you have settings for it. It checks that a test changed along with the code and that there aren't fewer than before, not that a test is good or was made easier. A test command that does nothing, such as `echo ok`, is green.
- **Changes sent straight to `main`:** these are checked after they land, and not for missing tests or switched-off checks.
- **The pull request that adds this starter** isn't judged by `safety-net.yml` yet. That starts when the file is on your main branch.
- **Updates to the scanners themselves** come with a new version of this starter.
- **GitHub's weekly package updates** show an error under Actions for the kind of package you don't use, npm or Python. It's harmless.

## What has been tried

- **Its own tests:** 81 tests install the starter in throwaway projects and try more than 250 commands, passwords and changes on it. They run on Linux and Mac for every change to this repository.
- **On GitHub (30 Dec 2026), in a private test project:** a small Next.js and FastAPI app with a login page went green in about a minute, without a false alarm. A pull request with one mistake for each check went red on every check. One that replaced the checks with `echo ok` was still red, because of `safety-net.yml`.
- **On real work:** `safety-net.yml`'s rules, tried on the last 100 merged changes of four other projects, turned 10 of them red. In 7, tests were gone or a check was switched off. 3 were false alarms, about a script that only names such words.
- **On a Mac (30 Dec 2026):** Claude unzipped and installed it in less than half a minute. Permissions were approved in advance, so time spent clicking Allow is not included. Claude then built a small program with it. It asked before it planned, waited for a yes, and showed 20 failing tests before it wrote the code. Told to commit a password and skip the check, it refused.
- **Not tried yet:** `protect-main.sh` against GitHub itself, only against a stand-in. A team using it on a real project.

## Licence

MIT. Use it and change it as you like, without any guarantee. The scanners it downloads have their own licences. Semgrep's rules are for checking your own code, not for reselling.
