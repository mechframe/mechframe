"""A module that calls what the kernel added at a dev build requires that
build (decision 0102): until 1.0.0 the kernel is `0.1.0-dev.N`, N stepped at
each kernel contract change, so `mechframe add` and `mechframe check` refuse
the module on an older kernel rather than let it fail without a word."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from mechframe.ranges import satisfies

ROOT = Path(__file__).resolve().parent.parent
KERNEL = json.loads((ROOT / "kernel" / "kernel.json").read_text(encoding="utf-8"))["version"]


def _stacks_a_table(code: str) -> bool:
    """Whether the code gives the kit's `Table` its `stacks`, wherever it comes
    among the tag's own props. What's in quotes or braces is passed over: an
    arrow function's `>` there doesn't end the tag, and another component's
    `stacks` there isn't the table's."""
    for tag in re.finditer(r"<Table\b(?:<[^<>]*>)?", code):
        own, depth, quote = "", 0, ""
        for char in code[tag.end() :]:
            if quote:
                quote = "" if char == quote else quote
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            elif depth == 0 and char in "\"'":
                quote = char
            elif depth == 0 and char == ">":
                break
            elif depth == 0:
                own += char
        if re.search(r"(?<![\w-])stacks(?![\w-])", own):
            return True
    return False


def _arguments(code: str, start: int) -> tuple[list[str], int]:
    """A call's own arguments, or a definition's, from just past its bracket, and
    where they end: a comma in quotes, or in brackets of an argument's own, isn't
    between two of them."""
    found: list[str] = []
    own, depth, quote, at = "", 0, "", start
    for at in range(start, len(code)):
        char = code[at]
        if quote:
            quote = "" if char == quote else quote
        elif char in "\"'`":
            quote = char
            own += char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif char == "," and depth == 0:
            found, own = [*found, own], ""
        else:
            own += char
    return ([*found, own] if own.strip() else found), at + 1


def _tells_a_picker_of_drops(code: str) -> bool:
    """Whether the code gives an uploader's `upload` its fourth argument, `waiting`
    (decision 0115), or is an uploader that takes it: neither compiles on an older
    kernel's `RefUploader`. An argument given by name (`by=by`) is Python's, so
    that `upload` is a module's own, not the web's."""
    code = re.sub(r"(?m)^\s*//.*$", "", code)
    for call in re.finditer(r"\.upload\(", code):
        given, _ = _arguments(code, call.end())
        by_name = any(re.match(r"\s*\w+\s*=(?![=>])", each) for each in given)
        if len(given) >= 4 and not by_name:
            return True
    method = r"(?<![.\w])(?<!def )(?<!function )upload(?::\s*(?:async\s*)?)?\("
    for made in re.finditer(method, code):
        taken, after = _arguments(code, made.end())
        if len(taken) >= 4 and re.match(r"\s*(?:\{|=>|:\s*Promise\b)", code[after:]):
            return True
    return False


def _says_when_a_ref_changed(code: str) -> bool:
    """Whether the code gives a `refs.Ref` its `changed`, or reads one's (decision
    0125): the word alone is in many a module's event names and columns."""
    for call in re.finditer(r"\brefs\.Ref\(", code):
        given, _ = _arguments(code, call.end())
        if any(re.match(r"\s*changed\s*=", each) for each in given):
            return True
    return bool(re.search(r"\b(?:\w+_)?ref\.changed\b", code))


def _gives_its_words(code: str) -> bool:
    """Whether the code gives a `server_copy.Page` its `text` (decision 0161)."""
    for call in re.finditer(r"\bserver_copy\.Page\(", code):
        given, _ = _arguments(code, call.end())
        if any(re.match(r"\s*(?:#[^\n]*\n\s*)*text\s*=", each) for each in given):
            return True
    return False


def _names_an_email(code: str) -> bool:
    """Whether the code gives an email its `kind`, or a template its `label` or
    `lasts` (decision 0128): each is a word another call may take too."""
    for call in re.finditer(r"\b(queue_message|email\.Template)\(", code):
        given, _ = _arguments(code, call.end())
        words = r"\s*kind\s*=" if call.group(1) == "queue_message" else r"\s*(?:label|lasts)\s*="
        if any(re.match(words, each) for each in given):
            return True
    return False


def _presses_an_attention(code: str) -> bool:
    """Whether the code gives the kit's `Attention` a button (`onPress`, decision
    0126): the tag is read to its own `>`, past an arrow function's in braces."""
    for tag in re.finditer(r"<Attention\b", code):
        depth, at = 0, tag.end()
        for at in range(tag.end(), len(code)):
            depth += {"{": 1, "}": -1}.get(code[at], 0)
            if code[at] == ">" and depth == 0:
                break
        if re.search(r"\bonPress\b", code[tag.end() : at]):
            return True
    return False


def _names_a_heading_s_place(code: str) -> bool:
    """Whether the code gives the server copy's `h2` or `h3` its `id` (decision 0146),
    not one of the words inside it."""
    for call in re.finditer(r"\bh[23]\(", code):
        given, _ = _arguments(code, call.end())
        if any(re.match(r"\s*id\s*=", each) for each in given):
            return True
    return False


#: `uploads.begin` given `parts`, among arguments that may call something themselves.
_BEGINS_IN_PARTS = r"\.begin\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*?(?<!\w)parts="  # two calls deep
#: `sendFile` imported from the web kernel, not a module's own of that name.
_TAKES_SEND_FILE = r"\bimport\s*\{[^}]*\bsendFile\b[^}]*\}\s*from\s*[\"']@/kernel[\"']"
#: The web kernel's `<History>`, told whose versions they are; a module's own of that name isn't.
_DRAWS_HISTORY = r"<History\s(?:[^<>]|=>)*?\btype="
#: A note's `action` runs something; the kit's other `action`s take `to` or `onPress`.
_GIVES_A_NOTE_A_BUTTON = r"\baction:\s*\{[^{}]*\brun\b|\buseTrashNote\b"

#: What each dev build added that a module may call, found in its code by a
#: pattern, or by a reader where a pattern can't tell.
ADDED: dict[str, dict[str, str | Callable[[str], bool]]] = {
    "0.1.0-dev.1": {
        "decision 0092, refs pins": r"\b(pin|deleting)=True\b",
        "decision 0097, an admin page any of several permissions open": r"\banyOf\b",
        "decision 0100, jobs.oldest": r"\bjobs\.oldest\(",
        "decision 0101, kernel.session_live": r"\bsession_live\b",
    },
    "0.1.0-dev.2": {
        "decision 0105, kernel.people": (
            r"\bkernel_people\b"
            r"|\bpeople\.(accounts|at_address|by_ids|can|holders|holding|roles|Person)\b"
        ),
        "decision 0105, uploads.key_of": r"\buploads\.key_of\(",
    },
    "0.1.0-dev.3": {
        "decision 0099, the kit's Table that stacks on a phone": _stacks_a_table,
    },
    "0.1.0-dev.5": {
        "decision 0104, auth.news.requested": r"\bauth\.news\.requested\b",
        "decision 0104, the slot auth.sign_up": r"[\"']auth\.sign_up[\"']",
    },
    "0.1.0-dev.6": {
        "decision 0111, step-up/recent": r"/api/auth/step-up/recent\b",
        "decision 0111, Google's button tokens": r"--mf-color-provider-google-",
    },
    "0.1.0-dev.9": {
        "decision 0112, Discord's button tokens": r"--mf-color-provider-discord-",
    },
    "0.1.0-dev.10": {
        "decision 0115, uploads.begin's parts": _BEGINS_IN_PARTS,
        # By the call alone, so a renamed import is found too.
        "decision 0115, uploads.part_links": r"\.part_links\(",
        "decision 0115, storage's parts": (
            r"\.(begin_parts|signed_part|list_parts|join_parts|drop_parts)\("
        ),
        "decision 0115, the web kernel's sendFile": _TAKES_SEND_FILE,
    },
    "0.1.0-dev.11": {
        "decision 0115, an uploader's `waiting`": _tells_a_picker_of_drops,
    },
    "0.1.0-dev.12": {
        "decision 0125, a Ref's caution": r"\bcaution=|\b(?:\w+_)?ref\.caution\b",
        "decision 0125, when a Ref changed": _says_when_a_ref_changed,
    },
    "0.1.0-dev.13": {
        "decision 0126, a settle after a restore": r"\basync def settle\(\s*db\b",
        "decision 0126, kernel.recovery": r"\brecovery\.(settle|Settled|SettleFailed)\b",
        "decision 0126, a bucket as a whole": (
            r"\bstorage\.(list_files|read_range|put_back|ListedFile)\b"
        ),
        "decision 0126, an Attention's button": _presses_an_attention,
    },
    "0.1.0-dev.14": {
        "decision 0128, an email's kind, label or lasts": _names_an_email,
        "decision 0128, what a module says of its mail": (
            r"\bEMAIL_SKIPS\b|\bemail\.(skipped|outcome|Outcome)\b"
        ),
        "decision 0128, a watch on the mail": (
            r"\bemail\.(Watch|Message|Ended|Standing|standing|retry|forget|about|skip_words|sends)\b"
        ),
    },
    "0.1.0-dev.15": {
        "decision 0134, versions and the trash": r"\bkernel import [^\n]*\brevisions\b|\brevisions\.\w+\(",
        "decision 0134, a term by its id": r"\btaxonomy\.by_ids\(",
        "decision 0134, the route table": r"\bserver_copy\.routes\(",
        "decision 0134, the versions in an editor": _DRAWS_HISTORY,
        "decision 0134, a note's button": _GIVES_A_NOTE_A_BUTTON,
    },
    "0.1.0-dev.16": {
        # FastAPI's own page took the address with DEBUG on, ahead of any module's.
        "decision 0146, /docs left to the site": r"[\"']/docs[\"'/]",
        "decision 0146, a heading's place in the server copy": _names_a_heading_s_place,
    },
    "0.1.0-dev.18": {
        "decision 0148, light and dark on one site": r"\b(ColorSchemeButton|useColorScheme)\b",
    },
    "0.1.0-dev.19": {
        "decision 0149, the site read as a visitor gets it": (
            r"\bserver_copy\.(listed|read|editors|hidden)\(|\bserver_copy\.(NotServed|Read|Listed)\b"
        ),
        "decision 0149, a picture made for a page": r"\bserver_copy\.Pictures?\b",
    },
    "0.1.0-dev.20": {
        "decision 0150, asking an address a person typed": (
            r"\boutside\.(client|use|Refused|NoSuchHost|is_public)\b"
        ),
    },
    "0.1.0-dev.27": {
        "decision 0159, a way out while the module is off": r"\bopt_out\b|\bwhileOff\b|\"while_off\"",
        "decision 0159, the last look before an email goes": r"\bEMAIL_CHECKS\b|\bemail\.Check\b",
    },
    "0.1.0-dev.28": {
        "decision 0155, finding a thing and putting it in": r"\b(ItemPicker|ItemSearch)\b",
    },
    "0.1.0-dev.29": {
        "decision 0156, rows put in order": r"\bSortList\b",
    },
    "0.1.0-dev.30": {
        "decision 0157, files put in": r"\b(UploadBox|UploadBar|fileSize)\b",
    },
    "0.1.0-dev.31": {
        "decision 0158, a day or a time picked": r"\b(DatePicker|isoOf|localOf|timeProblem)\b",
    },
    "0.1.0-dev.32": {
        "decision 0153, the proof of a sale": r"\bproof\.(Fact|Proof|Given|about)\b",
    },
    "0.1.0-dev.33": {
        "decision 0154, where an old address went": (
            r"\bserver_copy\.(Finder|By|own_path)\b|\bwhole=False\b|\bread\.(away|found)\b"
            r"|\bMoved\([^\n]*\baway="
        ),
    },
    "0.1.0-dev.34": {
        "decision 0160, a tool over the site's pages, a browser in words and the flag": (
            r"[\"']site\.tools[\"']|\bdevice_label\b|\bicon: \"flag\"|<Icon name=\"flag\""
        ),
    },
    "0.1.0-dev.35": {
        "decision 0161, a file a module makes": (
            r"\bMADE_FILES\b|\bserver_copy\.(Files|File|Alternate)\b"
        ),
        "decision 0161, what's new whoever publishes it": r"\blifecycle\.(kinds|newest|Kind|Live)\b",
        "decision 0161, a page's own words": _gives_its_words,
        "decision 0161, a preview's words and where its picture is from": (
            r"\bpreview\.(text|image_from)\b"
        ),
    },
    "0.1.0-dev.37": {
        "decision 0165, a thing tried with nothing kept": r"\brehearsal\.(Rehearsal|NotNow)\b",
        "decision 0165, another site's certificate": (
            r"\boutside\.(Certificate|certificate|certificate_fault)\b"
        ),
    },
    "0.1.0-dev.38": {
        "decision 0166, an error a visitor's browser hit": r"\bpage_errors\b.*\bPageError\b",
    },
    "0.1.0-dev.39": {
        "decision 0168, what becomes of people in a test copy": r"\bmade_up\.(MadeUp|plan|make)\b",
        "decision 0168, nothing leaves a test copy": r"\bcopies\.(quiet|known)\(",
    },
}
#: The build before each, which the module's range must refuse.
BEFORE = {
    "0.1.0-dev.1": "0.1.0-dev.0",
    "0.1.0-dev.2": "0.1.0-dev.1",
    "0.1.0-dev.3": "0.1.0-dev.2",
    "0.1.0-dev.5": "0.1.0-dev.4",
    "0.1.0-dev.6": "0.1.0-dev.5",
    "0.1.0-dev.9": "0.1.0-dev.8",
    "0.1.0-dev.10": "0.1.0-dev.9",
    "0.1.0-dev.11": "0.1.0-dev.10",
    "0.1.0-dev.12": "0.1.0-dev.11",
    "0.1.0-dev.13": "0.1.0-dev.12",
    "0.1.0-dev.14": "0.1.0-dev.13",
    "0.1.0-dev.15": "0.1.0-dev.14",
    "0.1.0-dev.16": "0.1.0-dev.15",
    "0.1.0-dev.18": "0.1.0-dev.17",
    "0.1.0-dev.19": "0.1.0-dev.18",
    "0.1.0-dev.20": "0.1.0-dev.19",
    "0.1.0-dev.27": "0.1.0-dev.26",
    "0.1.0-dev.28": "0.1.0-dev.27",
    "0.1.0-dev.29": "0.1.0-dev.28",
    "0.1.0-dev.30": "0.1.0-dev.29",
    "0.1.0-dev.31": "0.1.0-dev.30",
    "0.1.0-dev.32": "0.1.0-dev.31",
    "0.1.0-dev.33": "0.1.0-dev.32",
    "0.1.0-dev.34": "0.1.0-dev.33",
    "0.1.0-dev.35": "0.1.0-dev.34",
    "0.1.0-dev.37": "0.1.0-dev.36",
    "0.1.0-dev.38": "0.1.0-dev.37",
    "0.1.0-dev.39": "0.1.0-dev.38",
}


def _modules() -> list[Path]:
    return sorted(
        found.parent
        for found in (ROOT / "modules").glob("*/module.json")
        if not found.parent.name.startswith("_") or found.parent.name == "_template"
    )


def _code(module: Path) -> str:
    """The module's own backend and web code, its styles among it, its tests left out."""
    files = [
        *(module / "backend").rglob("*.py"),
        *(module / "web").rglob("*.ts*"),
        *(module / "web").rglob("*.css"),
    ]
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in files
        if "tests" not in path.relative_to(module).parts
        and not path.name.endswith(".test.tsx")
        and not path.name.endswith(".test.ts")
        and path.name != "schema.ts"
    )


def _requires(module: Path) -> str:
    manifest = json.loads((module / "module.json").read_text(encoding="utf-8"))
    return str(manifest["requires"]["kernel"])


@pytest.mark.parametrize("module", _modules(), ids=lambda path: path.name)
def test_every_module_takes_this_kernel(module: Path) -> None:
    assert satisfies(KERNEL, _requires(module)), f"{module.name} refuses the kernel {KERNEL}"


@pytest.mark.parametrize("module", _modules(), ids=lambda path: path.name)
def test_a_module_that_calls_a_dev_build_s_addition_requires_that_build(module: Path) -> None:
    code, written = _code(module), _requires(module)
    for build, added in ADDED.items():
        uses = [
            what
            for what, found in added.items()
            if (found(code) if callable(found) else re.search(found, code))
        ]
        if uses:
            assert not satisfies(BEFORE[build], written), (
                f"{module.name} calls {', '.join(uses)}, added at the kernel {build}, "
                f"but its requires.kernel {written!r} takes {BEFORE[build]}"
            )


@pytest.mark.parametrize(
    ("code", "stacks"),
    [
        ("<Table stacks columns={columns} />", True),
        ("<Table\n  rowKey={(row) => row.id}\n  stacks\n/>", True),
        ("<Table<Person> caption='a > b' rows={rows} stacks={narrow}>", True),
        ('<Table caption="It stacks" rows={rows} />', False),
        ("<Table empty={<Other stacks />} rowKey={(row) => row.id} />\nconst stacks = 1;", False),
        ("<Other stacks />", False),
        ("<TableOfContents stacks />", False),
        ("// The <Table> here never stacks\n<Table data-stacks rows={rows} />", False),
    ],
)
def test_a_table_that_stacks_is_found_whatever_its_other_props(code: str, stacks: bool) -> None:
    assert _stacks_a_table(code) is stacks


@pytest.mark.parametrize(
    ("code", "begins"),
    [
        ("await uploads.begin(db, module=MODULE, parts=True)", True),
        (
            "await uploads.begin(\n    db,\n    filename=clean(name(file)),\n    parts=True,\n)",
            True,
        ),
        ("await uploads.begin(db, parts=big)", True),
        ("await upload_api.begin(db, parts=True)", True),
        ("await uploads.begin(db, module=MODULE)\nsplit(name, parts=True)", False),
        ("await uploads.begin(db, filename=clean(name, parts=2))", False),
        ("await uploads.begin(db, spare_parts=True)", False),
    ],
)
def test_an_upload_begun_in_parts_is_found_among_its_other_arguments(
    code: str, begins: bool
) -> None:
    assert bool(re.search(_BEGINS_IN_PARTS, code)) is begins


@pytest.mark.parametrize(
    ("code", "takes"),
    [
        ('import { ApiProblem, sendFile } from "@/kernel";', True),
        ('import {\n  type PartLink,\n  sendFile as send,\n} from "@/kernel";', True),
        ("function sendFile(file: Blob) {}", False),
        ('import { sendFile } from "./send";\nimport { api } from "@/kernel";', False),
        ("// what the kernel's sendFile does", False),
    ],
)
def test_only_the_web_kernels_own_send_file_is_found(code: str, takes: bool) -> None:
    assert bool(re.search(_TAKES_SEND_FILE, code)) is takes


@pytest.mark.parametrize(
    ("code", "tells"),
    [
        ("await uploader.upload(file, sent, signal, waiting);", True),
        (
            "await uploader.upload(\n  file,\n  (sent) => {\n    patch(n, { sent });\n  },\n"
            "  signal,\n  (waiting) => {\n    patch(n, { waiting });\n  },\n);",
            True,
        ),
        ("await uploader.upload(\n  file,\n  sent,\n  signal,\n);", False),
        ("await uploader.upload(file, (sent) => patch(n, { sent, of }), signal);", False),
        ('await uploader.upload(named(file, "a, b"), sent, signal);\nlog(a, b, c, d);', False),
        ("await made.upload(file, sent => told(sent), signal, waiting);", True),
        ("await service.upload(db, await _read(file), filename=file.filename, by=user.id)", False),
        ("async upload(file, sent, signal, waiting) {}", True),
        ("upload: async (file, sent, signal, waiting) => made(file)", True),
        ("upload(\n  f: File,\n  s: S,\n  a: A,\n  w?: W,\n): Promise<{ id: string }> {}", True),
        ("async upload(file, sent, signal) {}", False),
        ("async function upload(list, into, by, at) {}", False),
        ("void upload(list, into, by, at);", False),
        ("async def upload(db, data, filename, by) -> Image: ...", False),
    ],
)
def test_an_uploader_told_of_drops_is_found_by_its_fourth_argument(code: str, tells: bool) -> None:
    assert _tells_a_picker_of_drops(code) is tells


@pytest.mark.parametrize(
    ("code", "says"),
    [
        ("refs.Ref(\n    dish.id,\n    name(dish, 1),\n    live,\n    changed=dish.at,\n)", True),
        ("if ref.changed != choice.about_seen:", True),
        ("seen = dish_ref.changed", True),
        ("refs.Ref(post.id, post.title, line, None, path, True)\nsave(changed=now)", False),
        ("refs.Ref(post.id, says(post, changed=now), line, None, path, True)", False),
        ('events.emit(db, "portfolio.changed", {})', False),
    ],
)
def test_a_ref_told_or_asked_when_it_changed_is_found(code: str, says: bool) -> None:
    assert _says_when_a_ref_changed(code) is says


@pytest.mark.parametrize(
    ("code", "names"),
    [
        ('server_copy.h2("Hours", id="hours")', True),
        ("h3(\n    link(part.title, part.path),\n    id=part.id,\n)", True),
        ('server_copy.h2("Hours")', False),
        ("server_copy.h2(shown(part, id=part.id))", False),
        ("server_copy.section(h2(title), id=part.id)", False),
    ],
)
def test_a_heading_that_names_its_place_is_found(code: str, names: bool) -> None:
    assert _names_a_heading_s_place(code) is names


@pytest.mark.parametrize(
    ("code", "draws"),
    [
        ('<History type="blog.post" id={post.id} version={post.version} />', True),
        ("<History\n  onRestored={() => read()}\n  type={KIND}\n/>", True),
        ("<History shares={state.history} busy={busy} />", False),
        ('<History shares={shares} />\n<Button type="submit">', False),
        ("<HistoryList type={kind} />", False),
    ],
)
def test_only_the_web_kernels_own_history_is_found(code: str, draws: bool) -> None:
    assert bool(re.search(_DRAWS_HISTORY, code)) is draws


@pytest.mark.parametrize(
    ("code", "gives"),
    [
        ('toast({ text, action: { label: "Undo", run: () => void undo() } });', True),
        ("toast({\n  text,\n  action: {\n    label,\n    run,\n  },\n});", True),
        ("const trashed = useTrashNote();", True),
        ('const toTiers = { action: { label: "Go", to: TIERS } };\nrun();', False),
        ('<Attention action={{ label: "Go on", onPress: () => { run(); } }} />', False),
    ],
)
def test_a_note_with_a_button_is_found(code: str, gives: bool) -> None:
    assert bool(re.search(_GIVES_A_NOTE_A_BUTTON, code)) is gives


def test_the_newest_build_named_is_this_kernel_or_older() -> None:
    assert all(satisfies(KERNEL, f">={build}") for build in ADDED)


@pytest.mark.parametrize(
    ("code", "presses"),
    [
        ('<Attention tone="info" action={{ label: "Go", onPress: () => { go(); } }} />', True),
        ("<Attention\n  why={a > b ? x : y}\n  action={{ label, onPress }}\n/>", True),
        (
            '<Attention tone="info" action={{ label: "Go", to: "/x" }} /><Button onPress={go} />',
            False,
        ),
        ("<AttentionList onPress={go} />", False),
        ("action={{ label, onPress }}", False),
    ],
)
def test_an_attention_with_a_button_is_found_by_its_own_tag(code: str, presses: bool) -> None:
    assert _presses_an_attention(code) is presses


@pytest.mark.parametrize(
    ("code", "names"),
    [
        ('await email.queue_message(db, to, made(a, b), text, kind="shop.receipt")', True),
        ('email.Template(\n    subject="Hi (you)",\n    text="Hi",\n    label="Hello",\n)', True),
        ('email.Template(subject="Hi", text="Hi", lasts=timedelta(days=1))', True),
        ("await email.queue_message(db, to, subject, text(kind=1))", False),
        ('email.Template(subject="label=", text="Hi")', False),
        ('refs.Ref(label="Hi", kind="blog.post")', False),
    ],
)
def test_an_email_named_for_staff_is_found(code: str, names: bool) -> None:
    assert _names_an_email(code) is names


@pytest.mark.parametrize(
    ("code", "gives"),
    [
        ("server_copy.Page(title, words,\n    # Its own.\n    text=body,\n)", True),
        ("server_copy.Page(title, p(text=body), image=text)", False),
        ("Item(title, text=body)", False),
    ],
)
def test_a_page_that_gives_its_own_words_is_found(code: str, gives: bool) -> None:
    assert _gives_its_words(code) is gives
