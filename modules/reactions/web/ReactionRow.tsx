// The row of reactions under a thing (`content.reactions`; `dev plans/contracts/reactions.md`
// §2): one button per reaction the site offers, its icon, its count and its name,
// pressed when it's the reader's own. Pressing changes the count at once and puts it
// back if the server refuses. Signed out, the counts show and pressing goes to sign-in;
// an unverified member is told to verify their address first. A thing the site
// doesn't show now, or a read that fails, draws nothing: the page goes on without it.
// `keys` draws only those of the palette, and `small` the smaller pill: a comment's
// heart is `love` alone (decision 0069). A read is kept 30 seconds, so a page that
// read many rows at once (`primeReactions`) doesn't read each again.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { ApiProblem, SESSION_KEY, failureWords, signInFor, useSession, useToast, type ReactionPartProps, type SessionUser } from "@/kernel";

import { FRESH, PRESS, READ, api, readOf, useApiQuery, type Counted, type Reactions } from "./api";
import { ReactionIcon } from "./icons";
import "./reactions.css";

const UNVERIFIED = "reactions.email_unverified";

/** The thing's row with `key` pressed or let go, in the palette's order. */
function toggled(item: Counted, key: string, on: boolean, order: string[]): Counted {
  const mine = on ? item.mine.filter((each) => each !== key) : [...item.mine, key];
  return {
    ...item,
    counts: { ...item.counts, [key]: Math.max(0, (item.counts[key] ?? 0) + (on ? -1 : 1)) },
    mine: order.filter((each) => mine.includes(each)),
  };
}

export default function ReactionRow({ type, id, keys, small }: ReactionPartProps) {
  const session = useSession();
  const init = readOf(type, id);
  const found = useApiQuery("get", READ, init, { staleTime: FRESH });
  const queryClient = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const { pathname, search, hash } = useLocation();
  const [unverified, setUnverified] = useState(false);
  // The keys whose press is on its way: another press of one waits for its answer.
  const sending = useRef(new Set<string>());
  // The row's writes go one after the other, each after the last one's answer, so the
  // server counts each with the ones before it saved; and the answer is drawn only when
  // no press is queued after it, since it can't hold that one yet (Codex on #170).
  const queue = useRef<Promise<void>>(Promise.resolve());
  const queued = useRef(0);
  // Whether the row is still drawn. A write, its answer and its putting back are the
  // presser's alone: none goes out or lands once someone else is signed in, or no one,
  // or the row has gone, each asked at that moment from the cache, not at the last
  // render (CodeRabbit and cubic on #170).
  const drawn = useRef(true);
  useEffect(() => {
    drawn.current = true;
    return () => {
      drawn.current = false;
    };
  }, []);

  const item = found.data?.items[0];
  // A read that fails draws nothing, a refetch's too, though the last answer is kept (cubic on #170).
  if (found.error || !found.data || !item) return null;
  // The order a press keeps is the whole palette's, so a row drawing some keys never drops
  // the others from the thing's shared answer (cubic on #175); `keys` only chooses what's drawn.
  const order = found.data.palette.map((choice) => choice.key);
  const palette = keys ? found.data.palette.filter((choice) => keys.includes(choice.key)) : found.data.palette;
  const queryKey = ["get", READ, init];

  const set = (next: (row: Counted) => Counted) => {
    queryClient.setQueryData<Reactions>(queryKey, (current) =>
      current ? { ...current, items: current.items.map((each) => (each.id === id ? next(each) : each)) } : current,
    );
  };

  const press = async (key: string) => {
    if (session.status === "signed-out") {
      void navigate(signInFor(`${pathname}${search}${hash}`));
      return;
    }
    // Not read yet, or not reachable: nothing to do until it's known (cubic on #170).
    if (session.status !== "signed-in") return;
    if (sending.current.has(key)) return;
    const shown = queryClient.getQueryData<Reactions>(queryKey)?.items.find((each) => each.id === id) ?? item;
    const on = shown.mine.includes(key);
    // Adding needs a verified address; taking one's own back never does (CodeRabbit on #170).
    if (!on && !session.user.verified) {
      setUnverified(true);
      return;
    }
    const by = session.user.id;
    const still = () => drawn.current && queryClient.getQueryData<SessionUser | null>(SESSION_KEY)?.id === by;
    // A press dropped leaves the row to be read again, so no unsaved press stays drawn (cubic on #170).
    const dropped = () => {
      void queryClient.invalidateQueries({ queryKey });
    };
    sending.current.add(key);
    queued.current += 1;
    // A read already on its way began before this press, so it would draw over it:
    // it's stopped, here and before a saved answer is drawn (CodeRabbit on #170).
    void queryClient.cancelQueries({ queryKey });
    set((row) => toggled(row, key, on, order));
    const write = async () => {
      try {
        if (!still()) {
          dropped();
          return;
        }
        const at = { params: { path: { type, id, key } } };
        const { data } = on ? await api.DELETE(PRESS, at) : await api.PUT(PRESS, at);
        if (!still()) {
          dropped();
          return;
        }
        if (data && queued.current === 1) {
          await queryClient.cancelQueries({ queryKey });
          if (still()) set(() => data);
        }
      } catch (error) {
        if (!still()) {
          dropped();
          return;
        }
        set((row) => toggled(row, key, !on, order));
        if (error instanceof ApiProblem && error.code === UNVERIFIED) setUnverified(true);
        else toast({ tone: "danger", text: failureWords(error) || "That reaction wasn't saved. Try again." });
        void queryClient.invalidateQueries({ queryKey });
      } finally {
        queued.current -= 1;
        sending.current.delete(key);
      }
    };
    queue.current = queue.current.then(write);
    await queue.current;
  };

  return (
    <div className={small ? "mf-reactions mf-reactions-small" : "mf-reactions"}>
      <div role="group" aria-label="Reactions" className="mf-reactions-row">
        {palette.map((choice) => {
          const on = item.mine.includes(choice.key);
          const count = item.counts[choice.key] ?? 0;
          return (
            <button
              key={choice.key}
              type="button"
              className="mf-reaction"
              // Its name and its count, "Fire, 3": the count is the words it shows.
              aria-label={`${choice.label}, ${String(count)}`}
              aria-pressed={on}
              onClick={() => void press(choice.key)}
            >
              <ReactionIcon name={choice.key} />
              <span className="mf-reaction-count">{count}</span>
            </button>
          );
        })}
      </div>
      {unverified ? (
        <p className="mf-reactions-note" role="status">
          Verify your email address first. <Link to="/account">Go to your account</Link>
        </p>
      ) : null}
    </div>
  );
}
