"""A guide's file, read: its facts, its parts, its links, and every fault the
site is told of (`dev plans/contracts/docs.md` §2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from docs.public import Docs, Folder, Guide, Section

from ..conftest import Write


def _site(folder: Path, *pages: str | Folder, **kwargs: Any) -> Docs:
    return Docs(folder, (Section("Start here", pages),), **kwargs)


def _one(write: Write, body: str) -> Guide:
    return _site(write({"one": body}), "one").book.guides["/docs/one"].guide


def _faults(write: Write, body: str) -> list[str]:
    """What the site is told of one guide, line by line."""
    with pytest.raises(ValueError, match="docs can't use the guides in") as told:
        _one(write, body)
    return [each.strip() for each in str(told.value).split("\n")[1:]]


# --- a guide -------------------------------------------------------------------------------


def test_the_facts_at_the_top(write: Write) -> None:
    guide = _one(
        write,
        """
        ---
        title: "Blog: posts"
        summary: Dated posts, with a cover.
        menu: Blog
        badge: Stable
        tone: success
        detail: Version 0.1.14
        wide: yes
        ---
        ## Add it
        """,
    )
    assert (guide.path, guide.title, guide.summary) == (
        "/docs/one",
        "Blog: posts",
        "Dated posts, with a cover.",
    )
    assert (guide.badge, guide.tone, guide.detail) == ("Stable", "success", "Version 0.1.14")
    assert guide.wide
    assert guide.contents == []


def test_headings_have_addresses_and_the_contents_drop_their_numbers(write: Write) -> None:
    guide = _one(
        write,
        """
        ## 1. Install it
        ### On a Mac's own `python`
        ## 2. Add it {#add}
        """,
    )
    assert [part.model_dump() for part in guide.parts] == [
        {"kind": "heading", "level": 2, "id": "install-it", "title": "1. Install it"},
        {
            "kind": "heading",
            "level": 3,
            "id": "on-a-macs-own-python",
            "title": "On a Mac's own python",
        },
        {"kind": "heading", "level": 2, "id": "add", "title": "2. Add it"},
    ]
    assert [(each.id, each.title) for each in guide.contents] == [
        ("install-it", "Install it"),
        ("add", "Add it"),
    ]


def test_only_the_number_a_heading_starts_with_is_dropped(write: Write) -> None:
    guide = _one(write, "## Step 1. Install\n## Step 2. Install")
    assert [(each.id, each.title) for each in guide.contents] == [
        ("step-1-install", "Step 1. Install"),
        ("step-2-install", "Step 2. Install"),
    ]


def test_code_keeps_the_spaces_its_last_line_ends_with(write: Write) -> None:
    guide = _one(write, "```bash\nls One\\ \n\n```")
    assert [part.model_dump() for part in guide.parts] == [
        {"kind": "code", "language": "bash", "code": "ls One\\ "}
    ]


def test_a_comment_hides_all_it_holds(write: Write) -> None:
    """Whatever it holds, over as many lines as it takes, from the page, its places and search."""
    folder = write({"one": """
            Shown.
            <!--
            ## Hidden

            ```
            hidden
            ```
            ::: note
            Hidden.
            :::
            ![Hidden](/hidden.png) 10x10
            -->
            ::: tabs Your computer
            == Windows
            Left.
              <!-- == Hidden
            :::
            hidden --> Still left.
            == Mac
            Right.
            :::
            ```html
            <!--
            drawn as it is
            ```
            """})
    kept = _site(folder, "one").book.guides["/docs/one"]
    assert [part.kind for part in kept.guide.parts] == ["words", "tabs", "code"]
    assert "idden" not in kept.guide.model_dump_json()
    assert kept.words == (
        "What One is for. Shown. Windows Left. Still left. Mac Right. <!-- drawn as it is"
    )


def test_words_code_and_pictures(write: Write) -> None:
    guide = _one(
        write,
        """
        Say **hello**.
        <script>alert(1)</script>

        ```Bash
        # not a heading
        ::: not a block
        kettle add
        ```

        ![A kettle](/pictures/kettle.png "On the hob.") 1200x785

        <!-- nobody reads this -->
        """,
    )
    assert [part.model_dump() for part in guide.parts] == [
        {"kind": "words", "html": "<p>Say <strong>hello</strong>.</p>\n"},
        {
            "kind": "code",
            "language": "bash",
            "code": "# not a heading\n::: not a block\nkettle add",
        },
        {
            "kind": "picture",
            "src": "/pictures/kettle.png",
            "alt": "A kettle",
            "caption": "On the hob.",
            "width": 1200,
            "height": 785,
        },
    ]


def test_the_blocks(write: Write) -> None:
    guide = _one(
        write,
        """
        ::: say
        Make a site
        for my studio.

        With a blog.
        :::
        ::: careful
        Hot.
        ```
        ouch
        ```
        :::
        ::: tabs Your AI tool
        == Claude Code
        ```
        == not a tab
        ```
        == Cursor
        Settings.
        :::
        ::: choose
        == Use it when
        - Now
        == Something else when {#not}
        - Later
        :::
        ::: rows
        == For `you`
        A page.
        :::
        """,
    )
    words = {"kind": "words", "html": "<p>Hot.</p>"}
    assert [part.model_dump() for part in guide.parts] == [
        {"kind": "say", "text": "Make a site for my studio.\n\nWith a blog."},
        {
            "kind": "note",
            "careful": True,
            "parts": [words, {"kind": "code", "language": "", "code": "ouch"}],
        },
        {
            "kind": "tabs",
            "label": "Your AI tool",
            "tabs": [
                {
                    "title": "Claude Code",
                    "parts": [{"kind": "code", "language": "", "code": "== not a tab"}],
                },
                {"title": "Cursor", "parts": [{"kind": "words", "html": "<p>Settings.</p>"}]},
            ],
        },
        {
            "kind": "choose",
            "yes": {
                "id": "use-it-when",
                "title": "Use it when",
                "html": "<ul>\n<li>Now</li>\n</ul>",
            },
            "no": {
                "id": "not",
                "title": "Something else when",
                "html": "<ul>\n<li>Later</li>\n</ul>",
            },
        },
        {"kind": "rows", "rows": [{"title": "For you", "html": "<p>A page.</p>"}]},
    ]


def test_a_link_to_a_file_is_drawn_as_its_address(write: Write) -> None:
    folder = write(
        {
            "one": """
            [Two](two.md), [its end](two.md#end), [a part](parts/lid.md), [here](#top),
            [the choice](#so), [mail](mailto:a@example.com), [out](https://example.com/a.md)
            and [the shop](/shop).
            ## Top
            ::: choose
            == So
            Yes.
            == Not so
            No.
            :::
            """,
            "two": "## End",
            "parts/index": "All of them.",
            "parts/lid": "[One](../one.md#top) and [the rest](index.md).",
        }
    )
    guides = _site(folder, "one", "two", Folder("parts")).book.guides
    html = guides["/docs/one"].guide.parts[0].html  # type: ignore[union-attr]
    for href in (
        "/docs/two",
        "/docs/two#end",
        "/docs/parts/lid",
        "#top",
        "#so",
        "mailto:a@example.com",
        "https://example.com/a.md",
        "/shop",
    ):
        assert f'<a href="{href}">' in html
    html = guides["/docs/parts/lid"].guide.parts[0].html  # type: ignore[union-attr]
    assert '<a href="/docs/one#top">' in html
    assert '<a href="/docs/parts">' in html


def test_search_reads_the_words_and_no_marks(write: Write) -> None:
    folder = write({"one": """
            ## Add it
            Type `kettle`, then *wait* & see.
            ```
            a < b
            ```
            ::: tabs Your computer
            == Windows
            Left.
            == Mac
            Right.
            :::
            """})
    assert _site(folder, "one").book.guides["/docs/one"].words == (
        "What One is for. Add it Type kettle, then wait & see. a < b Windows Left. Mac Right."
    )


# --- the menu, what's next, a change, and what moved ------------------------------------------


def _shelf(write: Write) -> Path:
    return write(
        {
            "install": "One.",
            "first": "Two.",
            "parts/index": "---\ntitle: Parts\nsummary: All.\nmenu: All the parts\n---",
            "parts/lid": "Lid.",
            "parts/base": "---\ntitle: The base\nsummary: Under it.\nmenu: base\nedit: no\n---",
            "README": "# Not a guide",
            "_draft": "# Nor this",
        }
    )


def test_the_menu_and_a_folder_by_name(write: Write) -> None:
    book = _site(_shelf(write), "install", Folder("parts"), "first").book
    assert book.menu.model_dump() == {
        "sections": [
            {
                "title": "Start here",
                "pages": [
                    {"title": "Install", "path": "/docs/install", "pages": []},
                    {
                        "title": "All the parts",
                        "path": "/docs/parts",
                        "pages": [
                            {"title": "base", "path": "/docs/parts/base"},
                            {"title": "Lid", "path": "/docs/parts/lid"},
                        ],
                    },
                    {"title": "First", "path": "/docs/first", "pages": []},
                ],
            }
        ]
    }
    following = {path: kept.guide.next for path, kept in book.guides.items()}
    assert {path: link.path for path, link in following.items() if link} == {
        "/docs/install": "/docs/parts",
        "/docs/parts": "/docs/first",
    }


def test_a_folder_in_the_order_given(write: Write) -> None:
    book = _site(_shelf(write), "install", "first", Folder("parts", ("lid", "base"))).book
    assert [each.path for each in book.menu.sections[0].pages[2].pages] == [
        "/docs/parts/lid",
        "/docs/parts/base",
    ]


def test_where_a_change_is_suggested(write: Write) -> None:
    folder = _shelf(write)
    pages = ("install", "first", Folder("parts"))
    guides = _site(folder, *pages, edit="https://git.test/a/edit/{file}").book.guides
    assert guides["/docs/parts/lid"].guide.edit == "https://git.test/a/edit/parts/lid.md"
    assert guides["/docs/parts/base"].guide.edit is None
    assert _site(folder, *pages).book.guides["/docs/install"].guide.edit is None


def test_docs_itself_is_the_first_guide_or_the_index(write: Write) -> None:
    book = _site(
        _shelf(write), "first", "install", Folder("parts"), moved={"setup": "install"}
    ).book
    for asked, answers in (
        ("/docs", "/docs/first"),
        ("/docs/setup", "/docs/install"),
        ("/docs/install", "/docs/install"),
    ):
        found = book.find(asked)
        assert found is not None
        assert found.guide.path == answers
    assert book.find("/docs/nothing") is None
    book = _site(write({"index": "Hello."}), "index", "first", "install", Folder("parts")).book
    found = book.find("/docs")
    assert found is not None
    assert found.guide.path == "/docs"


# --- what the site is told --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "told"),
    [
        ("---\ntitle: One\n---", "one.md:1: it has no summary."),
        ("---\ntitle: One\nsummary: Two", 'one.md:1: the opening "---" is never closed'),
        ("---\ntitle: One\nsummary: Two\nautor: Me\n---", 'one.md:4: "autor: Me" isn\'t one of'),
        ("---\ntitle: One\ntitle: One\nsummary: Two\n---", "one.md:3: title is said twice."),
        ("---\ntitle:\nsummary: Two\n---", "one.md:2: title is empty."),
        (f"---\ntitle: {'a' * 121}\nsummary: Two\n---", "one.md:2: title is over 120 characters."),
        ("---\ntitle: One\nsummary: Two\nwide: maybe\n---", "one.md:4: wide is yes or no"),
        ("---\ntitle: One\nsummary: Two\nbadge: New\ntone: pink\n---", "one.md:5: tone is one of"),
        ("---\ntitle: One\nsummary: Two\ntone: info\n---", "one.md:1: tone colors a badge"),
        ("# One", "one.md:5: a heading is ## or ###"),
        ("#### One", "one.md:5: a heading is ## or ###"),
        ("One\n===", "one.md:5: the words from here on make a heading with no address"),
        ("<h2>One</h2>", "one.md:5: the words from here on make a heading with no address"),
        ("## Same\n\n## Same", 'one.md:7: "#same" is on line 5 already'),
        ("## Hi {#Hi there}", "one.md:5: {#Hi there} isn't an address"),
        ("## 日本", 'one.md:5: "日本" makes no address of its own'),
        ("## Main", 'one.md:5: "#main" is the page\'s own'),
        ("```\nkettle", "one.md:5: code opens with ``` and never closes."),
        ("Hi\n<!--\n## Hidden", "one.md:6: a comment opens with <!-- and never closes."),
        ("<!--\n\n-->\n# One", "one.md:8: a heading is ## or ###"),
        ("```\n```", "one.md:5: a block of code is empty."),
        ("```bash title=x\nkettle\n```", "one.md:5: code opens with ``` and its language"),
        ("1. Do\n\n   ```\n   kettle\n   ```", "one.md:7: code starts at the line's first letter"),
        ("[Out][1]\n\n[1]: https://example.com", "one.md:7: a link's address goes with its words"),
        ("Hot[^1]\n\n[^1]: Very.", "one.md:7: a link's address goes with its words"),
        ("![A](/a.png)", "one.md:5: a picture gives its size after it"),
        ("![](/a.png) 10x10", "one.md:5: a picture says what it shows"),
        ("![A](a.png) 10x10", "one.md:5: a picture is a file of the site's web app"),
        ("Words\n![A](/a.png) 10x10", "one.md:6: a picture is a line of its own"),
        ("So ![A](/a.png) it is", "one.md:5: a picture is a line of its own, not among"),
        ("Hi\n\nand [it](gone.md)", "one.md:7: gone.md isn't a guide's file"),
        ("[it](gone)", "one.md:5: gone isn't a guide's file"),
        ("[it](#gone)", "one.md:5: one.md has no place called #gone."),
        ("[it](/docs/one)", "one.md:5: link to a guide by its file, not its address: /docs/one."),
        ("::: say\nHi", "one.md:5: ::: say is never closed"),
        ("::: say\n:::", "one.md:5: ::: say has nothing to say."),
        ("::: say so\nHi\n:::", "one.md:5: ::: say takes no words after it"),
        ("::: tip\nHi\n:::", "one.md:5: ::: tip isn't one of say, note"),
        (":::", 'one.md:5: ":::" closes a block, and none is open here.'),
        ("::: note\n::: say\nHi\n:::\n:::", "one.md:6: a block can't be inside another"),
        ("::: note\n:::", "one.md:6: this part of ::: note is empty."),
        ("::: note\n## Hi\n:::", "one.md:6: a heading can't be inside ::: note."),
        ("::: tabs\n== A\nHi\n== B\nHi\n:::", "one.md:5: ::: tabs says what's chosen"),
        ("::: tabs Tool\n== A\nHi\n:::", "one.md:5: ::: tabs has two or more parts"),
        ("::: tabs Tool\n== A\nHi\n== A\nHi\n:::", 'one.md:6: "== A" is in this block twice.'),
        ("::: rows\nHi\n:::", 'one.md:5: ::: rows has rows, each under "== Its name".'),
        ("::: rows\n== A\n```\nHi\n```\n:::", "one.md:7: ::: rows holds words"),
        ("::: choose\n== A\nHi\n:::", "one.md:5: ::: choose has two parts"),
        ("## A\n\n::: choose\n== A\nHi\n== B\nHi\n:::", 'one.md:8: "#a" is on line 5 already'),
    ],
)
def test_a_broken_guide_is_told_by_its_line(write: Write, body: str, told: str) -> None:
    faults = _faults(write, body)
    assert any(each.startswith(told) for each in faults), faults


def test_every_fault_is_told_at_once(write: Write) -> None:
    folder = write({"one": "# One\n\n[Two](two.md)", "three": "Hi.", "Four": "Hi.", "a/b/c": "Hi."})
    with pytest.raises(ValueError, match="docs can't use the guides in") as told:
        _site(folder, "one", "one", "five", moved={"three": "one", "a b": "one", "six": "seven"})
    for fault in (
        "Four.md: a name is lowercase letters, digits and single hyphens.",
        "a/b/c.md: a guide is one folder deep at most.",
        "one.md:5: a heading is ## or ###",
        "one.md:7: two.md isn't a guide's file",
        "the menu names one twice.",
        "the menu's \"Start here\" names five, and there's no five.md.",
        "three.md: the menu doesn't name it, so nobody would find it.",
        "moved: three is a guide's address still.",
        "moved: 'a b' isn't an old guide's name",
        "moved: six goes to seven, and there's no seven.md.",
    ):
        assert fault in str(told.value), str(told.value)


def test_two_files_cant_have_one_address(write: Write) -> None:
    folder = write({"parts": "Hi.", "parts/index": "Hi."})
    with pytest.raises(ValueError, match=r"parts.md: /docs/parts is parts/index.md's address too"):
        _site(folder, "parts", Folder("parts"))


def test_what_the_options_refuse(write: Write, tmp_path: Path) -> None:
    folder = write({"one": "Hi."})
    with pytest.raises(ValueError, match="folder of guides isn't there"):
        _site(tmp_path / "nowhere", "one")
    for edit in ("http://git.test/{file}", "https://git.test/one.md", "{file}"):
        with pytest.raises(ValueError, match="edit is an https address"):
            _site(folder, "one", edit=edit)
    with pytest.raises(ValueError, match="menu is a tuple of Sections"):
        Docs(folder, ("one",))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="tuple of guides' names and Folders"):
        Section("Start", "one")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="needs a title"):
        Section(" ", ("one",))
    with pytest.raises(ValueError, match="tuple of guides' names"):
        Folder("parts", "one")  # type: ignore[arg-type]
    (folder / "one.md").write_bytes(b"\xff\xfe")
    with pytest.raises(ValueError, match="isn't saved as UTF-8"):
        _site(folder, "one")


def test_the_harness_guides_are_whole() -> None:
    """Between them they use every part a guide may have."""
    from harness.options import DOCS

    kinds = {part.kind for kept in DOCS.book.guides.values() for part in kept.guide.parts}
    assert kinds == {
        "words",
        "heading",
        "code",
        "picture",
        "say",
        "note",
        "tabs",
        "choose",
        "rows",
    }
