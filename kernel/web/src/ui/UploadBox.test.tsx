import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { UploadBar, UploadBox, takes, type UploadBoxProps } from "./UploadBox";
import { fileSize } from "./words";

const PHOTOS = "image/png,image/jpeg,image/webp";
const file = (name: string, type: string, size = 3) => {
  const made = new File(["abc"], name, { type });
  if (size !== 3) Object.defineProperty(made, "size", { value: size });
  return made;
};

function dropped(files: File[], folders: string[] = []) {
  const items = [
    ...files.map((each) => ({ kind: "file", getAsFile: () => each, webkitGetAsEntry: () => ({ isDirectory: false }) })),
    ...folders.map((name) => ({ kind: "file", getAsFile: () => null, webkitGetAsEntry: () => ({ isDirectory: true, name }) })),
  ];
  return { types: ["Files"], files, items, dropEffect: "none" };
}

function box(given: Partial<UploadBoxProps> = {}) {
  const onFiles = vi.fn<(files: File[]) => void>();
  const drawn = render(<UploadBox label="Upload photos" kinds="PNG, JPEG or WebP" accept={PHOTOS} maxBytes={15 * 1024 ** 2} multiple onFiles={onFiles} {...given} />);
  const names = () => onFiles.mock.calls.map(([files]) => files.map((each) => each.name));
  const area = drawn.container.querySelector<HTMLElement>(".mf-upload");
  const chooser = drawn.container.querySelector<HTMLInputElement>('input[type="file"]');
  if (!area || !chooser) throw new Error("No box was drawn.");
  return { ...drawn, onFiles, names, area, chooser };
}

/** Where what was left out is said. */
const left = () => {
  const region = document.querySelector<HTMLElement>('[aria-live="assertive"]');
  if (!region) throw new Error("Nowhere to say it.");
  return region;
};

const finger = (yes: boolean) => {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: yes && query.includes("coarse"), media: query, addEventListener: () => undefined, removeEventListener: () => undefined }));
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the files put in", () => {
  it("says what it takes, and hands up what's chosen, the same file again too", async () => {
    const user = userEvent.setup();
    const { chooser, names } = box();
    const press = vi.spyOn(chooser, "click");
    const button = screen.getByRole("button", { name: "Upload photos" });
    expect(button).toHaveAccessibleDescription("PNG, JPEG or WebP, up to 15 MB each. Or drop them here, or paste them.");
    await user.click(button);
    expect(press).toHaveBeenCalledOnce();
    await user.upload(chooser, [file("a.png", "image/png"), file("b.jpg", "image/jpeg")]);
    await user.upload(chooser, file("a.png", "image/png"));
    expect(names()).toEqual([["a.png", "b.jpg"], ["a.png"]]);
  });

  it("takes what's dropped, and says by name what it leaves out", () => {
    const { area, names } = box();
    fireEvent.dragOver(area, { dataTransfer: dropped([]) });
    expect(area).toHaveClass("mf-upload--over");
    fireEvent.drop(area, { dataTransfer: dropped([file("a.png", "image/png"), file("notes.pdf", "application/pdf"), file("big.png", "image/png", 16 * 1024 ** 2)], ["Holiday"]) });
    expect(area).not.toHaveClass("mf-upload--over");
    expect(names()).toEqual([["a.png"]]);
    expect(left()).toHaveTextContent("Holiday is a folder. Open it and drop what's in it.notes.pdf isn't PNG, JPEG or WebP.big.png is over 15 MB.");
    fireEvent.drop(area, { dataTransfer: dropped([file("b.png", "image/png")]) });
    expect(left()).toBeEmptyDOMElement();
  });

  it("names three it left out, and counts the rest", () => {
    const { area, onFiles } = box();
    fireEvent.drop(area, { dataTransfer: dropped(["a", "b", "c", "d", "e"].map((name) => file(`${name}.pdf`, "application/pdf"))) });
    expect(onFiles).not.toHaveBeenCalled();
    expect([...left().children].map((each) => each.textContent)).toEqual([
      "a.pdf isn't PNG, JPEG or WebP.",
      "b.pdf isn't PNG, JPEG or WebP.",
      "c.pdf isn't PNG, JPEG or WebP.",
      "2 more were left out.",
    ]);
  });

  it("takes one where it takes one", () => {
    const { area, names } = box({ multiple: false });
    expect(screen.getByRole("button", { name: "Upload photos" })).toHaveAccessibleDescription("PNG, JPEG or WebP, up to 15 MB. Or drop it here, or paste it.");
    fireEvent.drop(area, { dataTransfer: dropped([file("a.png", "image/png"), file("b.png", "image/png")]) });
    expect(names()).toEqual([["a.png"]]);
    expect(left()).toHaveTextContent("b.png was left out: this takes one file.");
  });

  it("takes nothing while it's disabled", () => {
    const { area, chooser, onFiles } = box({ disabled: true });
    expect(screen.getByRole("button", { name: "Upload photos" })).toBeDisabled();
    expect(chooser).toBeDisabled();
    fireEvent.dragOver(area, { dataTransfer: dropped([]) });
    expect(area).not.toHaveClass("mf-upload--over");
    fireEvent.drop(area, { dataTransfer: dropped([file("a.png", "image/png")]) });
    fireEvent.paste(document.body, { clipboardData: { files: [file("a.png", "image/png")] } });
    expect(onFiles).not.toHaveBeenCalled();
  });

  it("keeps a file dropped beside it from being opened in the page's place", () => {
    const { unmount } = box();
    // `fireEvent` answers false when the browser's own doing was stopped.
    expect(fireEvent.drop(document.body, { dataTransfer: dropped([file("a.png", "image/png")]) })).toBe(false);
    expect(fireEvent.drop(document.body, { dataTransfer: { types: ["text/plain"] } })).toBe(true);
    unmount();
    expect(fireEvent.drop(document.body, { dataTransfer: dropped([file("a.png", "image/png")]) })).toBe(true);
  });
});

describe("a paste", () => {
  const pasted = { clipboardData: { files: [file("image.png", "image/png")] } };

  it("goes in from anywhere on the page, but not from a text box, nor words alone", () => {
    const { names } = box();
    render(<input aria-label="Title" />);
    fireEvent.paste(document.body, { clipboardData: { files: [] } });
    screen.getByLabelText("Title").focus();
    fireEvent.paste(screen.getByLabelText("Title"), pasted);
    expect(names()).toEqual([]);
    screen.getByLabelText("Title").blur();
    fireEvent.paste(document.body, pasted);
    expect(names()).toEqual([["image.png"]]);
  });

  it("goes to the box with the focus where there are two, and to neither without it", () => {
    const one = box();
    const two = box({ label: "Upload a cover" });
    fireEvent.paste(document.body, pasted);
    expect([one.names(), two.names()]).toEqual([[], []]);
    screen.getByRole("button", { name: "Upload a cover" }).focus();
    fireEvent.paste(document.activeElement ?? document.body, pasted);
    expect([one.names(), two.names()]).toEqual([[], [["image.png"]]]);
  });
});

describe("a photo taken there and then", () => {
  it("is offered on a phone, for a box that takes photos", async () => {
    finger(true);
    const user = userEvent.setup();
    const { container, names } = box();
    const camera = container.querySelector<HTMLInputElement>("input[capture]");
    if (!camera) throw new Error("No camera was offered.");
    expect(camera).toHaveAttribute("capture", "environment");
    const press = vi.spyOn(camera, "click");
    await user.click(screen.getByRole("button", { name: "Take a photo" }));
    expect(press).toHaveBeenCalledOnce();
    await user.upload(camera, file("photo.jpg", "image/jpeg"));
    expect(names()).toEqual([["photo.jpg"]]);
    // A phone has nothing to drop from.
    expect(screen.getByRole("button", { name: "Upload photos" })).toHaveAccessibleDescription("PNG, JPEG or WebP, up to 15 MB each.");
  });

  it("isn't for songs, nor on a computer", () => {
    finger(true);
    const { unmount } = box({ accept: ".wav,audio/*" });
    expect(screen.queryByRole("button", { name: "Take a photo" })).toBeNull();
    unmount();
    finger(false);
    box();
    expect(screen.queryByRole("button", { name: "Take a photo" })).toBeNull();
  });
});

it("knows a file by its kind or its ending, and lets one of no known kind go on to the server", () => {
  expect(takes(undefined, { name: "a.zip", type: "application/zip" })).toBe(true);
  expect(takes("image/*", { name: "a.heic", type: "image/heic" })).toBe(true);
  expect(takes(PHOTOS, { name: "a.heic", type: "image/heic" })).toBe(false);
  expect(takes(PHOTOS, { name: "a.heic", type: "" })).toBe(true);
  expect(takes(".vtt", { name: "Song.VTT", type: "" })).toBe(true);
  expect(takes(".vtt", { name: "song.srt", type: "" })).toBe(false);
});

describe("how far a file has got", () => {
  it("says it in words and to a screen reader, never all of it before it is", () => {
    const { rerender } = render(<UploadBar doing="Uploading harbour.wav" bytes={1000 * 1024 ** 2} sent={999 * 1024 ** 2} />);
    expect(screen.getByRole("progressbar", { name: "Uploading harbour.wav" })).toHaveAttribute("aria-valuenow", "99");
    expect(screen.getByText("99% of 1000 MB")).toBeVisible();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    rerender(<UploadBar doing="Uploading harbour.wav" bytes={1000 * 1024 ** 2} sent={999 * 1024 ** 2} waiting />);
    expect(screen.getByRole("status")).toHaveTextContent("Connection dropped. Trying again.");
    expect(screen.getByText("99% of 1000 MB")).toHaveAttribute("aria-hidden", "true");
    rerender(<UploadBar doing="Uploading harbour.wav" bytes={1000 * 1024 ** 2} sent={1000 * 1024 ** 2} finishing />);
    expect(screen.getByText("Finishing…")).toBeVisible();
  });

  it("has a file of no size at nought", () => {
    render(<UploadBar doing="Uploading empty.txt" bytes={0} sent={0} />);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "0");
  });
});

it("says a size as people read it", () => {
  expect([0, 900 * 1024, 48.4 * 1024 ** 2, 2 * 1024 ** 3, 1.24 * 1024 ** 3].map(fileSize)).toEqual(["1 KB", "900 KB", "48 MB", "2 GB", "1.2 GB"]);
});
