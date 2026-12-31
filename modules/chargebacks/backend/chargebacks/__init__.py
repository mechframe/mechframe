"""chargebacks: what an owner needs when a buyer's bank asks for the money back
(`dev plans/contracts/chargebacks.md`, decision 0153).

payments hears the bank through Stripe, and each module that sold something
closes it by itself. This one tells the owner, shows what the bank wants and by
when, gathers the proof the site already holds (`kernel.proof`, hook 16) and
puts it on the dispute in Stripe, as a draft. It never sends it: a bank takes
one answer, so a person reads it in Stripe and presses the button there.
"""
