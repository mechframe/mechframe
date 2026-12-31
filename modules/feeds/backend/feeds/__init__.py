"""feeds: what's new on the site as RSS, for whoever follows sites in a reader
(`dev plans/contracts/feeds.md`, decision 0161).

It holds nothing of its own but three choices. What's new is the kernel's to say
(`lifecycle.newest`), whichever module it's from, and what each thing is, its page
(`server_copy.preview`). The kernel answers the addresses (hook 19).
"""
