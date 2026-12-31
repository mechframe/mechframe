"""redirects: where each old address went, so the links people, Google and other
sites still have keep landing, and which old addresses are asked for and lead
nowhere (`dev plans/contracts/redirects.md`, decision 0154).

The kernel asks `server_copy.MOVED` once nothing on the site answers an address
(hook 17), so a page always wins. Addresses are counted, never who asked.
"""
