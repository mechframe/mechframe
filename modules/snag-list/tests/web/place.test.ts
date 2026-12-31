/**
 * A spot on a page (`dev plans/contracts/snag-list.md` §3): what a press means, what's said of
 * it, a selector that finds the same thing again, and nothing that's typed in a field.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { OURS, around, find, isDrawn, selectorOf, spotIn, thingAt, thingOf, thingsHere, wholeThing, within, wordsOf } from "../../web/place";

const PAGE = `
  <div id="root">
    <header><nav aria-label="Site"><a href="/music"><svg id="logo"><g><path id="shape"></path></g></svg> <span id="in-link">Our music</span></a></nav></header>
    <main id="main">
      <h1>Music <em id="in-heading">for dancing</em></h1>
      <section id=":r1:"><p id="said">Two <strong id="in-text">new</strong> songs.</p><img id="cover" src="/c.jpg" alt="Catalyst" /></section>
      <section id="_r_2_">
        <iframe id="film" title="The film"></iframe>
        <video aria-label="On stage"></video>
        <form><label for="email">Your email</label><input id="email" value="ana@site.test" />
          <label id="long">A message <textarea>What Ana wrote</textarea></label>
          <input type="submit" value="Send it" /><input id="hinted" placeholder="Search" value="secret" />
          <select id="pick" aria-label="A size"><option>Small</option></select>
          <div id="editor" contenteditable="true">Being written</div>
        </form>
        <ul><li id="row">One</li><li>Two</li></ul><table><tbody><tr><td id="cell">Four</td></tr></tbody></table>
        <span id="bare">Alone</span><div id="empty"></div><script>let x = "code";</script>
      </section>
    </main>
    <footer>Made here</footer>
  </div>
  <aside ${OURS}=""><button id="ours">Snag list</button></aside>`;

const at = (selector: string): Element => {
  const found = document.querySelector(selector);
  if (!found) throw new Error(`No ${selector} on the page.`);
  return found;
};
const box = (element: Element, [left, top, width, height]: readonly [number, number, number, number]) => {
  vi.spyOn(element, "getBoundingClientRect").mockReturnValue(new DOMRect(left, top, width, height));
};

beforeEach(() => {
  document.body.innerHTML = PAGE;
});
afterEach(() => {
  document.body.innerHTML = "";
});

describe("what a press means", () => {
  it("is the whole of a drawing, and the link or the heading its words are in", () => {
    const link = at("a");
    expect(wholeThing(at("#shape"))).toBe(link);
    expect(wholeThing(at("#in-link"))).toBe(link);
    expect(wholeThing(at("#in-heading"))).toBe(at("h1"));
    expect(wholeThing(at("#in-text"))).toBe(at("#said"));
    for (const alone of ["#cover", "#bare", "#film", "#row"]) expect(wholeThing(at(alone))).toBe(at(alone));
    const drawing = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    drawing.innerHTML = "<svg><circle /></svg>";
    at("#empty").append(drawing);
    expect(wholeThing(drawing.querySelector("circle") as Element)).toBe(drawing);
  });

  it("looks under the tool, and is nothing on the bare page", () => {
    const under = vi.fn(() => [at("#ours"), at("#in-link"), at("#root"), document.body]);
    document.elementsFromPoint = under;
    expect(thingAt(3, 4)).toBe(at("a"));
    expect(under).toHaveBeenCalledWith(3, 4);
    under.mockReturnValue([at("#ours"), document.body, document.documentElement]);
    expect(thingAt(3, 4)).toBeNull();
    under.mockReturnValue([]);
    expect(thingAt(3, 4)).toBeNull();
  });
});

describe("what it is, and its words", () => {
  it.each([
    ["h1", "heading", "Music for dancing"],
    ["a", "link", "Our music"],
    ["#cover", "picture", "Catalyst"],
    ["#logo", "picture", ""],
    ["#film", "player", "The film"],
    ["video", "video", "On stage"],
    ["#said", "text", "Two new songs."],
    ["#bare", "text", "Alone"],
    ["ul", "list", "One Two"],
    ["table", "table", "Four"],
    ["nav", "menu", "Site"],
    ["header", "header", "Our music"],
    ["footer", "footer", "Made here"],
    ["#ours", "button", "Snag list"],
    ["#empty", "part", ""],
  ])("%s is a %s, saying %j", (selector, thing, says) => {
    expect([thingOf(at(selector)), wordsOf(at(selector))]).toEqual([thing, says]);
  });

  it("are a field's label, and never what's typed in one", () => {
    expect([thingOf(at("#email")), wordsOf(at("#email"))]).toEqual(["field", "Your email"]);
    expect(wordsOf(at("textarea"))).toBe("A message");
    expect(wordsOf(at("#hinted"))).toBe("Search");
    expect(wordsOf(at("#pick"))).toBe("A size");
    expect(wordsOf(at("#editor"))).toBe("");
    expect([thingOf(at("[type=submit]")), wordsOf(at("[type=submit]"))]).toEqual(["button", "Send it"]);
    const all = [at("form"), at("main"), at("#root")].map(wordsOf).join(" ");
    for (const typed of ["ana@site.test", "What Ana wrote", "secret", "Being written", "code"]) expect(all).not.toContain(typed);
    expect(all).toContain("Catalyst");
  });

  it("are cut short", () => {
    at("#empty").textContent = "word ".repeat(1000);
    expect(wordsOf(at("#empty"))).toHaveLength(300);
  });
});

describe("a selector", () => {
  it("finds the same thing again, from the nearest id that lasts", () => {
    for (const each of document.querySelectorAll("#root, #root *")) {
      const selector = selectorOf(each);
      expect(selector && document.querySelector(selector)).toBe(each);
    }
    expect(selectorOf(at("#cover"))).toBe("#cover");
    at("#cover").removeAttribute("id");
    // Not from ids React counts out as it draws, which are others next time.
    expect(selectorOf(at("img"))).toBe("#main > section:nth-of-type(1) > img:nth-of-type(1)");
    expect(selectorOf(at("video"))).toBe("#main > section:nth-of-type(2) > video:nth-of-type(1)");
    at("#root").removeAttribute("id");
    expect(selectorOf(at("footer"))).toBe("body > div:nth-of-type(1) > footer:nth-of-type(1)");
  });

  it("goes past an id that two things have", () => {
    at("#row").id = "cell";
    expect(selectorOf(at("li"))).toBe("#main > section:nth-of-type(2) > ul:nth-of-type(1) > li:nth-of-type(1)");
  });

  it("is none for the page itself, or a thing that left it", () => {
    expect(selectorOf(document.body)).toBeNull();
    const gone = at("#cover");
    gone.remove();
    expect(selectorOf(gone)).toBeNull();
  });

  it("finds only a thing of its kind, that isn't the tool's", () => {
    expect(find({ selector: "#cover", thing: "picture" })).toBe(at("#cover"));
    expect(find({ selector: "#cover", thing: "text" })).toBeNull();
    expect(find({ selector: "#gone", thing: "picture" })).toBeNull();
    expect(find({ selector: "#ours", thing: "button" })).toBeNull();
    expect(find({ selector: null, thing: "page" })).toBeNull();
    expect(find({ selector: "not a [selector", thing: "text" })).toBeNull();
  });
});

describe("where it is", () => {
  it("is the whole field for what's written in one, and never those words", () => {
    at("#main").insertAdjacentHTML(
      "beforeend",
      `<div id="letter" contenteditable="true" aria-label="Your message"><p id="draft">Being <b id="bold">written</b></p><a id="linked" href="/x">Private</a></div>
       <div id="bare-editor" contenteditable><h2 id="titled">Not for you</h2></div><select id="choice"><option id="picked">Mine</option></select>`,
    );
    for (const inside of ["#draft", "#bold", "#linked"]) expect(wholeThing(at(inside))).toBe(at("#letter"));
    expect(wholeThing(at("#titled"))).toBe(at("#bare-editor"));
    expect(wholeThing(at("#picked"))).toBe(at("#choice"));
    expect([thingOf(at("#letter")), wordsOf(at("#letter"))]).toEqual(["field", "Your message"]);
    expect(wordsOf(at("#bare-editor"))).toBe("");
    // Asked of a part itself, it still says nothing.
    for (const inside of ["#draft", "#bold", "#linked", "#titled", "#picked"]) expect(wordsOf(at(inside))).toBe("");
  });

  it("is kept as a share of the thing", () => {
    box(at("#cover"), [100, 50, 200, 100]);
    expect(within(at("#cover"), 150, 125)).toEqual({ at_x: 0.25, at_y: 0.75 });
    expect(within(at("#cover"), 0, 1000)).toEqual({ at_x: 0, at_y: 1 });
    box(at("#cover"), [0, 0, 0, 0]);
    expect(within(at("#cover"), 5, 5)).toEqual({ at_x: 0.5, at_y: 0.5 });
  });

  it("is found again where the thing is now, and on one of its lines when a narrower page breaks it in two", () => {
    box(at("a"), [100, 50, 200, 100]);
    expect(spotIn(at("a"), 0.25, 0.75)).toEqual([150, 125]);
    // "about the" ends one line and "tour" starts the next: the middle of the two is neither.
    box(at("a"), [16, 90, 336, 40]);
    const lines = [new DOMRect(282, 90, 70, 18), new DOMRect(16, 112, 28, 18)];
    vi.spyOn(at("a"), "getClientRects").mockReturnValue(lines as unknown as DOMRectList);
    expect(spotIn(at("a"), 0.5, 0.5)).toEqual([317, 99]);
    expect(spotIn(at("a"), 0.1, 0)).toEqual([30, 121]);
    expect(spotIn(at("a"), 0.875, 0.2)).toEqual([310, 98]);
  });

  it("takes in what's around it, and stops at the page's main part", () => {
    box(at("#in-text"), [10, 10, 40, 20]);
    box(at("#said"), [10, 10, 40, 21]); // the same to look at
    box(at("#said").parentElement as Element, [0, 0, 400, 200]);
    box(at("#main"), [0, 0, 800, 900]);
    box(at("#root"), [0, 0, 1000, 1000]);
    expect(around(at("#in-text"))).toBe(at("#said").parentElement);
    expect(around(at("#said").parentElement as Element)).toBeNull();
    expect(around(at("#main"))).toBeNull();
  });

  it("is only for what's drawn, and a key stops at each of those", () => {
    for (const each of document.querySelectorAll("body *")) box(each, [0, 0, 10, 10]);
    box(at("#cover"), [0, 0, 0, 0]);
    (at("footer") as HTMLElement).style.visibility = "hidden";
    expect(isDrawn(at("#cover"))).toBe(false);
    expect(isDrawn(at("footer"))).toBe(false);
    const stops = thingsHere();
    expect(stops.slice(0, 5)).toEqual([at("header"), at("nav"), at("a"), at("h1"), at("#said")]);
    for (const not of ["#cover", "footer", "#in-link", "#in-heading", "#shape", "#empty", "#ours"]) expect(stops).not.toContain(at(not));
  });
});
