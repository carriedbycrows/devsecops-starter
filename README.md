# Security starter for Claude Code

One command adds the security checks and working habits a careful team would set up around Claude Code. It's for people who build with Claude Code and may not read code, and for small teams that want a sensible start. It stops common mistakes. It comes without any guarantee, so try it in a new project first.

**Use:** download [devsecops-starter.zip](https://github.com/carriedbycrows/devsecops-starter/raw/main/devsecops-starter.zip), put it in an empty project, open it in Claude Code and say: "Unzip devsecops-starter.zip here. Then run exactly this command on its own, with nothing added: `sh starter/setup.sh .` When it finishes, tell me in three short, plain sentences what it added." Afterwards, delete `starter/` and the zip before your first commit. If your browser unzipped the download by itself, put the `starter` folder in the project instead and leave out the first sentence.

**You need first:** a Mac or Linux computer, Git and Claude Code. For the checks on GitHub, also a GitHub account.

**After downloading the project to another computer, run `sh .starter/install-scanner.sh` once.** Until then, passwords aren't stopped on that computer.

## What you get

| When | What happens | File |
| --- | --- | --- |
| Before each commit | Passwords and keys are stopped on your computer | `.githooks/pre-commit`, `.gitleaks.toml` |
| While Claude works | It can't skip the checks, force-push, print `.env` files, or change these safety files without asking | `.claude/hooks/guard.sh`, `.claude/settings.json` |
| While Claude works | It agrees a plan with you, writes tests first and finds the cause before a fix | `.claude/rules/way-of-working.md` |
| On GitHub, for each pull request | Passwords, unsafe packages, unsafe code, an unsafe GitHub setup, switched-off checks, code without tests, and your project's own tests, lint and type checks | `.github/workflows/checks.yml`, `.starter/` |
| Every Monday | The same checks on everything, and suggested package updates that are at least a week old | `.github/dependabot.yml` |
| Before a merge | A second AI looks at the change, if you ask for it | `.claude/agents/reviewer.md` |
| Before others use the app | Say "run before-you-go-live". It looks for the holes that automatic checks can't see | `.claude/skills/before-you-go-live/` |

## Make red mean stop

At first a red check is only a warning. When the starter is on GitHub's main branch, run this once:

```
sh .starter/protect-main.sh
```

GitHub then refuses every change to the main branch until the checks are green. A team adds how many people must approve, for example `sh .starter/protect-main.sh 1`. It needs [GitHub's own command](https://cli.github.com). GitHub does this for public projects, and for private ones on a paid plan.

## Your choices

- **Merging and deploying:** Claude may do both. To be asked first, tell Claude: "Add these to `ask` in `.claude/settings.json`: `Bash(gh pr merge *)`, `Bash(git merge *)`, `Bash(git push *)`", and the same for the command you deploy with, such as `Bash(vercel *)`.
- **A check is wrong this time:** a commit message with the line `Check-exception: the reason` lets a switched-off check, a deleted test or code without a test through. The reason is shown to whoever merges.
- **Your own rules:** change `.claude/rules/way-of-working.md` as you like. Your own `CLAUDE.md` is left alone.
- **A newer version:** compare `.starter/VERSION` with the one here. Download the new one, and ask Claude to compare its `files` folder with your project and show you what would change.
- **Taking it out:** run `git config --unset core.hooksPath` yourself. Then delete `.starter`, `.githooks`, `.gitleaks.toml` and `.github/workflows/checks.yml`, and what the table above lists in `.claude` and `.github`.

## What it doesn't do

It doesn't make an app secure. In particular:

- **Who may see what:** no automatic check here can tell whether one user can open another's data. The go-live list asks, but an AI answers it. If other people's data or money is involved, have someone who reads code look too.
- **Passwords it misses:** under an unusual name, with a space in them, shorter than 6 characters, made of letters only in a settings file, in a comparison (`if password === ...`), or handed to a function such as `setPassword(...)`. Database addresses on your own computer are let through on purpose. It also skips lockfiles and any line marked `gitleaks:allow`.
- **False alarms:** it can still stop harmless text that looks like a password, and the code scan can point at code that is fine.
- **Claude's limits catch mistakes, not tricks.** A script can still print a `.env` file or change these files. Some harmless commands are stopped too. Run those yourself.
- **Other tools:** the setup stops if the project already uses its own git hooks. If you add a tool such as Husky later, it can switch the password check off without a warning. Run `sh .starter/self-test.sh` afterwards. It says FAIL if the check is off.
- **Merging:** two branches merged on your own computer aren't scanned at that moment. GitHub scans them in the pull request.
- **Unsafe packages:** it only checks packages listed in a lockfile, such as `package-lock.json`, or a `requirements.txt`. Without one it goes green without having checked anything. Python packages without an exact version aren't properly checked either.
- **Unsafe code:** in a pull request, only new problems turn it red. Older ones show on Mondays. The rules come from [Semgrep](https://semgrep.dev) while the check runs, so a new rule can turn a check red that was green before.
- **Tests:** it runs npm, pnpm and Python projects, in every folder. For anything else, add a line to `.starter/run-tests.sh`. It checks that a test changed along with the code, not that the test is good. A project without tests goes green, with a note that nothing was tested.
- **Changes sent straight to `main`:** these are checked after they land, and not for missing tests or switched-off checks.
- **Updates to the two downloaded scanners,** gitleaks and OSV-Scanner, come with a new version of this starter, not from Dependabot.

## What has been tried

- **Its own tests:** 32 tests install the starter in throwaway projects and try about 150 commands, passwords and changes on it. They run on Linux and Mac for every change to this repository.
- **On GitHub (30 Dec 2026):** in a private test project, a normal change went green in under a minute. A change with one mistake for each check went red on every one of them.
- **On a Mac (30 Dec 2026):** Claude unzipped and installed version 1 in about 25 seconds. Permissions were approved in advance, so time spent clicking Allow is not included.
- **Not tried yet:** `protect-main.sh` against GitHub itself, only against a stand-in. A team using it on a real project.

## Licence

MIT. Use it and change it as you like, without any guarantee. The scanners it downloads have their own licences. Semgrep's rules are for checking your own code, not for reselling.
