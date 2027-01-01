import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ItemPicker, ItemSearch, type FoundItem, type ItemAsk, type ItemPage } from "./ItemPicker";

const KINDS = [
  { type: "songs", label: "Songs" },
  { type: "posts", label: "Posts" },
  { type: "links", label: "YouTube links" },
];

const songs: FoundItem[] = Array.from({ length: 7 }, (_, at) => ({ id: `s${String(at + 1)}`, title: `Song ${String(at + 1)}`, line: "Ann Example", image: at === 0 ? "/one.png" : null, live: at !== 1 }));
const SHELF: Record<string, FoundItem[]> = { songs, posts: [{ id: "p1", title: "Song of the week", line: "December 1, 2026", live: true }], links: [] };

/** A module's own route: three to a page for songs, by the words in the title. */
const shelf = vi.fn((ask: ItemAsk): Promise<ItemPage<FoundItem>> => {
  const all = (SHELF[ask.type] ?? []).filter((each) => !ask.q || each.title.toLowerCase().includes(ask.q.toLowerCase()));
  const from = Number(ask.cursor ?? 0);
  const size = 6;
  return Promise.resolve({ items: all.slice(from, from + size), next_cursor: from + size < all.length ? String(from + size) : null });
});

function page(children: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{children}</QueryClientProvider>);
}

const list = (name: string) => screen.findByRole("list", { name });
const box = () => screen.getByRole("searchbox");

beforeEach(() => {
  shelf.mockClear();
});

describe("ItemSearch", () => {
  it("looks through every kind at once, a few of each, and leaves out a kind with nothing in it", async () => {
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    expect(box()).toHaveAccessibleName("Search everything");
    expect(within(await list("Songs")).getAllByRole("listitem")).toHaveLength(5);
    expect(within(await list("Posts")).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.queryByRole("heading", { name: "YouTube links" })).toBeNull();
    expect(screen.getByRole("heading", { level: 3, name: "Songs" })).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent("7 or more found.");
  });

  it("finds by one word across kinds, and says whose thing was picked", async () => {
    const onPick = vi.fn();
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={onPick} />);
    await list("Songs");
    await userEvent.type(box(), "week{Enter}");
    await waitFor(() => {
      expect(screen.queryByRole("list", { name: "Songs" })).toBeNull();
    });
    await userEvent.click(screen.getByRole("button", { name: "Choose Song of the week" }));
    expect(onPick).toHaveBeenCalledExactlyOnceWith(SHELF.posts?.[0], "posts");
  });

  it("looks once the typing rests, not at each letter", async () => {
    page(<ItemSearch kinds={KINDS.slice(0, 1)} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    await list("Songs");
    await userEvent.type(box(), "song 3");
    await waitFor(() => {
      expect(screen.getAllByRole("listitem")).toHaveLength(1);
    });
    expect(shelf.mock.calls.map(([ask]) => ask.q)).toEqual([null, "song 3"]);
  });

  it("opens one kind from More, with the focus on its chip, and a page at a time from there", async () => {
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "More songs" }));
    const chip = screen.getByRole("button", { name: "Songs", pressed: true });
    expect(chip).toHaveFocus();
    expect(box()).toHaveAccessibleName("Search songs");
    await waitFor(() => {
      expect(screen.getAllByRole("listitem")).toHaveLength(6);
    });
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("Song 7")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("keeps the rows it has when the next page fails, and says so", async () => {
    page(<ItemSearch kinds={KINDS.slice(0, 1)} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    await list("Songs");
    shelf.mockRejectedValueOnce(new Error("The line dropped."));
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("The next ones couldn't be loaded.")).toBeVisible();
    expect(screen.getAllByRole("listitem")).toHaveLength(6);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Song 7")).toBeVisible();
  });

  it("shows the other kinds when one can't be read, and says which", async () => {
    shelf.mockImplementationOnce(() => Promise.reject(new Error("Nobody answered.")));
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    expect(await screen.findByText("Songs couldn't be loaded.")).toBeVisible();
    expect(await list("Posts")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await list("Songs")).toBeVisible();
  });

  it("says a failure as one when nothing could be read", async () => {
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={() => Promise.reject(new Error("Nobody answered."))} onPick={vi.fn()} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Nobody answered.");
    expect(screen.queryByText(/nothing to pick/i)).toBeNull();
  });

  it("says there's nothing, in words that fit the kind and what was typed", async () => {
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    await list("Songs");
    await userEvent.type(box(), "zzz{Enter}");
    expect(await screen.findByText("Nothing matches “zzz”.")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Posts" }));
    expect(await screen.findByText("Nothing in posts matches “zzz”.")).toBeVisible();
  });

  it("says a kind of its own has none yet", async () => {
    page(<ItemSearch kinds={KINDS.slice(2)} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    expect(await screen.findByText("There are no YouTube links yet.")).toBeVisible();
  });

  const chips = () => within(screen.getByRole("group", { name: "Show" })).getAllByRole("button").map((each) => each.textContent);

  it("has no chip for a kind with nothing in it to choose, whatever is typed", async () => {
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    await list("Songs");
    expect(chips()).toEqual(["Everything", "Songs", "Posts"]);
    // What's typed matches no post: there are still posts to look through.
    await userEvent.type(box(), "song 3{Enter}");
    await waitFor(() => {
      expect(screen.getAllByRole("listitem")).toHaveLength(1);
    });
    expect(chips()).toEqual(["Everything", "Songs", "Posts"]);
    await userEvent.click(screen.getByRole("button", { name: "Posts" }));
    expect(chips()).toEqual(["Everything", "Songs", "Posts"]);
  });

  it("draws the chips once it knows what there is, so none goes from under a finger", async () => {
    let answer: (page: ItemPage<FoundItem>) => void = () => undefined;
    shelf.mockImplementationOnce(
      () =>
        new Promise((done) => {
          answer = done;
        }),
    );
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    expect(await screen.findByText("Looking…")).toBeVisible();
    expect(screen.queryByRole("group", { name: "Show" })).toBeNull();
    answer({ items: songs, next_cursor: null });
    await list("Songs");
    expect(chips()).toEqual(["Everything", "Songs", "Posts"]);
  });

  it("has no chips where no kind has anything", async () => {
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={() => Promise.resolve({ items: [], next_cursor: null })} onPick={vi.fn()} />);
    expect(await screen.findByText("There's nothing to pick from yet.")).toBeVisible();
    expect(screen.queryByRole("group", { name: "Show" })).toBeNull();
  });

  it("keeps the chip of a kind that couldn't be read, and every chip when none could", async () => {
    shelf.mockImplementationOnce(() => Promise.reject(new Error("Nobody answered.")));
    const { unmount } = page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    await screen.findByText("Songs couldn't be loaded.");
    expect(chips()).toEqual(["Everything", "Songs", "Posts"]);
    unmount();
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={() => Promise.reject(new Error("Nobody answered."))} onPick={vi.fn()} />);
    await screen.findByRole("alert");
    expect(chips()).toEqual(["Everything", "Songs", "Posts", "YouTube links"]);
  });

  it("says a draft isn't on the site, and draws a picture's room only where one of them has a picture", async () => {
    const { container } = page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    const drawn = within(await list("Songs")).getAllByRole("listitem");
    expect(drawn[1]).toHaveTextContent("Ann Example · Not on the site yet");
    expect(drawn[0]).not.toHaveTextContent("Not on the site yet");
    expect(container.querySelectorAll('[aria-label="Songs"] .mf-items-image')).toHaveLength(5);
    expect(container.querySelectorAll('[aria-label="Posts"] .mf-items-image')).toHaveLength(0);
  });

  it("never offers what's left out, nor counts it", async () => {
    page(<ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} leaveOut={(item) => item.id !== "s2"} onPick={vi.fn()} />);
    expect(within(await list("Songs")).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.queryByRole("list", { name: "Posts" })).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent("1 or more found.");
  });

  it("never sends the form it stands in", async () => {
    const sent = vi.fn((event: { preventDefault: () => void }) => {
      event.preventDefault();
    });
    page(
      <form onSubmit={sent}>
        <ItemSearch kinds={KINDS} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />
      </form>,
    );
    await list("Songs");
    await userEvent.type(box(), "song{Enter}");
    await userEvent.click(await screen.findByRole("button", { name: "Choose Song 1" }));
    expect(sent).not.toHaveBeenCalled();
  });

  it("says so when no module gives anything to pick", () => {
    page(<ItemSearch kinds={[]} queryKey={["shelf"]} find={shelf} onPick={vi.fn()} />);
    expect(screen.getByText(/no module that gives things is on/)).toBeVisible();
    expect(screen.queryByRole("searchbox")).toBeNull();
  });
});

describe("ItemPicker", () => {
  function Adding({ most }: { most: number }) {
    const [added, setAdded] = useState<string[]>([]);
    return (
      <>
        <ItemPicker
          title="Add to the list"
          kinds={KINDS}
          first="songs"
          queryKey={["shelf"]}
          find={shelf}
          verb="Add"
          taken={(item, type) => added.includes(`${type}:${item.id}`)}
          full={added.length >= most ? "The list is full." : null}
          onPick={(item, type) => {
            setAdded([...added, `${type}:${item.id}`]);
          }}
          onClose={vi.fn()}
        />
        <output data-testid="added">{added.join(" ")}</output>
      </>
    );
  }

  it("opens on the kind it's given, stays open to add several, and keeps the focus on the one just added", async () => {
    page(<Adding most={2} />);
    const dialog = screen.getByRole("dialog", { name: "Add to the list" });
    expect(within(dialog).getByRole("button", { name: "Songs", pressed: true })).toBeVisible();
    await userEvent.click(await within(dialog).findByRole("button", { name: "Add Song 1" }));
    const added = within(dialog).getByRole("button", { name: "Added: Song 1" });
    expect(added).toHaveFocus();
    await userEvent.click(added);
    expect(screen.getByTestId("added")).toHaveTextContent(/^songs:s1$/);
    await userEvent.click(within(dialog).getByRole("button", { name: "Add Song 2" }));
    expect(within(dialog).getByText("The list is full.")).toBeVisible();
    await userEvent.click(within(dialog).getByRole("button", { name: "Add Song 3" }));
    expect(screen.getByTestId("added")).toHaveTextContent("songs:s1 songs:s2");
    expect(within(dialog).getByRole("button", { name: "Done" })).toBeVisible();
  });

  it("puts something else in the button's place, and more words under a line", async () => {
    page(
      <ItemPicker
        title="What's it about?"
        kinds={KINDS.slice(1, 2)}
        queryKey={["shelf"]}
        find={shelf}
        note={() => "Contains nuts"}
        instead={(item) => <a href={`/${item.id}`}>Open it</a>}
        onPick={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    const row = within(await list("Posts")).getByRole("listitem");
    expect(within(row).getByRole("link", { name: "Open it" })).toHaveAttribute("href", "/p1");
    expect(within(row).queryByRole("button")).toBeNull();
    expect(row).toHaveTextContent("Contains nuts");
    expect(screen.queryByRole("group", { name: "Show" })).toBeNull();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeVisible();
  });
});
