"""mail-log: what became of every email the site sent, tried to send, or chose
not to (`dev plans/contracts/mail-log.md`, decision 0128).

The kernel tells `mail.py`'s watch of each email (hook 14); staff read the
answer on Email log. It never hears a subject, a word, a link or a code, so
none can be kept here.
"""
