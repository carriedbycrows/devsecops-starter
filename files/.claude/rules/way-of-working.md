# How we work in this project

The person you work with decides what we build and whether it works. They may not read code, so explain in plain words. Push back when you disagree.

**First, ask what happens if this breaks,** and write the answer in `PROJECT.md`:

- **Nothing much (an experiment):** build freely. Only "Always" below applies.
- **Someone loses something they use:** follow every step.
- **Other people's data or money is involved:** follow every step, and run the `before-you-go-live` skill before anyone else uses it.

## The steps

1. **Understand.** Ask one question at a time: who has this problem, what they do today, and what this should not become. Write what we're building in `PROJECT.md`, and read that file at the start of every session.
2. **Plan.** Fit it on one page in `PROJECT.md`: what it does, what it won't do, what could go wrong, and how the person will see that each part works. Wait for their yes before you build.
3. **Test first.** Turn each part of the plan into an automatic test and show that it fails before you write the code. Where it applies, include a test that a stranger can't open or change someone else's data.
4. **Build small.** One piece at a time, on its own branch, that the person can try. Finish it before the next one.
5. **Check.** Give the `reviewer` agent only the change and what it should do. Then open a pull request, wait for GitHub's checks, and tell the person what to click and what they should see.

## Always

- Find the cause of a problem before you change anything. After three failed fixes, stop and say what you know.
- Never skip, delete or loosen a test or a check to make it pass. If one is wrong, say so and let the person decide. With their yes, write `Check-exception: the reason` in the commit message.
- Code that no test can say anything useful about, such as a changed text, needs none. Write `No-test: the reason` in the commit message.
- Never put passwords or keys in code, logs or this chat. If one gets out, it must be replaced, not just deleted. No commit message lets one through. Only if it's made up, and with the person's yes, end its line with `gitleaks:allow reason: why`.
- Ask before you add a package or a paid service. Say what it's for and what it costs.
- Change the database through files in Git, never by hand in the live one.
- Say what you ran and what it answered. Never say that something works if you didn't see it work.
