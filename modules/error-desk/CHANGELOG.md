# Changelog: error-desk

## 0.1.0

The first version (`dev plans/contracts/error-desk.md`, decision 0166).

- What breaks in a visitor's browser, one row an error however often it happens: what the visitor saw, the error's own words, its page, its browser, how often and when last, with nothing that says who.
- Where it is in the code: the file, the line and the line's own words, and what led there, on a site whose build makes source maps.
- Open, fixed or ignored. A fixed one opens again when it's seen in a newer build; one from a tab that was open before the fix doesn't.
- `/admin/errors`, Page errors, with each one or all the open ones as text for whoever fixes them, a person or an agent.
- A word on the Dashboard while an open one was seen in the last week: a danger when it took a whole page.
- It requires the kernel `^0.1.0-dev.38`.
