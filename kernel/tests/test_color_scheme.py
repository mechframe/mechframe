"""Light and dark on one site (decision 0148): what a shell offers, the script
the server puts in its head, and the one hash that lets it run. A site that
names one theme gets the bytes and the policy it had."""

import base64
import hashlib
import re
from pathlib import Path

import pytest

from kernel import color_scheme
from kernel.security import ContentSecurityPolicy
from kernel.shell import MINIMAL, Shell

from .conftest import AppFactory, Client

ONE = '<html lang="en" data-theme="machined-light">'
BOTH = (
    '<html lang="en" data-theme="machined-light"\n'
    '      data-theme-light="machined-light" data-theme-dark="machined-dark">'
)


def _index(html: str) -> str:
    return (
        f"<!doctype html>\n{html}\n  <head>\n    <!-- page-head -->\n    <!-- /page-head -->\n"
        '  </head>\n  <body>\n    <div id="root"><!-- page-body --><!-- /page-body --></div>\n'
        "  </body>\n</html>\n"
    )


def _hash(script: str) -> str:
    digest = hashlib.sha256(script.encode()).digest()
    return f"'sha256-{base64.b64encode(digest).decode()}'"


@pytest.mark.parametrize(
    ("html", "offers"),
    [
        (ONE, False),
        ("<html>", False),
        ("", False),
        (BOTH, True),
        ("<HTML data-theme='b' data-theme-light='a' data-theme-dark='b'>", True),
        ("<html data-theme=a data-theme-light=a data-theme-dark=b>", True),
        ('<html title="a > b" data-theme="a" data-theme-light="a" data-theme-dark="b">', True),
        (f"<!-- {BOTH} -->\n{ONE}", False),
        (f'<!-- <html data-theme="a" data-theme-light="a"> -->\n{BOTH}', True),
    ],
)
def test_what_a_shell_offers(html: str, offers: bool) -> None:
    assert color_scheme.offered(_index(html)) is offers


@pytest.mark.parametrize(
    ("html", "says"),
    [
        ('<html data-theme="a" data-theme-light="a">', "it names a and none"),
        ('<html data-theme="b" data-theme-dark="b">', "it names none and b"),
        ('<html data-theme="a" data-theme-light="a" data-theme-dark="a">', "it names a and a"),
        ('<html data-theme="c" data-theme-light="a" data-theme-dark="b">', "data-theme=c"),
        ('<html data-theme-light="a" data-theme-dark="b">', "data-theme=none"),
    ],
)
def test_a_shell_that_offers_the_choice_by_halves_is_refused(html: str, says: str) -> None:
    with pytest.raises(ValueError, match=says):
        Shell(_index(html), None)


def test_only_the_html_tag_is_read() -> None:
    """The same words in a page's own markup offer nothing."""
    text = _index(ONE).replace('<div id="root">', '<div id="root" data-theme-light="a">')
    assert color_scheme.offered(text) is False


def test_a_site_with_one_theme_keeps_its_bytes() -> None:
    for text in (_index(ONE), MINIMAL):
        shell = Shell(text, None)
        assert shell.text == text
        assert shell.script is None


def test_the_script_runs_before_the_page_and_whatever_it_loads() -> None:
    shell = Shell(_index(BOTH), None)
    assert shell.script == color_scheme.SCRIPT
    assert shell.text.count("<script>") == 1
    tag = f"<script>{color_scheme.SCRIPT}</script>"
    assert shell.text.index(tag) < shell.text.index("<!-- page-head -->")
    # One line of plain characters, with nothing that could end the tag early.
    assert "\n" not in color_scheme.SCRIPT
    assert "<" not in color_scheme.SCRIPT
    assert color_scheme.SCRIPT.isascii()


def test_the_policy_allows_that_script_and_no_other() -> None:
    policy = ContentSecurityPolicy()
    before = policy.render()
    policy.allow_script("one()")
    policy.allow_script("one()")
    assert policy.render() == before.replace(
        "script-src 'self'", f"script-src 'self' {_hash('one()')}"
    )
    assert "unsafe" not in policy.render()


async def test_a_page_is_sent_with_the_script_its_policy_names(
    app_factory: AppFactory, tmp_path: Path
) -> None:
    (tmp_path / "index.html").write_text(_index(BOTH), "utf-8")
    async with Client(app_factory([], web_dist=str(tmp_path))) as client:
        response = await client.get("/")
    (script,) = re.findall(r"<script>(.*?)</script>", response.text)
    policy = response.headers["content-security-policy"]
    (scripts,) = [part for part in policy.split("; ") if part.startswith("script-src ")]
    assert scripts == f"script-src 'self' {_hash(script)}"


async def test_a_site_with_one_theme_is_sent_as_it_was(
    app_factory: AppFactory, tmp_path: Path
) -> None:
    (tmp_path / "index.html").write_text(_index(ONE), "utf-8")
    async with Client(app_factory([], web_dist=str(tmp_path))) as client:
        response = await client.get("/")
    assert "<script>" not in response.text
    assert "sha256" not in response.headers["content-security-policy"]


def test_a_site_whose_shell_offers_half_the_choice_does_not_start(
    app_factory: AppFactory, tmp_path: Path
) -> None:
    half = '<html data-theme="machined-light" data-theme-dark="machined-dark">'
    (tmp_path / "index.html").write_text(_index(half), "utf-8")
    with pytest.raises(Exception, match="data-theme-light"):
        app_factory([], web_dist=str(tmp_path))
