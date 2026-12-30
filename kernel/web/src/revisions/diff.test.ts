// The words that differ between a version and now, for <History> (decision 0134).
import { describe, expect, it } from "vitest";

import { differences, type Piece } from "./diff";

const said = (pieces: Piece[]) => pieces.map(({ kind, text }) => `${kind}:${text}`);
/** A text put together again from the pieces it's in; only whole when nothing was skipped. */
const read = (pieces: Piece[], kind: "goes" | "comes") =>
  pieces
    .filter((piece) => piece.kind === "same" || piece.kind === kind)
    .map((piece) => piece.text)
    .join("");

describe("differences", () => {
  it("marks the words that would go and the ones that would come back", () => {
    expect(said(differences("The red house on the hill", "The blue house on the hill"))).toEqual([
      "same:The ",
      "goes:red",
      "comes:blue",
      "same: house on the hill",
    ]);
  });

  it("reads neighbouring changes as one", () => {
    expect(said(differences("a red house stands", "a blue door stands"))).toEqual(["same:a ", "goes:red house", "comes:blue door", "same: stands"]);
  });

  it("says nothing differs in the same text, and an empty one whole", () => {
    expect(said(differences("The same", "The same"))).toEqual(["same:The same"]);
    expect(differences("", "")).toEqual([]);
    expect(said(differences("", "All of it"))).toEqual(["comes:All of it"]);
    expect(said(differences("All of it", ""))).toEqual(["goes:All of it"]);
  });

  it("shows the changed line of a long text, with what's near it", () => {
    const long = Array.from({ length: 80 }, (_, line) => `Line ${String(line)} of a post that goes on.\n`);
    const before = [...long];
    before[40] = "Line 40 as it was.\n";
    const pieces = differences(long.join(""), before.join(""));
    expect(pieces.map((piece) => piece.kind)).toEqual(["skipped", "same", "goes", "comes", "same", "skipped"]);
    const [, near, goes, comes] = pieces;
    expect(near?.text).toContain("Line 39 of a post");
    expect(near?.text).not.toContain("Line 20 ");
    expect(goes?.text).toBe("of a post that goes on.");
    expect(comes?.text).toBe("as it was.");
  });

  it("keeps both texts whole, whatever they are", () => {
    // A small generator with a fixed start, so every run tries the same texts.
    let state = 7;
    const next = (below: number) => {
      state = (state * 1103515245 + 12345) % 2147483648;
      return Math.floor((state / 2147483648) * below);
    };
    const pick = ["a", "b", "c", " ", "\n", "  ", "d e", "f\n"];
    for (let round = 0; round < 400; round++) {
      const text = () => Array.from({ length: next(14) }, () => pick[next(pick.length)]).join("");
      const [now, then] = [text(), text()];
      const pieces = differences(now, then);
      expect(read(pieces, "goes"), JSON.stringify({ now, then })).toBe(now);
      expect(read(pieces, "comes"), JSON.stringify({ now, then })).toBe(then);
    }
  });

  it("answers at once for two long texts with little in common", () => {
    const words = (from: number) => Array.from({ length: 150_000 }, (_, at) => String((at * from) % 9973)).join(" ");
    const [now, then] = [words(7), words(13)];
    const started = performance.now();
    const pieces = differences(now, then);
    expect(performance.now() - started).toBeLessThan(2000);
    expect(pieces.some((piece) => piece.kind === "goes") && pieces.some((piece) => piece.kind === "comes")).toBe(true);
  });
});
