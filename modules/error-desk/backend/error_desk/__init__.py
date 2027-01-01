"""error-desk: the errors visitors' browsers hit, as a list to work through
(`dev plans/contracts/error-desk.md`, decision 0166).

The kernel hears of each (`kernel.page_errors`, hook 20), leaves out what isn't the
site's fault, takes out what could say who, and finds its place in the code.
`page_errors.HEAR` takes it from there: `service` says which are the same one, counts
them, and keeps how each stands.
"""
