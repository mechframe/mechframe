// What breaks on a page, told to the site (decision 0166): the four ways in, each once, five
// in a page load, and nothing in development.
import { act, render, screen, waitFor } from "@testing-library/react";
import type { Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiProblem } from "../api/problem";
import { defineModule } from "../modules";
import { routedFetch } from "../test-fetch";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { mountApp } from "./mount";
import { MOST, catchPageErrors, forgetPageErrors, pageErrored, pagesAre } from "./pageErrors";

const TO = "/api/kernel/page-errors";
const AT = "at ce (http://localhost:3000/assets/index-1a2b.js:1:105)";

/** An error thrown by the built site. */
function broke(message = "cart is undefined", name = "TypeError"): Error {
  const error = new Error(message);
  error.name = name;
  error.stack = `${name}: ${message}\n    ${AT}`;
  return error;
}

/** The page's own script, as a built site's index.html has it. */
function builtAs(src: string): void {
  const script = document.createElement("script");
  // Its address alone: jsdom runs no module.
  script.type = "module";
  script.setAttribute("src", src);
  document.head.append(script);
}

type Call = { method: string; path: string; body: unknown; credentials: string; keepalive: boolean };

/** What's sent, as the site would get it. */
function sends(answer = 204): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const words = await request.clone().text();
    calls.push({
      method: request.method,
      path: new URL(request.url).pathname,
      body: words ? JSON.parse(words) : null,
      credentials: request.credentials,
      keepalive: request.keepalive,
    });
    if (answer === 0) throw new TypeError("Failed to fetch");
    return new Response(null, { status: answer });
  });
  return calls;
}

/** What's sent of errors, once `count` are. */
async function sentOf(calls: Call[], count: number): Promise<Record<string, unknown>[]> {
  const errors = () => calls.filter((call) => call.path === TO).map((call) => call.body as Record<string, unknown>);
  await waitFor(() => {
    expect(errors()).toHaveLength(count);
  });
  await new Promise((later) => setTimeout(later)); // and no more after
  expect(errors()).toHaveLength(count);
  return errors();
}

beforeEach(() => {
  forgetPageErrors();
  builtAs("/assets/index-1a2b.js");
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  for (const script of document.head.querySelectorAll("script")) script.remove();
  history.pushState(null, "", "/");
});

describe("what's told", () => {
  it("an error no code caught, with the page and the build, without the visitor's cookies", async () => {
    const calls = sends();
    pagesAre(() => ({ path: "/blog/hello", route: "/blog/:slug" }));
    window.dispatchEvent(new ErrorEvent("error", { error: broke() }));
    await sentOf(calls, 1);
    expect(calls).toEqual([
      {
        method: "POST",
        path: TO,
        credentials: "omit",
        keepalive: true,
        body: {
          saw: "nothing",
          name: "TypeError",
          message: "cart is undefined",
          stack: `TypeError: cart is undefined\n    ${AT}`,
          part: "",
          path: "/blog/hello",
          route: "/blog/:slug",
          build: "index-1a2b.js",
        },
      },
    ]);
  });

  it("a promise nobody handled, as far as the app is up", async () => {
    const calls = sends();
    const event = new Event("unhandledrejection") as Event & { reason: unknown };
    event.reason = broke("no such thread");
    window.dispatchEvent(event);
    expect(await sentOf(calls, 1)).toMatchObject([{ saw: "nothing", message: "no such thread", path: "/", route: "" }]);
  });

  it("a part that failed to draw, by its name, once however often it's tried", async () => {
    const calls = sends();
    const Part = (): never => {
      throw new Error("no dates");
    };
    const { rerender } = render(
      <ErrorBoundary where="blog's part of site.footer">
        <Part />
      </ErrorBoundary>,
    );
    screen.getByRole("button", { name: "Try again" }).click();
    rerender(
      <ErrorBoundary where="blog's part of site.footer">
        <Part />
      </ErrorBoundary>,
    );
    expect(await sentOf(calls, 1)).toMatchObject([{ saw: "part", part: "blog's part of site.footer", name: "Error", message: "no dates" }]);
  });

  it("a page that failed, by the shape of its address", async () => {
    const broken = defineModule({
      id: "broken",
      routes: {
        public: [
          {
            path: "/broken/:id",
            lazy: () =>
              Promise.resolve({
                default: () => {
                  throw new Error("boom");
                },
              }),
          },
        ],
        member: [],
        admin: [],
      },
    });
    const site = { name: "Shown", description: "", kind: "Organization", logo: "", card_image: "", same_as: [] };
    const sent: Record<string, unknown>[] = [];
    routedFetch({
      "GET /api/kernel/site": { status: 200, body: site },
      "GET /api/kernel/modules": { status: 200, body: { on: ["broken"] } },
      "GET /api/auth/session": { status: 200, body: { user: null } },
    });
    const routed = globalThis.fetch;
    vi.stubGlobal("fetch", async (request: Request) => {
      if (new URL(request.url).pathname !== TO) return routed(request);
      sent.push((await request.json()) as Record<string, unknown>);
      return new Response(null, { status: 204 });
    });
    history.pushState(null, "", "/broken/7");
    document.body.innerHTML = '<div id="root"></div>';
    let root: Root | undefined;
    try {
      root = await mountApp({ modules: [broken] });
      expect(await screen.findByRole("heading", { name: "Something went wrong" })).toBeInTheDocument();
      await waitFor(() => {
        expect(sent).toMatchObject([{ saw: "page", message: "boom", path: "/broken/7", route: "/broken/:id" }]);
      });
    } finally {
      act(() => root?.unmount());
      document.body.innerHTML = "";
    }
  });

  it("an answer the site refused, by its code", async () => {
    const calls = sends();
    const problem = new ApiProblem({ type: "", title: "Broke", status: 500, detail: "It broke.", code: "shop.broke" });
    problem.stack = AT;
    pageErrored(problem, "nothing");
    expect(await sentOf(calls, 1)).toMatchObject([{ name: "ApiProblem", message: "500 shop.broke: It broke." }]);
  });

  it("something thrown that isn't an error, without what it holds", async () => {
    const calls = sends();
    pageErrored("plain words", "page");
    pageErrored({ email: "me@example.com" }, "page");
    expect(await sentOf(calls, 2)).toMatchObject([
      { name: "Error", message: "plain words", stack: "" },
      { name: "Error", message: "Something that isn't an error was thrown.", stack: "" },
    ]);
  });

  it("the same words from another place, which is another error", async () => {
    const calls = sends();
    const other = broke();
    other.stack = "TypeError: cart is undefined\n    at fe (http://localhost:3000/assets/Cart-9z8y.js:1:7)";
    pageErrored(broke(), "nothing");
    pageErrored(other, "nothing");
    expect((await sentOf(calls, 2)).map((each) => each.stack)).toEqual([broke().stack, other.stack]);
  });

  it("one left out at first, once it's seen to take the page with it", async () => {
    const calls = sends();
    const error = Object.assign(broke(), { stack: "" }); // as an extension's might be
    pageErrored(error, "nothing");
    pageErrored(error, "page");
    expect(await sentOf(calls, 1)).toMatchObject([{ saw: "page" }]);
  });

  it("from a built page whose first script is somebody else's", async () => {
    for (const script of document.head.querySelectorAll("script")) script.remove();
    builtAs("https://stats.example/hello.js");
    builtAs("/assets/index-1a2b.js");
    const calls = sends();
    pageErrored(broke(), "nothing");
    expect(await sentOf(calls, 1)).toMatchObject([{ build: "index-1a2b.js" }]);
  });

  it("with no half of a character left where it's cut, which the site couldn't read", async () => {
    const calls = sends();
    pagesAre(() => ({ path: `/${"p".repeat(998)}😀`, route: "/:id" }));
    pageErrored(broke(`${"m".repeat(1999)}😀 and \ud83d on its own`), "part", "blog's 😀 part");
    expect(await sentOf(calls, 1)).toMatchObject([{ message: `${"m".repeat(1999)}\ufffd`, path: `/${"p".repeat(998)}\ufffd`, part: "blog's 😀 part" }]);
  });

  it("cut to what the site takes", async () => {
    const calls = sends();
    const long = broke("m".repeat(5000), "N".repeat(500));
    pagesAre(() => ({ path: `/${"p".repeat(3000)}`, route: `/${"r".repeat(3000)}` }));
    pageErrored(long, "part", "w".repeat(500));
    const [body] = await sentOf(calls, 1);
    expect(Object.fromEntries(Object.entries(body ?? {}).map(([key, value]) => [key, String(value).length]))).toEqual({
      saw: 4,
      name: 200,
      message: 2000,
      stack: 5000 + 500 + 2 + 5 + AT.length,
      part: 200,
      path: 1000,
      route: 300,
      build: 13,
    });
  });
});

describe("what isn't", () => {
  it.each([
    ["an extension's error", () => Object.assign(broke(), { stack: "at w (chrome-extension://abc/content.js:1:2)" })],
    ["a connection that dropped", () => ApiProblem.unreachable()],
    ["something with no stack that no visitor saw", () => "plain words"],
  ])("%s", async (_, made) => {
    const calls = sends();
    pageErrored(made(), "nothing");
    await sentOf(calls, 0);
  });

  it("another site's script, of which the browser says nothing", async () => {
    const calls = sends();
    window.dispatchEvent(new ErrorEvent("error", { message: "Script error.", error: null }));
    await sentOf(calls, 0);
  });

  it("the same error twice, or the same words in another", async () => {
    const calls = sends();
    const error = broke();
    pageErrored(error, "nothing");
    pageErrored(error, "page"); // caught further up
    pageErrored(broke(), "nothing");
    await sentOf(calls, 1);
  });

  it(`more than ${String(MOST)} in one page load`, async () => {
    const calls = sends();
    for (let each = 0; each < MOST + 3; each += 1) pageErrored(broke(`number ${String(each)}`), "nothing");
    await sentOf(calls, MOST);
  });

  it.each(["/src/main.tsx", ""])("anything in development, where the page's script is %o", async (src) => {
    for (const script of document.head.querySelectorAll("script")) script.remove();
    if (src) builtAs(src);
    const calls = sends();
    pageErrored(broke(), "page");
    await sentOf(calls, 0);
  });
});

describe("its manners", () => {
  it.each([0, 429, 500])("one that can't be sent (%d) is let go, with nothing said of it", async (status) => {
    const unhandled = vi.fn();
    window.addEventListener("unhandledrejection", unhandled);
    const calls = sends(status);
    pageErrored(broke(), "nothing");
    await sentOf(calls, 1);
    window.removeEventListener("unhandledrejection", unhandled);
    expect(unhandled).not.toHaveBeenCalled();
  });

  it("something that can't even be read is let go", () => {
    sends();
    const odd = new Proxy(new Error("x"), {
      get() {
        throw new Error("no");
      },
    });
    expect(() => {
      pageErrored(odd, "page");
    }).not.toThrow();
  });

  it("listens once, however often it's asked to", async () => {
    const calls = sends();
    catchPageErrors();
    catchPageErrors();
    window.dispatchEvent(new ErrorEvent("error", { error: broke() }));
    await sentOf(calls, 1);
  });
});
