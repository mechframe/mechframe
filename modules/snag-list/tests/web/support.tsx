// What the tool's and the admin page's tests share: a snag, the answers, and a page to point at.
import { vi } from "vitest";

import { defineModule } from "@/kernel";
import { renderApp, testUser } from "@/kernel/testing";

import { MANAGE, type SnagView, type Snags } from "../../web/api";
import snagList from "../../web/module.web";

export const API = "/api/snag-list/admin";
export const LIST = `GET ${API}/snags`;
export const ADD = `POST ${API}/snags`;
export const HERE = `GET ${API}/here`;
export const TEXT = `GET ${API}/text`;
export const ID = "11111111-1111-4111-8111-111111111111";
export const OTHER = "22222222-2222-4222-8222-222222222222";
export const READ = `GET ${API}/snags/${ID}`;
export const CHANGE = `PUT ${API}/snags/${ID}`;
export const REMOVE = `DELETE ${API}/snags/${ID}`;

export const one = (more: Partial<SnagView> = {}): SnagView => ({
  id: ID,
  state: "fix",
  words: "It's cut off.",
  path: "/music",
  query: "",
  title: "Music",
  selector: "#cover",
  thing: "picture",
  says: "Catalyst",
  at_x: 0.5,
  at_y: 0.5,
  width: 390,
  height: 844,
  theme: "machined-light",
  device: "Safari on iPhone",
  by: "Ana",
  made_at: "2029-12-30T07:40:00+00:00",
  moved_at: "2029-12-30T07:40:00+00:00",
  version: 3,
  ...more,
});

export type Answer = { status: number; body?: unknown };
export type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;
export type Sent = { asked: string; search: string; body: unknown };

export const ok = (body: unknown): Answer => ({ status: 200, body });
/** An answer that waits until it's let go. */
export function held(answer: () => Answer): { answer: () => Promise<Answer>; go: () => void } {
  const waiting: (() => void)[] = [];
  return {
    answer: () =>
      new Promise((given) => {
        waiting.push(() => {
          given(answer());
        });
      }),
    go: () => {
      for (const give of waiting.splice(0)) give();
    },
  };
}

export const here = (...items: SnagView[]): Answer => ok({ items });
export const list = (items: SnagView[], more: Partial<Snags> = {}): Answer => ok({ items, next_cursor: null, counts: { fix: items.length, check: 2, done: 1204 }, ...more });
export const refused = (status: number, code: string, detail: string): Answer => ({
  status,
  body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code },
});

export const user = testUser({ roles: ["member", "editor"], second_factor: true, permissions: [MANAGE] });

export const music = defineModule({
  id: "music",
  routes: {
    public: [
      {
        path: "/music",
        lazy: () =>
          Promise.resolve({
            default: () => (
              <main id="main">
                <h1>Music</h1>
                <div id="card">
                  <img id="cover" src="/c.jpg" alt="Catalyst" />
                </div>
                <a id="next" href="/about">
                  About us
                </a>
              </main>
            ),
          }),
      },
      { path: "/about", lazy: () => Promise.resolve({ default: () => <h1>About</h1> }) },
    ],
    member: [],
    admin: [],
  },
  slots: {},
});

/** Opens `path`, every request answered by its method and path; gives what was asked. */
export function open(path: string, answers: Answers, session: ReturnType<typeof testUser> = user): Sent[] {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const { pathname, search } = new URL(request.url);
      const words = request.method === "GET" ? "" : await request.clone().text();
      const key = `${request.method} ${pathname}`;
      sent.push({ asked: key, search: decodeURIComponent(search), body: words ? (JSON.parse(words) as unknown) : undefined });
      const found = answers[key];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      if (answer.status === 204) return new Response(null, { status: 204 });
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  renderApp({ path, modules: [snagList, music], session });
  return sent;
}
