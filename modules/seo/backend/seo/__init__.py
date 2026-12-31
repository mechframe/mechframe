"""seo: how every public page of the site looks on Google and when it's shared,
what's missing from it, and a picture for the pages with none
(`dev plans/contracts/seo.md`, decision 0149).

The kernel already writes each page's head, words, sitemap, robots.txt and
llms.txt (SPEC section 9). This reads them back, page by page, as a visitor is
answered (`server_copy.listed` and `read`), so nobody has to view a page's source
to find the one with no description. It reports and links to where a thing is
fixed: it never rewrites a page's words.
"""
