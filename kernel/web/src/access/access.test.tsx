import { QueryClient } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { KernelProviders } from "../app/mount";
import { SESSION_KEY, setSessionUser, type SessionUser } from "../session/session";
import { problem, routedFetch } from "../test-fetch";
import { useAccess } from "./access";

const member: SessionUser = {
  id: "6f1c2b9e-0a43-4c55-9d0c-6a7e2f1b3c4d",
  email: "a@mechframe.test",
  roles: ["member"],
  permissions: [],
  verified: true,
  second_factor: false,
};

const GOLD = { module: "memberships", label: "Join Gold", link: "/join/gold" };
const ACCESS = "GET /api/kernel/access";

/** The questions the page sent: the providers read the site and the modules too. */
function asked(requests: Request[]): URL[] {
  return requests.map((request) => new URL(request.url)).filter((url) => url.pathname === "/api/kernel/access");
}

function setUp(session: SessionUser | null | "loading" = null) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (session !== "loading") queryClient.setQueryData(SESSION_KEY, session);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <KernelProviders queryClient={queryClient} setup={{ modules: [], adminSections: [] }}>
      {children}
    </KernelProviders>
  );
  return { queryClient, wrapper };
}

describe("useAccess (hook 9, entitlements)", () => {
  it("is not granted while it loads, then says what the server answered, and asks for the kind and the id", async () => {
    const { sent } = routedFetch({ [ACCESS]: { status: 200, body: { granted: true, offers: [] } } });
    const { result } = renderHook(() => useAccess("downloads.file", "f-1"), { wrapper: setUp(member).wrapper });
    expect(result.current).toEqual({ granted: false, offers: [], loading: true });
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });
    expect(result.current).toEqual({ granted: true, offers: [], loading: false });
    const [question, ...more] = asked(sent);
    expect(more).toEqual([]);
    expect(question?.searchParams.get("kind")).toBe("downloads.file");
    expect(question?.searchParams.get("id")).toBe("f-1");
  });

  it("gives a visitor the offers, still not granted", async () => {
    routedFetch({ [ACCESS]: { status: 200, body: { granted: false, offers: [GOLD] } } });
    const { result } = renderHook(() => useAccess("media.video", "v-1"), { wrapper: setUp(null).wrapper });
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });
    expect(result.current).toEqual({ granted: false, offers: [GOLD], loading: false });
  });

  it("waits for the session before it asks, so one question never goes out as the wrong person", async () => {
    const { sent } = routedFetch({ [ACCESS]: { status: 200, body: { granted: true, offers: [] } } });
    const { queryClient, wrapper } = setUp("loading");
    const { result } = renderHook(() => useAccess("media.video", "v-1"), { wrapper });
    // The session read isn't answered by this fetch, so the session stays loading.
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current).toEqual({ granted: false, offers: [], loading: true });
    expect(asked(sent)).toEqual([]);
    act(() => {
      queryClient.setQueryData(SESSION_KEY, member);
    });
    await waitFor(() => {
      expect(result.current.granted).toBe(true);
    });
  });

  it("is not granted and not loading when the server refuses or can't be reached", async () => {
    routedFetch({ [ACCESS]: problem(429, "kernel.rate_limited") });
    const { result } = renderHook(() => useAccess("media.video", "v-1"), { wrapper: setUp(member).wrapper });
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });
    expect(result.current).toEqual({ granted: false, offers: [], loading: false });
  });

  it("asks nothing while the session can't be read, so no answer is kept under the wrong person (CodeRabbit on #200)", async () => {
    // No answer for the session read: it fails, and the person asking stays unknown.
    const { sent } = routedFetch({ [ACCESS]: { status: 200, body: { granted: true, offers: [] } } });
    const { result } = renderHook(() => useAccess("media.video", "v-1"), { wrapper: setUp("loading").wrapper });
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });
    expect(result.current).toEqual({ granted: false, offers: [], loading: false });
    expect(asked(sent)).toEqual([]);
  });

  it("asks nothing for a kind or an id that is empty", async () => {
    const { sent } = routedFetch({ [ACCESS]: { status: 200, body: { granted: true, offers: [] } } });
    const { result } = renderHook(() => useAccess("media.video", ""), { wrapper: setUp(member).wrapper });
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current).toEqual({ granted: false, offers: [], loading: false });
    expect(asked(sent)).toEqual([]);
  });

  it("never gives one person's answer to the next, even when the cache wasn't cleared for the change", async () => {
    let first = true;
    routedFetch({
      [ACCESS]: () => ({ status: 200, body: first ? { granted: true, offers: [] } : { granted: false, offers: [GOLD] } }),
    });
    const { queryClient, wrapper } = setUp(member);
    const drawn: boolean[] = [];
    const { result } = renderHook(
      () => {
        const access = useAccess("media.video", "v-1");
        drawn.push(access.granted);
        return access;
      },
      { wrapper },
    );
    await waitFor(() => {
      expect(result.current.granted).toBe(true);
    });

    // The session changes without `setSessionUser`'s clearing of the person's answers.
    first = false;
    const before = drawn.length;
    act(() => {
      queryClient.setQueryData(SESSION_KEY, { ...member, id: "11111111-2222-4333-8444-555555555555" });
    });
    await waitFor(() => {
      expect(result.current).toEqual({ granted: false, offers: [GOLD], loading: false });
    });
    expect(drawn.slice(before)).not.toContain(true);
  });

  it("is false again the moment the person signs out, and asked again as the next person who signs in", async () => {
    let signedIn = true;
    routedFetch({
      [ACCESS]: () => ({ status: 200, body: signedIn ? { granted: true, offers: [] } : { granted: false, offers: [GOLD] } }),
    });
    const { queryClient, wrapper } = setUp(member);
    const drawn: boolean[] = [];
    const { result } = renderHook(
      () => {
        const access = useAccess("media.video", "v-1");
        drawn.push(access.granted);
        return access;
      },
      { wrapper },
    );
    await waitFor(() => {
      expect(result.current.granted).toBe(true);
    });

    signedIn = false;
    const before = drawn.length;
    await act(async () => {
      await setSessionUser(queryClient, null);
    });
    // Never the last person's answer for the next, not even for a render.
    await waitFor(() => {
      expect(result.current.granted).toBe(false);
    });
    expect(drawn.length).toBeGreaterThan(before);
    expect(drawn.slice(before)).not.toContain(true);
    await waitFor(() => {
      expect(result.current).toEqual({ granted: false, offers: [GOLD], loading: false });
    });

    signedIn = true;
    await act(async () => {
      await setSessionUser(queryClient, { ...member, id: "11111111-2222-4333-8444-555555555555" });
    });
    await waitFor(() => {
      expect(result.current.granted).toBe(true);
    });
  });
});
