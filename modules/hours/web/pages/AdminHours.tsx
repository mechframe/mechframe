// Hours, /admin/hours (`dev plans/contracts/hours.md` §2): closed today, the week, the holidays
// and other days that aren't like it, and the place. What everybody sees is the site's page,
// a press away.
import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type SubmitEvent } from "react";

import { AdminPage, ApiProblem, Button, Card, Field, Input, LinkButton, LoadError, Switch, Table, failureWords, useToast, type Column } from "@/kernel";

import { ADMIN, DAYS, HOURS, KINDS, PATH, TODAY, api, useApiQuery, type DayView, type HoursAdmin, type Kind } from "../api";
import { DayDialog } from "../components/DayDialog";
import { PlaceDialog } from "../components/PlaceDialog";
import { WeekCard } from "../components/WeekCard";
import "../hours.css";

type Holiday = HoursAdmin["ask"][number];
/** What's open over the page. */
type Open = { what: "day"; day?: DayView; start?: Holiday } | { what: "place" };
/** Puts what a save answered on the page, and says so. */
type Take = (page: HoursAdmin | undefined, said: string) => void;

const KEY = ["get", ADMIN] as const;

function Today({ page, today, onSaved, onStale }: { page: HoursAdmin; today: NonNullable<HoursAdmin["today"]>; onSaved: Take; onStale: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const put = async (closed: boolean, words: string, said: string) => {
    setBusy(true);
    try {
      const { data } = await api.PUT(TODAY, { body: { on: today.on, closed, note: words } });
      setNote(null);
      onSaved(data, said);
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "hours.another_day") onStale();
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setBusy(false);
    }
  };
  const save = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    void put(true, note ?? today.note, "It's on the site.");
  };
  return (
    <Card title={page.shown.now?.words ?? "Today"} description={`What the site says now. It's ${today.words} there.`}>
      <Switch
        label="Closed today"
        hint="For a day that didn't go to plan. It closes at once, and you're back to your usual hours at midnight."
        checked={today.closed}
        disabled={busy}
        onChange={(closed) => void put(closed, "", closed ? "The site says you're closed today." : "You're back to your usual hours.")}
      />
      {today.closed ? (
        <form className="mf-hours-why" onSubmit={save}>
          <Field label="Why, if you like" hint="A line beside it on the site, such as: the power's out.">
            <Input
              value={note ?? today.note}
              maxLength={200}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          </Field>
          <Button type="submit" disabled={busy || (note ?? today.note) === today.note}>
            Save
          </Button>
        </form>
      ) : null}
    </Card>
  );
}

function Asked({ ask, onOpen, onSaved }: { ask: Holiday[]; onOpen: (start: Holiday) => void; onSaved: Take }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const answer = async ({ name, on }: Holiday, kind: Kind) => {
    setBusy(true);
    try {
      const { data } = await api.POST(DAYS, { body: { first: on, last: on, kind, hours: [], name, note: "" } });
      onSaved(data, kind === "closed" ? `${name}: closed.` : `${name}: open as usual.`);
      // Its row went, and the focus with it.
      heading.current?.focus();
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setBusy(false);
    }
  };
  if (ask.length === 0) return null;
  return (
    <div className="mf-hours-ask">
      <h3 ref={heading} tabIndex={-1} className="mf-hours-heading">
        Are you open?
      </h3>
      <ul className="mf-hours-days">
        {ask.map((each) => (
          <li key={each.on} className="mf-hours-asked">
            <span className="mf-hours-words">
              <span className="mf-hours-name">{each.name}</span>
              <span className="mf-hours-quiet">{each.when}</span>
            </span>
            <span className="mf-hours-buttons">
              <Button size="small" aria-label={`Closed on ${each.name}`} disabled={busy} onClick={() => void answer(each, "closed")}>
                Closed
              </Button>
              <Button size="small" aria-label={`Open as usual on ${each.name}`} disabled={busy} onClick={() => void answer(each, "usual")}>
                Open as usual
              </Button>
              <Button
                size="small"
                aria-label={`Other hours on ${each.name}`}
                onClick={() => {
                  onOpen(each);
                }}
              >
                Other hours
              </Button>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Days({ page, onOpen, onSaved, onStale }: { page: HoursAdmin; onOpen: (open: Open) => void; onSaved: Take; onStale: () => void }) {
  const toast = useToast();
  const columns: readonly Column<DayView>[] = [
    {
      key: "when",
      header: "Day",
      cell: ({ name, when }) => (
        <span className="mf-hours-words">
          <span>{name || when}</span>
          {name ? <span className="mf-hours-quiet">{when}</span> : null}
        </span>
      ),
    },
    {
      key: "hours",
      header: "Hours",
      cell: ({ words, note }) => (
        <span className="mf-hours-words">
          <span>{words}</span>
          {note ? <span className="mf-hours-quiet">{note}</span> : null}
        </span>
      ),
    },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (day) => (
        <Button
          size="small"
          aria-label={`Change it: ${day.name || day.when}`}
          onClick={() => {
            onOpen({ what: "day", day });
          }}
        >
          Change it
        </Button>
      ),
    },
  ];
  const remind = async (holidays: boolean) => {
    try {
      const { data } = await api.PUT(ADMIN, { body: { version: page.version, holidays } });
      onSaved(data, holidays ? "US holidays are asked about two weeks ahead." : "Holidays aren't asked about any more.");
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "kernel.settings_conflict") onStale();
      toast({ tone: "danger", text: failureWords(error) });
    }
  };
  return (
    <Card title="Holidays and other days" description="Days that aren't like the week. They're on the site as soon as you add them.">
      <Asked
        ask={page.ask}
        onSaved={onSaved}
        onOpen={(start) => {
          onOpen({ what: "day", start });
        }}
      />
      <Table
        caption="Days that aren't like the week, the next one first"
        captionHidden
        columns={columns}
        rows={page.days}
        rowKey={({ id }) => id}
        rowHeader="when"
        stacks
        empty={<p className="mf-hours-quiet">No days added yet.</p>}
      />
      <Switch label="Ask about US holidays" hint="Two weeks ahead, on the Dashboard, when you'd be open that day." checked={page.holidays} onChange={(on) => void remind(on)} />
    </Card>
  );
}

function PlaceCard({ page, onOpen }: { page: HoursAdmin; onOpen: () => void }) {
  const { place } = page;
  const town = [place.city, [place.region, place.postal_code].filter(Boolean).join(" ")].filter(Boolean).join(", ");
  const lines = [place.name, place.street, town, place.phone].filter(Boolean);
  return (
    <Card title="The place" description="Search engines need the address to show your hours beside your name.">
      <div className="mf-hours-words">
        <span className="mf-hours-name">{KINDS[place.kind]}</span>
        {lines.length > 0 ? lines.map((line) => <span key={line}>{line}</span>) : <span className="mf-hours-quiet">No address or phone number yet.</span>}
      </div>
      <Button onClick={onOpen}>Change the place</Button>
    </Card>
  );
}

export default function AdminHours() {
  const queries = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState<Open | null>(null);
  const add = useRef<HTMLButtonElement>(null);
  const read = useApiQuery("get", ADMIN);
  const page = read.data;
  const again = () => void queries.invalidateQueries({ queryKey: KEY });
  const take: Take = (saved, said) => {
    if (saved) queries.setQueryData(KEY, saved);
    void queries.invalidateQueries({ queryKey: ["get", HOURS] });
    toast({ tone: "success", text: said });
  };
  const close = () => {
    setOpen(null);
  };
  return (
    <AdminPage
      page="Hours"
      title="Hours"
      lead="When people can come, or call. The site, and search engines, say what you say here."
      actions={
        page?.shown.set ? (
          <>
            <LinkButton to={PATH}>See the page</LinkButton>
            <Button
              ref={add}
              variant="primary"
              onClick={() => {
                setOpen({ what: "day" });
              }}
            >
              Add a day
            </Button>
          </>
        ) : null
      }
    >
      <div className="mf-hours-admin">
        {page ? (
          <>
            {page.today ? <Today page={page} today={page.today} onSaved={take} onStale={again} /> : null}
            <WeekCard page={page} onSaved={take} onStale={again} />
            {page.shown.set ? <Days page={page} onOpen={setOpen} onSaved={take} onStale={again} /> : null}
            <PlaceCard
              page={page}
              onOpen={() => {
                setOpen({ what: "place" });
              }}
            />
          </>
        ) : read.isError ? (
          <LoadError what="Your hours" error={read.error} onRetry={() => void read.refetch()} />
        ) : (
          <p role="status" className="mf-hours-quiet">
            Loading…
          </p>
        )}
      </div>
      {open === null || !page ? null : open.what === "place" ? (
        <PlaceDialog
          page={page}
          onDone={(saved, said) => {
            take(saved, said);
            close();
          }}
          onClose={close}
        />
      ) : (
        <DayDialog
          day={open.day}
          start={open.start}
          returnTo={add}
          onDone={(saved, said) => {
            take(saved, said);
            close();
          }}
          onStale={again}
          onClose={close}
        />
      )}
    </AdminPage>
  );
}
