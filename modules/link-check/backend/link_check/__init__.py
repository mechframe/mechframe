"""link-check: the site's links that go nowhere, its pictures that won't load and
the players on it that stopped playing (`dev plans/contracts/link-check.md`,
decision 0150).

The pages are read inside the site itself, as a visitor is answered
(`server_copy.listed` and `read`), and so are the site's own addresses. Other
sites' are asked through the kernel's guard (`kernel.outside`), slowly. It says
what's wrong and links to where it's fixed: it never changes a page.
"""
