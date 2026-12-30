/**
 * What differs between two texts, word by word, for `<History>` (decision
 * 0134): the words the thing has now against the words a version has.
 *
 * Lines first, then the words inside the lines that differ, so a long post
 * with one changed sentence shows that sentence. Myers' algorithm, which finds
 * the shortest list of changes; one that would be longer than `MOST` is a text
 * written again, and says so whole: all of the old, then all of the new. That
 * bounds the work whatever the texts are.
 */

/** Words both have, words only now has (they'd go), words only the version has (they'd come back), or a stretch left out. */
export type Piece = { kind: "same" | "goes" | "comes" | "skipped"; text: string };

type Run = { kind: "same" | "goes" | "comes"; parts: string[] };

/** The most changes looked for between two lists: past it they have little in common. */
const MOST = 1000;
/** How much of an unchanged stretch is left either side of a change, in characters. */
const AROUND = 160;

/** Each line with its end, so joining them gives the text back. */
function lines(text: string): string[] {
  return text.match(/[^\n]*\n|[^\n]+/g) ?? [];
}

/** Each word, and each run of spaces between them. */
function words(text: string): string[] {
  return text.match(/\s+|[^\s]+/g) ?? [];
}

/** Each one in turn: a long text's words are too many to be one call's arguments. */
function add(to: string[], parts: readonly string[]): void {
  for (const part of parts) to.push(part);
}

function push(runs: Run[], kind: Run["kind"], parts: readonly string[]): void {
  if (parts.length === 0) return;
  const last = runs.at(-1);
  if (last?.kind === kind) add(last.parts, parts);
  else runs.push({ kind, parts: [...parts] });
}

/** The two whole, one after the other. */
function replaced(now: readonly string[], then: readonly string[]): Run[] {
  const runs: Run[] = [];
  push(runs, "goes", now);
  push(runs, "comes", then);
  return runs;
}

/** The shortest way from `now` to `then` (Myers, 1986), or the two whole past `MOST`. */
function between(now: readonly string[], then: readonly string[]): Run[] {
  const n = now.length;
  const m = then.length;
  if (n === 0 || m === 0) return replaced(now, then);
  const most = Math.min(n + m, MOST);
  // For each number of changes, how far along `now` each diagonal got.
  const reached: Int32Array[] = [];
  const far = new Int32Array(2 * most + 3);
  const at = most + 1;
  let found = -1;
  for (let d = 0; d <= most && found < 0; d++) {
    reached.push(far.slice(at - d - 1, at + d + 2));
    for (let k = -d; k <= d; k += 2) {
      const left = far[at + k - 1] ?? 0;
      const right = far[at + k + 1] ?? 0;
      let x = k === -d || (k !== d && left < right) ? right : left + 1;
      let y = x - k;
      while (x < n && y < m && now[x] === then[y]) {
        x++;
        y++;
      }
      far[at + k] = x;
      if (x >= n && y >= m) {
        found = d;
        break;
      }
    }
  }
  if (found < 0) return replaced(now, then);
  // Back along the way it came, last first.
  const back: Run[] = [];
  let x = n;
  let y = m;
  for (let d = found; d > 0; d--) {
    const before = reached[d];
    const got = (k: number) => before?.[k + d + 1] ?? 0;
    const k = x - y;
    const from = k === -d || (k !== d && got(k - 1) < got(k + 1)) ? k + 1 : k - 1;
    const fromX = got(from);
    const fromY = fromX - from;
    while (x > fromX && y > fromY) {
      x--;
      y--;
      push(back, "same", [now[x] ?? ""]);
    }
    if (x > fromX) push(back, "goes", [now[fromX] ?? ""]);
    else push(back, "comes", [then[fromY] ?? ""]);
    x = fromX;
    y = fromY;
  }
  // What they begin with alike, before the first change.
  push(back, "same", now.slice(0, x).reverse());
  return back.reverse().map((run) => ({ kind: run.kind, parts: run.parts.reverse() }));
}

/** `between`, without what the two begin and end with alike. */
function compare(now: readonly string[], then: readonly string[]): Run[] {
  const shorter = Math.min(now.length, then.length);
  let head = 0;
  while (head < shorter && now[head] === then[head]) head++;
  let tail = 0;
  while (tail < shorter - head && now[now.length - 1 - tail] === then[then.length - 1 - tail]) tail++;
  const runs: Run[] = [];
  push(runs, "same", now.slice(0, head));
  for (const run of between(now.slice(head, now.length - tail), then.slice(head, then.length - tail))) push(runs, run.kind, run.parts);
  push(runs, "same", now.slice(now.length - tail));
  return runs;
}

/**
 * Changes with only spaces between them made one, so "red house" against
 * "blue door" reads as two words for two, not word, space, word. What goes is
 * said before what comes.
 */
function together(runs: readonly Run[]): Run[] {
  const tidy: Run[] = [];
  let goes: string[] = [];
  let comes: string[] = [];
  const settle = () => {
    push(tidy, "goes", goes);
    push(tidy, "comes", comes);
    goes = [];
    comes = [];
  };
  for (const [index, run] of runs.entries()) {
    if (run.kind === "goes") add(goes, run.parts);
    else if (run.kind === "comes") add(comes, run.parts);
    else {
      const gap = run.parts.join("");
      const joins = goes.length > 0 && comes.length > 0 && index < runs.length - 1 && /^[^\S\n]+$/.test(gap);
      if (joins) {
        goes.push(gap);
        comes.push(gap);
      } else {
        settle();
        push(tidy, "same", run.parts);
      }
    }
  }
  settle();
  return tidy;
}

/** An unchanged stretch cut to what's near a change, at a space, with the rest skipped. */
function near(text: string, first: boolean, last: boolean): Piece[] {
  const room = AROUND * (first || last ? 1 : 2);
  if (text.length <= room * 1.5) return [{ kind: "same", text }];
  const pieces: Piece[] = [];
  if (!first) {
    const cut = text.slice(0, AROUND);
    const space = cut.search(/\s\S*$/);
    pieces.push({ kind: "same", text: space > 0 ? cut.slice(0, space) : cut });
  }
  pieces.push({ kind: "skipped", text: "" });
  if (!last) {
    const cut = text.slice(-AROUND);
    const space = cut.search(/\s/);
    pieces.push({ kind: "same", text: space >= 0 ? cut.slice(space) : cut });
  }
  return pieces;
}

/** From `now` to `then`: what stays, what would go and what would come back, in order. */
export function differences(now: string, then: string): Piece[] {
  const runs: Run[] = [];
  let goes: string[] = [];
  let comes: string[] = [];
  const settle = () => {
    for (const run of together(compare(words(goes.join("")), words(comes.join(""))))) push(runs, run.kind, run.parts);
    goes = [];
    comes = [];
  };
  for (const run of compare(lines(now), lines(then))) {
    if (run.kind === "goes") add(goes, run.parts);
    else if (run.kind === "comes") add(comes, run.parts);
    else {
      settle();
      push(runs, "same", run.parts);
    }
  }
  settle();
  return runs.flatMap((run, index): Piece[] => {
    const text = run.parts.join("");
    if (run.kind !== "same") return [{ kind: run.kind, text }];
    return near(text, index === 0, index === runs.length - 1);
  });
}
