"""`mechframe twin` and `new --twin` (decision 0148): a second theme for a site,
its own theme's light or dark other, so visitors choose."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mechframe import lock, modules, twin
from mechframe.__main__ import main

from .conftest import tree, write
from .test_upgrade import commit, git

INDEX = '<html data-theme="machined-light"></html>\n'
BOTH = (
    '<html data-theme="machined-light" data-theme-light="machined-light" '
    'data-theme-dark="machined-dark"></html>\n'
)


@pytest.fixture
def repo(maker: Path) -> Path:
    """`maker` in Git."""
    write(maker / ".gitignore", "node_modules/\ndist/\n.venv/\n__pycache__/\n")
    git(maker, "init", "-q", "-b", "main")
    commit(maker, "first")
    return maker


@pytest.fixture
def site(repo: Path, tmp_path: Path) -> Path:
    folder = tmp_path / "site"
    assert main(["new", str(folder), "--root", str(repo)]) == 0
    return folder


def turn(repo: Path, site: Path, theme: str, *extra: str) -> int:
    return main(["twin", theme, "--site", str(site), "--root", str(repo), *extra])


def test_on_then_off_leaves_the_site_as_it_was(repo: Path, site: Path) -> None:
    before = tree(site)
    assert turn(repo, site, "machined-dark") == 0
    after = tree(site)
    assert after["web/index.html"].decode() == BOTH
    assert after["web/src/main.tsx"].decode() == (
        '// The theme, then the app.\nimport "./theme/tokens.css";\n'
        'import "./theme/twin.css";\n\nimport "@/kernel";\n'
    )
    assert (
        after["web/src/theme/twin.css"]
        == (repo / "themes" / "machined-dark" / "tokens.css").read_bytes()
    )
    assert lock.read(site)["twin"] == "machined-dark"
    changed = {path for path in after if after[path] != before.get(path)}
    assert changed == {twin.CSS, twin.MAIN, twin.INDEX, lock.NAME}

    assert turn(repo, site, "none") == 0
    assert tree(site) == before


def test_a_new_site_with_both_is_the_site_that_turned_it_on(
    repo: Path, site: Path, tmp_path: Path
) -> None:
    turn(repo, site, "machined-dark")
    both = tmp_path / "both" / "site"  # the same name, since the site's files have it
    made = ["new", str(both), "--twin", "machined-dark", "--root", str(repo)]
    assert main([*made, "--dry-run"]) == 0
    assert not both.exists()
    assert main(made) == 0
    assert tree(both) == tree(site)


def test_a_dark_site_gets_a_light_twin(repo: Path, tmp_path: Path) -> None:
    folder = tmp_path / "dark"
    made = ["new", str(folder), "--theme", "machined-dark", "--twin", "machined-light"]
    assert main([*made, "--root", str(repo)]) == 0
    assert (folder / "web" / "index.html").read_text("utf-8") == (
        '<html data-theme="machined-dark" data-theme-light="machined-light" '
        'data-theme-dark="machined-dark"></html>\n'
    )


def test_a_dry_run_says_it_and_writes_nothing(
    repo: Path, site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = tree(site)
    capsys.readouterr()
    assert turn(repo, site, "machined-dark", "--dry-run", "--json") == 0
    said = json.loads(capsys.readouterr().out)
    assert said["files"] == sorted([twin.CSS, twin.MAIN, twin.INDEX])
    assert (said["twin"], said["was"], said["wrote"]) == ("machined-dark", None, False)
    assert turn(repo, site, "machined-dark", "--dry-run") == 0
    assert "Nothing was written." in capsys.readouterr().out
    assert tree(site) == before


def test_turning_it_on_again_changes_nothing_and_keeps_the_sites_own_colours(
    repo: Path, site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    turn(repo, site, "machined-dark")
    edited = (site / twin.CSS).read_text("utf-8") + "/* the site's own */\n"
    write(site / twin.CSS, edited)
    capsys.readouterr()
    assert turn(repo, site, "machined-dark") == 0
    assert "Nothing to do" in capsys.readouterr().out
    assert (site / twin.CSS).read_text("utf-8") == edited


def test_none_with_no_twin_leaves_a_file_of_the_sites_own(
    repo: Path, site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(site / twin.CSS, "/* the site's own */\n")
    text = (site / twin.MAIN).read_text("utf-8")
    line = 'import "./theme/tokens.css";\n'
    write(site / twin.MAIN, text.replace(line, f'{line}import "./theme/twin.css";\n'))
    before = tree(site)
    capsys.readouterr()
    assert turn(repo, site, "none") == 0
    assert "machined-light alone already. Nothing to do." in capsys.readouterr().out
    assert tree(site) == before


def test_an_import_with_a_comment_goes_with_its_file(repo: Path, site: Path) -> None:
    before = tree(site)
    turn(repo, site, "machined-dark")
    line = 'import "./theme/twin.css";'
    text = (site / twin.MAIN).read_text("utf-8")
    write(site / twin.MAIN, text.replace(line, f"{line} // the dark one"))
    kept = tree(site)
    assert turn(repo, site, "machined-dark") == 0
    assert tree(site) == kept
    assert turn(repo, site, "none") == 0
    assert tree(site) == before


def test_an_import_that_cant_go_alone_is_refused_with_nothing_written(
    repo: Path, site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    turn(repo, site, "machined-dark")
    line = 'import "./theme/twin.css";'
    text = (site / twin.MAIN).read_text("utf-8")
    write(site / twin.MAIN, text.replace(line, f'{line} import "./site/own.css";'))
    before = tree(site)
    assert turn(repo, site, "none") == 2
    assert "a line of its own" in capsys.readouterr().err
    assert tree(site) == before


def test_an_html_tag_in_a_comment_isnt_the_page_s(repo: Path, site: Path) -> None:
    """The page's own tag is the one a browser reads, however its attributes are quoted."""
    said = '<!-- Was: <html data-theme="old"> -->\n<html lang=en data-theme=machined-light>\n'
    write(site / twin.INDEX, said)
    assert turn(repo, site, "machined-dark") == 0
    names = 'data-theme-light="machined-light" data-theme-dark="machined-dark"'
    assert (site / twin.INDEX).read_text("utf-8") == said.replace(
        "data-theme=machined-light>", f"data-theme=machined-light {names}>"
    )
    assert turn(repo, site, "none") == 0
    assert (site / twin.INDEX).read_text("utf-8") == said


def test_two_runs_dont_write_to_one_site(
    repo: Path, site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(site / modules.BUSY, "")
    before = tree(site)
    assert turn(repo, site, "machined-dark") == 2
    assert "Another run of mechframe is writing" in capsys.readouterr().err
    assert tree(site) == before


def test_the_sites_own_html_tag_and_lines_are_kept(repo: Path, site: Path) -> None:
    own = '<!doctype html>\r\n<html lang="es" class="a"\r\n      data-theme="machined-light" dir="ltr">\r\n'
    (site / twin.INDEX).write_bytes(own.encode())
    main_tsx = "import './theme/tokens.css'\r\nimport \"./own.css\";\r\n"
    (site / twin.MAIN).write_bytes(main_tsx.encode())
    assert turn(repo, site, "machined-dark") == 0
    assert (site / twin.INDEX).read_bytes().decode() == own.replace(
        'dir="ltr">',
        'dir="ltr" data-theme-light="machined-light" data-theme-dark="machined-dark">',
    )
    assert (site / twin.MAIN).read_bytes().decode() == (
        'import \'./theme/tokens.css\'\r\nimport "./theme/twin.css";\r\nimport "./own.css";\r\n'
    )
    assert turn(repo, site, "none") == 0
    assert (site / twin.INDEX).read_bytes().decode() == own
    assert (site / twin.MAIN).read_bytes().decode() == main_tsx


@pytest.mark.parametrize(
    ("theme", "says"),
    [
        ("vibrant-mindz", "are both light"),  # this small checkout's is
        ("machined-light", "is the site's theme already"),
        ("nope", "There's no theme nope in the MechFrame this site has"),
        ("../machined-dark", "There's no theme"),
    ],
)
def test_a_theme_that_cant_be_its_twin_is_refused(
    repo: Path, site: Path, theme: str, says: str, capsys: pytest.CaptureFixture[str]
) -> None:
    before = tree(site)
    assert turn(repo, site, theme) == 2
    assert says in capsys.readouterr().err
    assert tree(site) == before


@pytest.mark.parametrize(
    ("path", "text", "says"),
    [
        (twin.INDEX, '<html data-theme="other"></html>\n', "doesn't say data-theme"),
        (twin.INDEX, "<p>No tag</p>\n", "doesn't say data-theme"),
        (twin.MAIN, 'import "./styles.css";\n', "doesn't import"),
        (twin.CSS, "a {}\n", "is a file of the site's own"),
    ],
)
def test_a_site_changed_by_hand_is_refused_with_nothing_written(
    repo: Path, site: Path, path: str, text: str, says: str, capsys: pytest.CaptureFixture[str]
) -> None:
    write(site / path, text)
    before = tree(site)
    assert turn(repo, site, "machined-dark") == 2
    assert says in capsys.readouterr().err
    assert tree(site) == before


def test_a_kernel_from_before_is_told_to_upgrade(
    repo: Path, site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (site / twin.KERNEL_PART).unlink()
    assert turn(repo, site, "machined-dark") == 2
    assert "upgrade all" in capsys.readouterr().err


def test_a_write_that_fails_puts_everything_back(
    repo: Path, site: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = tree(site)
    real = twin._put
    failed = []

    def failing(path: Path, data: bytes | None) -> None:
        if path.name == "index.html" and not failed:
            failed.append(path)
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(twin, "_put", failing)
    with pytest.raises(OSError, match="disk full"):
        twin.turn(site, "machined-dark", root=repo)
    assert tree(site) == before


def test_new_refuses_a_twin_that_isnt_one(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "x"
    for theme, says in (("nope", "There's no theme nope"), ("vibrant-mindz", "are both light")):
        assert main(["new", str(folder), "--twin", theme, "--root", str(repo)]) == 2
        assert says in capsys.readouterr().err
        assert not folder.exists()


def test_the_twins_tokens_come_from_the_sites_own_commit_and_upgrade_brings_the_newer(
    repo: Path, site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    theme = repo / "themes" / "machined-dark" / "tokens.css"
    first = theme.read_bytes()
    write(theme, first.decode().replace("{\n", "{\n  --mf-new: 1;\n"))
    commit(repo, "second")
    assert turn(repo, site, "machined-dark") == 0
    assert (site / twin.CSS).read_bytes() == first

    upgrade = ["upgrade", "kernel", "--site", str(site), "--root", str(repo)]
    assert main(upgrade) == 0
    assert (site / twin.CSS).read_bytes() == theme.read_bytes()
    assert (site / twin.INDEX).read_text("utf-8") == BOTH
    assert lock.read(site)["twin"] == "machined-dark"

    (repo / "themes" / "machined-dark" / "tokens.css").unlink()
    commit(repo, "gone")
    capsys.readouterr()
    assert main(upgrade) == 2
    assert "has no theme machined-dark" in capsys.readouterr().err


def test_the_real_themes_and_the_real_template_pair_up() -> None:
    root = Path(__file__).resolve().parents[2]
    light = (root / "themes" / "machined-light" / "tokens.css").read_text("utf-8")
    night = (root / "themes" / "machined-dark" / "tokens.css").read_text("utf-8")
    pair = twin.paired("machined-light", light, "machined-dark", night)
    assert pair == ("machined-light", "machined-dark")
    template = root / "templates" / "site" / "web"
    index = (template / "index.html").read_text("utf-8").replace("__THEME__", "machined-light")
    assert 'data-theme-dark="machined-dark"' in twin.in_index(index, "machined-light", pair)
    assert "twin.css" in twin.in_main((template / "src" / "main.tsx").read_text("utf-8"), True)
