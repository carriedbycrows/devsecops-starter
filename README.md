# Security starter for Claude Code

A small set of checks for people who build with Claude Code and don't read code. It stops common mistakes. It's an early version and comes without any guarantee, so try it in a new project first.

**Use:** download [devsecops-starter.zip](https://github.com/carriedbycrows/devsecops-starter/releases/latest/download/devsecops-starter.zip), put it in an empty project, open it in Claude Code and say: "Unzip devsecops-starter.zip here. Then run exactly this command on its own, with nothing added: `sh starter/setup.sh .` When it finishes, tell me in three short, plain sentences what it added." Afterwards, delete `starter/` and the zip before your first commit. If your browser unzipped the download by itself, put the `starter` folder in the project instead and leave out the first sentence.

**You need first:** a Mac or Linux computer, Git and Claude Code. For the checks on GitHub, also a GitHub account.

| Part | File |
| --- | --- |
| Secret scan before each commit | `.githooks/pre-commit`, `.gitleaks.toml` |
| Claude's limits | `.claude/settings.json`, `.claude/hooks/guard.sh` |
| Checks on GitHub | `.github/workflows/checks.yml` |
| Package updates | `.github/dependabot.yml` |
| Second AI reviewer | `.claude/agents/reviewer.md` |
| Self-test | `.starter/self-test.sh` |

**After downloading the project to another computer, run `sh .starter/install-scanner.sh` once.** Until then, passwords aren't stopped on that computer.

## What it doesn't do

It doesn't make an app secure. In particular:

- **Passwords it misses:** under an unusual name, without quotes, with a space in them, shorter than 6 characters, inside a database address, in a comparison (`if password === ...`), as a fallback for a missing setting, or handed to a function such as `setPassword(...)`. It also skips lockfiles and any line marked `gitleaks:allow`.
- **False alarms:** it can stop harmless text that looks like a password, such as the word "required" next to a password field in a form.
- **Claude and `.env` files:** it blocks the common ways of reading them by mistake, not every way. A script that prints them still can. Unusual names such as `.env.backup` are only blocked in shell commands.
- **Safe commands that get blocked:** Claude is also stopped from some harmless commands that mention `.env` files. Run those yourself.
- **Other tools:** if you later add a tool that manages git hooks, such as Husky, it can switch the password check off without a warning. Run `sh .starter/self-test.sh` afterwards. It says FAIL if the check is off.
- **Claude and these files:** Claude has to ask before editing them, but a shell command could still change or delete them.
- **Merging:** two branches merged on your own computer aren't scanned at that moment. GitHub scans them in the pull request.
- **Unsafe packages:** it only checks packages listed in a lockfile, such as `package-lock.json`, or a `requirements.txt`. Without one it goes green without having checked anything. Python packages without an exact version, such as `flask` instead of `flask==` and a number, aren't properly checked either.
- **Tests:** it runs Python tests, and npm tests in the project's top folder. Nothing else. A project without tests goes green, with a note that nothing was tested.
- **GitHub:** checks run on pull requests, on changes sent straight to `main` or `master`, and every Monday. A red check is a warning. GitHub refuses the merge only if you switch that on in the project's settings.

## What has been tried

- **On a Mac (30 Dec 2026):** this version passed its tests. Claude unzipped and installed an earlier version from the same day in about 25 seconds. Permissions were approved in advance, so time spent clicking Allow is not included.
- **On GitHub (30 Dec 2026):** in a private test project, a normal change went green and a fake password went red, in about 7 seconds each. A change that landed straight on `main` was checked too.
- **Not tried:** a normal run with someone clicking Allow, and GitHub refusing to merge a red change. Dependabot may complain in its log until the project has npm or Python packages.

## Licence

MIT. Use it and change it as you like, without any guarantee.
