---
name: before-you-go-live
description: Use before other people use this app, before a public launch, or when someone asks "is this safe to share?". Looks for the holes automatic checks can't see, such as strangers reading each other's data.
---

Automatic checks find known mistakes. These questions need someone to look. Change nothing while you check. For each one, answer yes, no or don't know, and show the evidence: a file and line, or what happened when you tried it. Use a test copy with made-up data, never the live one.

1. **Can one person see another's data?** Make two test accounts. Try to open and change the first one's things as the second, by changing the ID in the address and by calling the server directly.
2. **What can someone without an account reach?** List every page and server address that answers without signing in.
3. **Does the database itself protect the data?** In Supabase, every table needs row level security with a rule about who may see which rows. In Firebase, read the rules file.
4. **Does a secret key reach the browser?** Build the app and search the files that visitors download.
5. **Is what people type checked on the server?** Checks in the browser alone don't count.
6. **What can it cost?** Look for limits on sign-ups, uploads and AI calls, and for a spending cap with each paid service.
7. **Can we get the data back?** Restore a backup once, and say when that was done.
8. **Will we notice when it breaks?** Say who gets told, and how.
9. **Do we keep only the personal data we need,** and can a person have theirs deleted?

End with a short table for someone who doesn't read code: the question, the answer, and what to fix first. A "no" or "don't know" on questions 1 to 5 means don't go live yet. If other people's data or money is involved, say that someone who reads code should look too, because this list doesn't replace them.
