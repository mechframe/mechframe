"""What another module and the site's code may import from community (SPEC 7):
`Options`, the site's own words on its pages (hook 12, decision 0107), given in
the site's `app/site/options.py` as `OPTIONS["community"]`."""

from community.options import Options

__all__ = ["Options"]
