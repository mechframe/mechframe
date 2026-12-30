import { act, fireEvent, render, renderHook, screen, within } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "../../testing";
import { Dialog } from "./Dialog";
import { ACTION_TOAST_MS, TOAST_MS, ToastProvider, useToast, type ToastNote } from "./Toast";

function Sender({ note }: { note: ToastNote }) {
  const toast = useToast();
  return (
    <button
      type="button"
      onClick={() => {
        toast(note);
      }}
    >
      Send
    </button>
  );
}

afterEach(() => {
  vi.useRealTimers();
});

describe("toasts", () => {
  it("is on every page: a note says itself in the polite region", () => {
    renderWithKernel(<Sender note={{ tone: "success", text: "Role saved" }} />);
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    const note = screen.getByText("Role saved");
    expect(note.closest("[aria-live]")).toHaveAttribute("aria-live", "polite");
    expect(note.closest(".mf-toast")).toHaveClass("mf-toast--success");
  });

  it("says a failure in the assertive region", () => {
    render(
      <ToastProvider>
        <Sender note={{ tone: "danger", text: "It couldn't be saved" }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(screen.getByText("It couldn't be saved").closest("[aria-live]")).toHaveAttribute("aria-live", "assertive");
  });

  it("goes after a while, but stays while the pointer or the keyboard is in it", () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <Sender note={{ text: "Saved" }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    const note = screen.getByText("Saved").closest(".mf-toast") as HTMLElement;
    expect(note).toHaveClass("mf-toast--neutral");
    fireEvent.pointerEnter(note);
    act(() => {
      vi.advanceTimersByTime(TOAST_MS * 2);
    });
    expect(screen.getByText("Saved")).toBeInTheDocument();
    fireEvent.pointerLeave(note);
    fireEvent.focus(screen.getByRole("button", { name: "Close: Saved" }));
    act(() => {
      vi.advanceTimersByTime(TOAST_MS * 2);
    });
    expect(screen.getByText("Saved")).toBeInTheDocument();
    fireEvent.blur(screen.getByRole("button", { name: "Close: Saved" }));
    act(() => {
      vi.advanceTimersByTime(TOAST_MS);
    });
    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("stays while the keyboard is in it after the pointer leaves, and while the pointer is on it after the keyboard leaves (Codex on #82)", () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <Sender note={{ text: "Saved" }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    const note = screen.getByText("Saved").closest(".mf-toast") as HTMLElement;
    const close = screen.getByRole("button", { name: "Close: Saved" });
    fireEvent.focus(close);
    fireEvent.pointerEnter(note);
    fireEvent.pointerLeave(note);
    act(() => {
      vi.advanceTimersByTime(TOAST_MS * 2);
    });
    expect(screen.getByText("Saved")).toBeInTheDocument();
    fireEvent.pointerEnter(note);
    fireEvent.blur(close);
    act(() => {
      vi.advanceTimersByTime(TOAST_MS * 2);
    });
    expect(screen.getByText("Saved")).toBeInTheDocument();
    fireEvent.pointerLeave(note);
    act(() => {
      vi.advanceTimersByTime(TOAST_MS);
    });
    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("closes with its own button", () => {
    render(
      <ToastProvider>
        <Sender note={{ text: "Saved" }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    fireEvent.click(screen.getByRole("button", { name: "Close: Saved" }));
    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("gives focus back to where the note's action began when it's closed", () => {
    const opener = { current: null as HTMLButtonElement | null };
    render(
      <ToastProvider>
        <button
          type="button"
          ref={(node) => {
            opener.current = node;
          }}
        >
          Draw a cover
        </button>
        <Sender note={{ text: "The cover is in place.", returnTo: opener }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    const close = screen.getByRole("button", { name: "Close: The cover is in place." });
    close.focus();
    fireEvent.click(close);
    expect(screen.getByRole("button", { name: "Draw a cover" })).toHaveFocus();
  });

  it("offers one thing to do about its news, which closes it and gives the focus back as Close does (decision 0134)", () => {
    const run = vi.fn();
    const opener = { current: null as HTMLButtonElement | null };
    render(
      <ToastProvider>
        <button
          type="button"
          ref={(node) => {
            opener.current = node;
          }}
        >
          Delete
        </button>
        <Sender note={{ text: "Moved to Trash.", action: { label: "Undo", run }, returnTo: opener }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    const [undo, close] = within(screen.getByText("Moved to Trash.").closest(".mf-toast") as HTMLElement).getAllByRole("button");
    expect([undo?.textContent, close?.getAttribute("aria-label")]).toEqual(["Undo", "Close: Moved to Trash."]);
    undo?.focus();
    fireEvent.click(undo as HTMLElement);
    expect(run).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Moved to Trash.")).toBeNull();
    expect(screen.getByRole("button", { name: "Delete" })).toHaveFocus();
  });

  it("stays 10 seconds with something to do, and while it's held", () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <Sender note={{ text: "Moved to Trash.", action: { label: "Undo", run: () => undefined } }} />
      </ToastProvider>,
    );
    const wait = (ms: number) => {
      act(() => {
        vi.advanceTimersByTime(ms);
      });
    };
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    wait(ACTION_TOAST_MS - 1);
    fireEvent.focus(screen.getByRole("button", { name: "Undo" }));
    wait(ACTION_TOAST_MS * 2);
    expect(screen.getByText("Moved to Trash.")).toBeInTheDocument();
    fireEvent.blur(screen.getByRole("button", { name: "Undo" }));
    wait(ACTION_TOAST_MS);
    expect(screen.queryByText("Moved to Trash.")).toBeNull();
  });

  it("does nothing outside a provider", () => {
    const { result } = renderHook(() => useToast());
    expect(() => {
      result.current({ text: "Nowhere" });
    }).not.toThrow();
  });
});

describe("cubic on #82", () => {
  it("names each note's Close by its words, so two notes are told apart", () => {
    render(
      <ToastProvider>
        <Sender note={{ text: "Role saved" }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(screen.getByRole("button", { name: "Close: Role saved" })).toBeInTheDocument();
  });

  it("keeps a failure until it's closed, so it's never gone mid-read", () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <Sender note={{ tone: "danger", text: "It couldn't be saved" }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    act(() => {
      vi.advanceTimersByTime(TOAST_MS * 3);
    });
    expect(screen.getByText("It couldn't be saved")).toBeInTheDocument();
  });
});

describe("a note while a modal dialog is open (M33's leftover)", () => {
  function Editor() {
    const [open, setOpen] = useState(true);
    const [inner, setInner] = useState(false);
    const toast = useToast();
    return open ? (
      <Dialog
        title="Edit role"
        onClose={() => {
          setOpen(false);
        }}
      >
        <button
          type="button"
          onClick={() => {
            toast({ tone: "danger", text: "It couldn't be saved" });
          }}
        >
          Save
        </button>
        <button
          type="button"
          onClick={() => {
            setOpen(false);
            toast({ tone: "success", text: "Role saved" });
          }}
        >
          Save and close
        </button>
        <button
          type="button"
          onClick={() => {
            setInner(true);
          }}
        >
          Colour
        </button>
        {inner ? (
          <Dialog
            title="Pick a colour"
            onClose={() => {
              setInner(false);
            }}
          >
            <Sender note={{ text: "Colour picked" }} />
          </Dialog>
        ) : null}
      </Dialog>
    ) : null;
  }

  /** The page's own notes, at the end of the body, there from the start. */
  const pageNotes = () => Array.from(document.body.children).find((each) => each.classList.contains("mf-toasts"));

  it("draws it inside the dialog, above it in the top layer and not inert, and on the page again once it closes", () => {
    render(
      <ToastProvider>
        <Editor />
      </ToastProvider>,
    );
    const dialog = screen.getByRole("dialog", { name: "Edit role" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    const failed = screen.getByText("It couldn't be saved");
    expect(dialog).toContainElement(failed);
    expect(failed.closest("[aria-live]")).toHaveAttribute("aria-live", "assertive");
    expect(within(dialog).getByRole("button", { name: "Close: It couldn't be saved" })).toBeInTheDocument();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    // A failure stays until it's closed: back on the page, the same note, never out of the
    // document on its way (payments' test held it across a close in CI).
    expect(failed).toBeInTheDocument();
    expect(pageNotes()).toContainElement(failed);
  });

  it("says a note sent as its dialog closes in the page's region, there all along", () => {
    render(
      <ToastProvider>
        <Editor />
      </ToastProvider>,
    );
    const polite = pageNotes()?.querySelector("[aria-live='polite']");
    expect(polite).toBeInstanceOf(HTMLElement);
    fireEvent.click(screen.getByRole("button", { name: "Save and close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(pageNotes()?.querySelector("[aria-live='polite']")).toBe(polite);
    expect(polite).toContainElement(screen.getByText("Role saved"));
  });

  it("draws it in the dialog drawn last, one inside another", () => {
    render(
      <ToastProvider>
        <Editor />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Colour" }));
    const inner = screen.getByRole("dialog", { name: "Pick a colour" });
    fireEvent.click(within(inner).getByRole("button", { name: "Send" }));
    const note = screen.getByText("Colour picked");
    expect(inner).toContainElement(note);
    expect(note.closest("dialog")).toBe(inner);
    // The inner one closed, the same note is in the one under it (cubic on #283).
    fireEvent.keyDown(inner, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Pick a colour" })).toBeNull();
    expect(note).toBeInTheDocument();
    expect(note.closest("dialog")).toBe(screen.getByRole("dialog", { name: "Edit role" }));
  });

  it("keeps a dialog's place among those open when its heading changes (cubic on #283)", () => {
    function Swapped() {
      const first = useRef<HTMLHeadingElement>(null);
      const second = useRef<HTMLHeadingElement>(null);
      const [swapped, setSwapped] = useState(false);
      const [inner, setInner] = useState(false);
      return (
        <Dialog title="Outer" heading={swapped ? second : first} onClose={vi.fn()}>
          <button
            type="button"
            onClick={() => {
              setInner(true);
            }}
          >
            Inner
          </button>
          {inner ? (
            <Dialog title="Inside" onClose={vi.fn()}>
              <button
                type="button"
                onClick={() => {
                  setSwapped(true);
                }}
              >
                Swap
              </button>
              <Sender note={{ text: "From inside" }} />
            </Dialog>
          ) : null}
        </Dialog>
      );
    }
    render(
      <ToastProvider>
        <Swapped />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Inner" }));
    const inner = screen.getByRole("dialog", { name: "Inside" });
    fireEvent.click(within(inner).getByRole("button", { name: "Swap" }));
    fireEvent.click(within(inner).getByRole("button", { name: "Send" }));
    expect(screen.getByText("From inside").closest("dialog")).toBe(inner);
  });

  it("lets a note go once a dialog closes with the keyboard in it, as a move says no blur (CodeRabbit on #283)", () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <Editor />
      </ToastProvider>,
    );
    const dialog = screen.getByRole("dialog", { name: "Edit role" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Colour" }));
    const inner = screen.getByRole("dialog", { name: "Pick a colour" });
    fireEvent.click(within(inner).getByRole("button", { name: "Send" }));
    const close = within(inner).getByRole("button", { name: "Close: Colour picked" });
    act(() => {
      close.focus();
    });
    // The keyboard in it holds it.
    act(() => {
      vi.advanceTimersByTime(TOAST_MS + 1);
    });
    expect(screen.getByText("Colour picked")).toBeInTheDocument();
    // The inner dialog closes and the note moves to the outer one, which takes its focus. A
    // browser may say no blur for that, so none reaches the note here: the hold goes all the same.
    const unsaid = (event: Event) => {
      if (event.target === close) event.stopImmediatePropagation();
    };
    window.addEventListener("focusout", unsaid, true);
    window.addEventListener("blur", unsaid, true);
    try {
      fireEvent.keyDown(inner, { key: "Escape" });
    } finally {
      window.removeEventListener("focusout", unsaid, true);
      window.removeEventListener("blur", unsaid, true);
    }
    expect(screen.getByText("Colour picked")).toBeInTheDocument();
    expect(close).not.toHaveFocus();
    act(() => {
      vi.advanceTimersByTime(TOAST_MS + 1);
    });
    expect(screen.queryByText("Colour picked")).toBeNull();
  });

  // VM Website's KS13: a note's Close took the focus with it as the note went, to the page's
  // body, and a Tab brought it back into the dialog. jsdom moves no focus off a node it
  // removes and says no blur either, so each reads where the focus is after the Close.
  it("gives the focus back into the dialog when a note there is closed, to where it came from (KS13)", () => {
    render(
      <ToastProvider>
        <Editor />
      </ToastProvider>,
    );
    const dialog = screen.getByRole("dialog", { name: "Edit role" });
    const save = within(dialog).getByRole("button", { name: "Save" });
    act(() => {
      save.focus();
    });
    fireEvent.click(save);
    const close = within(dialog).getByRole("button", { name: "Close: It couldn't be saved" });
    act(() => {
      close.focus();
    });
    fireEvent.click(close);
    expect(screen.queryByText("It couldn't be saved")).toBeNull();
    expect(document.activeElement).toBe(save);
  });

  it("gives it to the dialog's heading when the focus came from nowhere in it (KS13)", () => {
    render(
      <ToastProvider>
        <Editor />
      </ToastProvider>,
    );
    const dialog = screen.getByRole("dialog", { name: "Edit role" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    act(() => {
      (document.activeElement as HTMLElement | null)?.blur();
    });
    const close = within(dialog).getByRole("button", { name: "Close: It couldn't be saved" });
    act(() => {
      close.focus();
    });
    fireEvent.click(close);
    expect(screen.queryByText("It couldn't be saved")).toBeNull();
    expect(document.activeElement).toBe(within(dialog).getByRole("heading", { name: "Edit role" }));
  });

  it("keeps a note's own time as a dialog opens over it and closes (cubic on #283)", () => {
    vi.useFakeTimers();
    function Later() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <Sender note={{ tone: "success", text: "Saved" }} />
          <button
            type="button"
            onClick={() => {
              setOpen(true);
            }}
          >
            Open
          </button>
          {open ? (
            <Dialog
              title="Details"
              onClose={() => {
                setOpen(false);
              }}
            >
              <p>The details</p>
            </Dialog>
          ) : null}
        </>
      );
    }
    render(
      <ToastProvider>
        <Later />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    const note = screen.getByText("Saved");
    act(() => {
      vi.advanceTimersByTime(TOAST_MS / 2);
    });
    fireEvent.click(screen.getByRole("button", { name: "Open" }));
    const dialog = screen.getByRole("dialog", { name: "Details" });
    expect(dialog).toContainElement(note);
    act(() => {
      vi.advanceTimersByTime(TOAST_MS / 4);
    });
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(pageNotes()).toContainElement(note);
    // Its eight seconds from when it was sent, not from when it last moved.
    act(() => {
      vi.advanceTimersByTime(TOAST_MS / 4 + 1);
    });
    expect(screen.queryByText("Saved")).toBeNull();
  });
});
