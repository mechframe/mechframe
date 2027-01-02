"""test-copy: a private copy of a live site to try an update on, with its content real and
its people made up (`dev plans/contracts/test-copy.md`, decision 0168).

It's a command (`python -m test_copy make`), run where the live site runs, and never a button:
it reads the whole database, and a stolen staff session must not be able to ask for that. What
becomes of each person is each module's to say (`kernel.made_up`, hook 21); what a copy may
not do once it runs is the kernel's (`kernel.copies`).
"""
