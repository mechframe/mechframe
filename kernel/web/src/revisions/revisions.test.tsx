// An editor's versions and the note after a delete (decision 0134; `dev plans/contracts/revisions.md`).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { renderWithKernel, testUser } from "../../testing";
import { problem, routedFetch, type Answer } from "../test-fetch";
import { History, type VersionBack } from "./History";
import { useTrashNote } from "./useTrashNote";

const POST = "00000000-0000-4000-8000-00000000000a";
const id = (n: number) => `00000000-0000-4000-8000-0000000000${String(n).padStart(2, "0")}`;
const REVISIONS = "/api/kernel/admin/revisions";
const TRASH = "/api/kernel/admin/trash";

const row = (number: number, more: Record<string, unknown> = {}) => ({
  id: id(number),
  number,
  at: `2026-12-${String(10 + number)}T15:00:00Z`,
  by: "Ann Example",
  too_big: false,
  now: false,
  ...more,
});

const VERSIONS = { items: [row(4, { now: true }), row(3, { by: null }), row(2, { too_big: true }), row(1)], live: true, next_cursor: null };

const shown = (more: Record<string, unknown> = {}) => ({
  id: id(1),
  number: 1,
  at: "2026-12-11T15:00:00Z",
  by: "Ann Example",
  too_big: false,
  live: true,
  changes: [
    { key: "title", label: "Title", then: "The spring tour", now: "The autumn tour" },
    { key: "category", label: "Category", then: "", now: "News" },
  ],
  ...more,
});

function answers(more: Record<string, Answer | ((request: Request) => Answer)> = {}) {
  return routedFetch({
    [`GET ${REVISIONS}`]: { status: 200, body: VERSIONS },
    [`GET ${REVISIONS}/${id(1)}`]: { status: 200, body: shown() },
    [`GET ${REVISIONS}/${id(3)}`]: { status: 200, body: shown({ id: id(3), number: 3, changes: [] }) },
    [`POST ${REVISIONS}/${id(1)}/restore`]: { status: 200, body: { version: 5, left_out: [] } },
    ...more,
  });
}

const staff = testUser({ roles: ["editor"], permissions: ["blog.post.write"] });

function editor({ unsaved = false, onRestored = () => undefined }: { unsaved?: boolean; onRestored?: (back: VersionBack) => void | Promise<void> } = {}) {
  renderWithKernel(<History type="blog.post" id={POST} version={4} unsaved={unsaved} onRestored={onRestored} />, { session: staff });
  return userEvent.setup();
}

describe("an editor's History", () => {
  it("lists the versions, newest first: when, who, and the one that's live", async () => {
    const { sent } = answers();
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    const dialog = within(screen.getByRole("dialog", { name: "History" }));
    const [now, third, second, first] = await dialog.findAllByRole("listitem");
    expect(now).toHaveTextContent("This is live");
    expect(third).toHaveTextContent("Someone");
    expect(second).toHaveTextContent("Too big to keep");
    expect(first).toHaveTextContent("Ann Example");
    // What it is now, and what wasn't kept, have nothing to open.
    expect(dialog.getAllByRole("button").map((button) => button.textContent)).toHaveLength(3);
    const asked = new URL(sent[0]?.url ?? "");
    expect([asked.searchParams.get("type"), asked.searchParams.get("id")]).toEqual(["blog.post", POST]);
  });

  it("says so when a field's words are the same and what they name isn't", async () => {
    const cover = { key: "cover_id", label: "Cover picture", then: "cover.png", now: "cover.png" };
    answers({ [`GET ${REVISIONS}/${id(1)}`]: { status: 200, body: shown({ changes: [cover] }) } });
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: /Dec 11, 2026/ }));
    expect(await screen.findByRole("region", { name: "Cover picture" })).toHaveTextContent(/cover\.png.*It was a different one then, by the same name\./);
  });

  it("says how a draft is now, not that it's live", async () => {
    answers({ [`GET ${REVISIONS}`]: { status: 200, body: { ...VERSIONS, live: false } } });
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    expect(await screen.findByText("How it is now")).toBeInTheDocument();
    expect(screen.queryByText("This is live")).toBeNull();
  });

  it("shows what differs, the words that would go and the ones that would come back, and brings it back", async () => {
    const { sent } = answers();
    const onRestored = vi.fn();
    const user = editor({ onRestored });
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: /Dec 11, 2026/ }));
    const dialog = within(screen.getByRole("dialog", { name: /^Version from Dec 11, 2026/ }));
    expect(dialog.getByRole("heading", { name: /^Version from/ })).toHaveFocus();
    const title = within(await dialog.findByRole("region", { name: "Title" }));
    expect(title.getByText("autumn").tagName).toBe("DEL");
    expect(title.getByText("spring").tagName).toBe("INS");
    expect(title.getByText("Would go:")).toHaveClass("mf-visually-hidden");
    expect(dialog.getByRole("region", { name: "Category" })).toHaveTextContent("It was empty then.");
    expect(dialog.getByText("This is live on your site")).toBeInTheDocument();
    expect(dialog.queryByText("You have changes that aren't saved")).toBeNull();

    await user.click(dialog.getByRole("button", { name: "Bring back this version" }));
    await waitFor(() => {
      expect(onRestored).toHaveBeenCalledWith({ version: 5, left_out: [] });
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText(/^The version from Dec 11, 2026, .* is back\.$/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "History" })).toHaveFocus();
    const post = sent.find((request) => request.method === "POST");
    expect(await post?.json()).toEqual({ version: 4 });
  });

  it("marks the words of paragraphs that would come back, and not the blank lines between them", async () => {
    const changes = [{ key: "body", label: "Post", then: "Hello.\n\nTwelve nights.\n\nCome along.\n", now: "Hello.\n" }];
    answers({ [`GET ${REVISIONS}/${id(1)}`]: { status: 200, body: shown({ changes }) } });
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: /Dec 11, 2026/ }));
    const post = await screen.findByRole("region", { name: "Post" });
    expect([...post.querySelectorAll("ins")].map((each) => each.textContent)).toEqual(["Twelve nights.", "Come along."]);
    expect(within(post).getAllByText("Would come back:")).toHaveLength(1);
  });

  it("stays until the editor has read the thing again, so nothing typed meanwhile is lost", async () => {
    answers();
    let read: () => void = () => undefined;
    const user = editor({ onRestored: () => new Promise<void>((done) => (read = done)) });
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: /Dec 11, 2026/ }));
    await user.click(await screen.findByRole("button", { name: "Bring back this version" }));
    expect(await screen.findByText(/is back\.$/)).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bringing it back…" })).toBeDisabled();
    read();
    // The dialog gives the focus back once it has gone, so a tick after it leaves the page.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "History" })).toHaveFocus();
    });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("names what couldn't come back, and warns of changes that aren't saved", async () => {
    answers({ [`POST ${REVISIONS}/${id(1)}/restore`]: { status: 200, body: { version: 5, left_out: ["the cover picture", "the topic News"] } } });
    const user = editor({ unsaved: true });
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: /Dec 11, 2026/ }));
    expect(await screen.findByText("You have changes that aren't saved")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Bring back this version" }));
    expect(await screen.findByText(/is back\. It came back without the cover picture and the topic News\.$/)).toBeInTheDocument();
  });

  it("says in the dialog when someone saved meanwhile, and changes nothing", async () => {
    // The server's own words, for an editor that draws theirs beside yours: nothing follows them here.
    const refused = problem(409, "blog.changed");
    refused.body = { ...(refused.body as object), detail: "Someone saved this post since you opened it. Here is how it reads now." };
    answers({ [`POST ${REVISIONS}/${id(1)}/restore`]: refused });
    const onRestored = vi.fn();
    const user = editor({ onRestored });
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: /Dec 11, 2026/ }));
    await user.click(await screen.findByRole("button", { name: "Bring back this version" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Someone saved this since you opened it, so nothing was brought back. Reload the page to see how it reads now, then open History again.",
    );
    expect(screen.queryByText(/Here is how it reads now/)).toBeNull();
    expect(onRestored).not.toHaveBeenCalled();
  });

  it("goes back to the list on the version it was, and offers nothing for one that reads the same", async () => {
    answers();
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: /Dec 13, 2026/ }));
    expect(await screen.findByText(/It reads the same as it does now/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Bring back this version" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "All versions" }));
    expect(await screen.findByRole("button", { name: /Dec 13, 2026/ })).toHaveFocus();
  });

  it("says a thing with no version yet has none", async () => {
    answers({ [`GET ${REVISIONS}`]: { status: 200, body: { items: [], live: false, next_cursor: null } } });
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    expect(await screen.findByText(/^No versions yet/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("says a list or a version that couldn't be read as a failure, never as an empty one", async () => {
    answers({ [`GET ${REVISIONS}`]: problem(403, "kernel.forbidden") });
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    expect(await screen.findByText("The versions couldn't be loaded.")).toBeInTheDocument();
    answers({ [`GET ${REVISIONS}/${id(1)}`]: problem(404, "kernel.revision_not_found") });
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await user.click(await screen.findByRole("button", { name: /Dec 11, 2026/ }));
    expect(await screen.findByText("This version couldn't be loaded.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Bring back this version" })).toBeNull();
  });

  it("keeps the newest and says so when the older ones can't be read, and reads them again", async () => {
    // Nothing was said at all: Show more came back as it was.
    let up = false;
    answers({
      [`GET ${REVISIONS}`]: (request) =>
        !new URL(request.url).searchParams.get("cursor")
          ? { status: 200, body: { items: [row(4, { now: true })], live: true, next_cursor: "4" } }
          : up
            ? { status: 200, body: { items: [row(1)], live: true, next_cursor: null } }
            : problem(500, "kernel.internal_error"),
    });
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The older versions couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByText("This is live")).toBeInTheDocument();
    up = true;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: /Dec 11, 2026/ })).toBeInTheDocument();
    expect(screen.queryByText("The older versions couldn't be loaded.")).toBeNull();
  });

  it("reads the older ones when asked", async () => {
    const pages: Record<string, unknown> = {
      first: { items: [row(4, { now: true })], live: true, next_cursor: "4" },
      next: { items: [row(1)], live: true, next_cursor: null },
    };
    answers({
      [`GET ${REVISIONS}`]: (request) => ({ status: 200, body: pages[new URL(request.url).searchParams.get("cursor") ? "next" : "first"] }),
    });
    const user = editor();
    await user.click(screen.getByRole("button", { name: "History" }));
    await user.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByRole("button", { name: /Dec 11, 2026/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });
});

/** A list that deletes, and goes from the page as an editor does. */
function Deleting() {
  const trashed = useTrashNote();
  const [there, setThere] = useState(true);
  return there ? (
    <button
      type="button"
      onClick={() => {
        setThere(false);
        trashed({ type: "blog.post", id: POST, title: "Spring tour" });
      }}
    >
      Delete
    </button>
  ) : (
    <p>The list</p>
  );
}

const held = { id: id(9), type: "blog.post", label: "Post", thing_id: POST, title: "Spring tour", at: "2026-12-30T10:00:00Z", until: "2027-01-29T10:00:00Z", by: "Ann Example" };
const back = { type: "blog.post", label: "Post", thing_id: POST, title: "Spring tour", link: `/admin/blog/${POST}`, version: 3, live: false, left_out: ["the cover picture"] };

describe("the note after a delete", () => {
  it("has Undo, which puts the thing back and offers to open it", async () => {
    const { sent } = routedFetch({
      [`GET ${TRASH}`]: { status: 200, body: { items: [held], next_cursor: null } },
      [`POST ${TRASH}/${id(9)}/restore`]: { status: 200, body: back },
    });
    const user = userEvent.setup();
    const { router } = renderWithKernel(<Deleting />, { session: staff });
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByText("“Spring tour” moved to Trash.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("“Spring tour” is back, as a draft. It came back without the cover picture.")).toBeInTheDocument();
    expect(screen.queryByText("“Spring tour” moved to Trash.")).toBeNull();
    const asked = new URL(sent[0]?.url ?? "");
    expect([asked.searchParams.get("type"), asked.searchParams.get("thing")]).toEqual(["blog.post", POST]);
    await user.click(screen.getByRole("button", { name: "Open" }));
    expect(router.state.location.pathname).toBe(`/admin/blog/${POST}`);
  });

  it("says when the site shows it already: a song, back on its album", async () => {
    routedFetch({
      [`GET ${TRASH}`]: { status: 200, body: { items: [held], next_cursor: null } },
      [`POST ${TRASH}/${id(9)}/restore`]: { status: 200, body: { ...back, live: true, left_out: [] } },
    });
    const user = userEvent.setup();
    renderWithKernel(<Deleting />, { session: staff });
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("“Spring tour” is back, and on the site.")).toBeInTheDocument();
  });

  it("says so when it isn't in the trash any more", async () => {
    routedFetch({ [`GET ${TRASH}`]: { status: 200, body: { items: [], next_cursor: null } } });
    const user = userEvent.setup();
    renderWithKernel(<Deleting />, { session: staff });
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText(/isn't in the trash any more/)).toBeInTheDocument();
  });

  it("keeps a failure up, in words", async () => {
    routedFetch({
      [`GET ${TRASH}`]: { status: 200, body: { items: [held], next_cursor: null } },
      [`POST ${TRASH}/${id(9)}/restore`]: problem(409, "blog.slug_taken"),
    });
    const user = userEvent.setup();
    renderWithKernel(<Deleting />, { session: staff });
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await user.click(screen.getByRole("button", { name: "Undo" }));
    const note = await screen.findByText("“Spring tour” couldn't be brought back. Refused.");
    expect(note.closest("[aria-live]")).toHaveAttribute("aria-live", "assertive");
  });
});
