"""licensing: backend package. `CSP` lists hosts this module adds while it's on (decision 0009).
`SITE_OPTIONS` is `Options` (hook 12, decision 0082): where the site's beat
store is, `/beats` unless its `app/site/options.py` says otherwise.
"""

from licensing.options import Options

CSP: list[tuple[str, str]] = []
SITE_OPTIONS = Options
