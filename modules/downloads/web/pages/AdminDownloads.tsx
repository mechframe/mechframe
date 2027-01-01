// Marketplace › Downloads (/admin/downloads; `dev plans/contracts/marketplace.md` §2 C),
// drawn as VM Website's AdminDownloads board draws it: who can download what they
// bought and how many times, the private files with where each is sold, and the Rules.
// Those who hold `downloads.access.manage` see the purchases and the Rules; those who
// hold `downloads.file.manage` add files and see them. Files are never public: each
// download makes a fresh link that works for a short time.
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type SyntheticEvent } from "react";

import {
  AdminPage,
  ApiProblem,
  Button,
  Card,
  Dialog,
  EmptyState,
  Field,
  Icon,
  Input,
  LoadError,
  Pill,
  Switch,
  Table,
  UploadBar,
  UploadBox,
  sendFile,
  useSession,
  useToast,
  type Column,
} from "@/kernel";

import {
  FILE,
  FILES,
  GRANTS,
  MANAGE_ACCESS,
  MANAGE_FILES,
  MAX_BYTES,
  MORE,
  PARTS,
  RESEND,
  REVOKE,
  RULES,
  UPLOAD,
  UPLOADS,
  api,
  size,
  useApiQuery,
  type AdminFile,
  type AdminGrant,
  type Rules,
} from "../api";
import { tabHold } from "../tab";
import "../downloads.css";

function day(at: string): string {
  return new Date(at).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
}

/** Another module's, such as a printed code's: nobody bought it, so no link was ever emailed. */
const wasGiven = (grant: AdminGrant): boolean => grant.order_number === null;

function used(grant: AdminGrant): string {
  return `${String(grant.uses)} of ${String(grant.uses + grant.uses_left)} used`;
}

// --- who can download what -----------------------------------------------------------------

/**
 * Allow more and Resend links' request, its toast, and the list read again after. A
 * purchase waits while one is under way, from its row or the alert: Allow more adds uses,
 * so two would allow twice (Codex on #231). One for the page, shared by both.
 */
function useGrantActions(perPurchase: number) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [pending, setPending] = useState<ReadonlySet<string>>(() => new Set());
  const busy = (grant: AdminGrant) => pending.has(grant.id);
  const run = async (grant: AdminGrant, what: () => Promise<unknown>, done: string) => {
    if (busy(grant)) return;
    setPending((now) => new Set(now).add(grant.id));
    try {
      await what();
      toast({ tone: "success", text: done });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof ApiProblem ? error.detail : "That didn't go through. Try again." });
    } finally {
      await queryClient.invalidateQueries({ queryKey: ["get", GRANTS] });
      setPending((now) => {
        const next = new Set(now);
        next.delete(grant.id);
        return next;
      });
    }
  };
  const allowMore = (grant: AdminGrant) =>
    run(
      grant,
      () => api.POST(MORE, { params: { path: { grant_id: grant.id } }, body: { uses: perPurchase } }),
      `${String(perPurchase)} more download${perPurchase === 1 ? "" : "s"} allowed.`,
    );
  const resend = (grant: AdminGrant) =>
    run(grant, () => api.POST(RESEND, { params: { path: { grant_id: grant.id } } }), "Links sent again. The old ones stop working.");
  return { busy, allowMore, resend };
}

type GrantActions = ReturnType<typeof useGrantActions>;

/**
 * DA1: someone used all their downloads, drawn as the kit's warning note with Allow more in
 * it, which does what that purchase's row does (VM Website's AdminDownloads board). The kit's
 * Attention takes only a link for its action, so the note is drawn here in its classes.
 */
function UsedUp({ grant, actions }: { grant: AdminGrant; actions: GrantActions }) {
  return (
    <div className="mf-attention mf-attention--warning">
      <Icon name="warning" label="Warning" className="mf-attention-icon" />
      <div className="mf-attention-words">
        <span className="mf-attention-what">Someone used all their downloads</span>
        <span className="mf-attention-why">
          {grant.customer} used all their downloads of {grant.file.title}. Allow more, or reply from the Inbox.
        </span>
      </div>
      <Button size="small" disabled={actions.busy(grant)} onClick={() => void actions.allowMore(grant)}>
        Allow more
      </Button>
    </div>
  );
}

function Actions({ grant, actions, onRevoke }: { grant: AdminGrant; actions: GrantActions; onRevoke: (grant: AdminGrant) => void }) {
  const busy = actions.busy(grant);
  if (grant.revoked) return <span className="mf-downloads-muted">Revoked</span>;

  return (
    <span className="mf-downloads-actions">
      {grant.held ? (
        // Its buyer's bank has the payment (decision 0153): nothing is sent until that's settled,
        // nor once the bank has given them the money, which shop's Orders says in the same words.
        <Pill tone={grant.lost ? "neutral" : "warning"}>{grant.lost ? "Chargeback lost" : "On hold"}</Pill>
      ) : grant.uses_left <= 0 ? (
        <Button disabled={busy} onClick={() => void actions.allowMore(grant)}>
          Allow more
        </Button>
      ) : wasGiven(grant) ? null : (
        <Button disabled={busy} onClick={() => void actions.resend(grant)}>
          Resend links
        </Button>
      )}
      <Button
        disabled={busy}
        onClick={() => {
          onRevoke(grant);
        }}
      >
        Revoke
      </Button>
    </span>
  );
}

function Purchases({ perPurchase }: { perPurchase: number }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  // 50 a page, newest first; older ones load on asking, so each stays in reach (Codex on #221).
  const listed = useInfiniteQuery({
    queryKey: ["get", GRANTS, "pages"],
    initialPageParam: "",
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(GRANTS, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const [revoking, setRevoking] = useState<AdminGrant | null>(null);
  const actions = useGrantActions(perPurchase);
  if (listed.error && !listed.data) return <LoadError what="The downloads" error={listed.error} onRetry={() => void listed.refetch()} />;
  if (!listed.data) return null;
  const grants = listed.data.pages.flatMap((page) => page.items);
  const columns: Column<AdminGrant>[] = [
    {
      key: "customer",
      header: "Customer",
      cell: (grant) => (
        <span className="mf-downloads-who">
          <span className="mf-downloads-strong">{grant.customer}</span>
          <span className="mf-downloads-sub">{grant.member ? "Member" : wasGiven(grant) ? "Not sold, and no account" : "Guest, by email"}</span>
        </span>
      ),
    },
    { key: "item", header: "Item", cell: (grant) => <span className="mf-downloads-soft">{grant.file.title}</span> },
    {
      key: "downloads",
      header: "Downloads",
      // DA5: a used-up count in the danger colour; its words say so too.
      cell: (grant) => <span className={grant.uses_left <= 0 ? "mf-downloads-count mf-downloads-out" : "mf-downloads-count"}>{used(grant)}</span>,
    },
    { key: "bought", header: "Bought", cell: (grant) => <span className="mf-downloads-soft">{day(grant.bought_at)}</span> },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      cell: (grant) => <Actions grant={grant} actions={actions} onRevoke={setRevoking} />,
    },
  ];
  const usedUp = grants.find((grant) => grant.uses_left <= 0 && !grant.revoked && !grant.held && !wasGiven(grant));
  return (
    <>
      {usedUp ? <UsedUp grant={usedUp} actions={actions} /> : null}
      {/* DA2: the table fills its card, as AdminProducts' and AdminOrders' do. */}
      <Card flush>
        <Table
          caption="Who can download what"
          captionHidden
          columns={columns}
          rows={grants}
          rowKey={(grant) => grant.id}
          rowHeader="customer"
          empty={<EmptyState title="Nobody has bought a download yet">Each purchase shows up here with its downloads.</EmptyState>}
        />
      </Card>
      {listed.isFetchNextPageError ? (
        <LoadError what="The older purchases" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
      ) : listed.error ? (
        <LoadError what="The downloads" error={listed.error} onRetry={() => void listed.refetch()} />
      ) : listed.hasNextPage ? (
        <div>
          <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
            Show older purchases
          </Button>
        </div>
      ) : null}
      {revoking ? (
        <Dialog
          title="Revoke this download?"
          onClose={() => {
            setRevoking(null);
          }}
        >
          <p>
            {revoking.customer} won&apos;t be able to download {revoking.file.title} any more, and the links they were sent stop working.
          </p>
          <div className="mf-downloads-dialog-actions">
            <Button
              onClick={() => {
                setRevoking(null);
              }}
            >
              Keep it
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                const grant = revoking;
                setRevoking(null);
                void api.POST(REVOKE, { params: { path: { grant_id: grant.id } } }).then(
                  () => {
                    toast({ tone: "success", text: "Revoked. Their links stop working." });
                    void queryClient.invalidateQueries({ queryKey: ["get", GRANTS] });
                  },
                  () => {
                    toast({ tone: "danger", text: "That didn't go through. Try again." });
                  },
                );
              }}
            >
              Revoke
            </Button>
          </div>
        </Dialog>
      ) : null}
    </>
  );
}

// --- the private files -----------------------------------------------------------------------

function FileRow({ file }: { file: AdminFile }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const where = file.uses.length ? `, ${file.uses.map((use) => use.label.replace(/^Sold as /, "sold as ")).join(", ")}` : "";
  const deletable = !file.uses.length && file.grants === 0;
  return (
    <li className="mf-downloads-file">
      <span className="mf-downloads-who">
        <span className="mf-downloads-name">{file.filename}</span>
        <span className="mf-downloads-sub">
          {file.title}, {size(file.bytes)}
          {where}
        </span>
      </span>
      <span className="mf-downloads-file-end">
        <Pill tone="info">Private</Pill>
        {deletable ? (
          <Button
            size="small"
            onClick={() => {
              void api.DELETE(FILE, { params: { path: { file_id: file.id } } }).then(
                () => {
                  toast({ tone: "success", text: `${file.title} deleted.` });
                  void queryClient.invalidateQueries({ queryKey: ["get", FILES] });
                },
                () => {
                  toast({ tone: "danger", text: "It can't be deleted now. Try again." });
                },
              );
            }}
          >
            Delete
          </Button>
        ) : null}
      </span>
    </li>
  );
}

function Files() {
  // 50 a page, newest first: a page's files stay within what hook 11 looks up at once (Codex on #221).
  const listed = useInfiniteQuery({
    queryKey: ["get", FILES, "pages"],
    initialPageParam: "",
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(FILES, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const files = listed.data?.pages.flatMap((page) => page.items);
  return (
    <Card className="mf-downloads-side">
      <div className="mf-downloads-card-head">
        <h2>Private files</h2>
        <span className="mf-downloads-muted">In the private storage bucket</span>
      </div>
      {listed.error && !listed.isFetchNextPageError ? <LoadError what="The files" error={listed.error} onRetry={() => void listed.refetch()} /> : null}
      {files && !files.length ? <p className="mf-downloads-muted">No files yet. Add one to sell it in the shop.</p> : null}
      {files?.length ? (
        <ul className="mf-downloads-files" aria-label="Private files">
          {files.map((file) => (
            <FileRow key={file.id} file={file} />
          ))}
        </ul>
      ) : null}
      {listed.isFetchNextPageError ? (
        <LoadError what="The next files" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
      ) : listed.hasNextPage ? (
        <div className="mf-downloads-more">
          <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
            Show more files
          </Button>
        </div>
      ) : null}
    </Card>
  );
}

function AddFile({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [sent, setSent] = useState<number | null>(null);
  // Something dropped, and waits to be sent again (decision 0115).
  const [waiting, setWaiting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const cancel = useRef<AbortController | null>(null);
  // The bucket has it: from here it's kept whether anyone stays or not.
  const finishing = file !== null && sent !== null && sent >= file.size;

  const submit = async (event: SyntheticEvent) => {
    event.preventDefault();
    if (!file) {
      setProblem("Choose a file.");
      return;
    }
    setProblem(null);
    const controller = new AbortController();
    const { signal } = controller;
    cancel.current = controller;
    // The tab is held until the bucket has the file: from there it's kept whether anyone stays
    // or not. A cancel lets go at once, though the ticket may still be on its way.
    const hold = tabHold();
    const letGo = () => {
      hold(false);
    };
    signal.addEventListener("abort", letGo, { once: true });
    let upload: string | null = null;
    try {
      hold(true);
      setSent(0);
      const ticket = await api.POST(UPLOADS, {
        body: { filename: file.name, content_type: file.type || "application/octet-stream", size: file.size },
      });
      if (!ticket.data) throw new Error("No ticket.");
      const { id } = ticket.data;
      upload = id;
      await sendFile(ticket.data, file, {
        links: async (numbers) => {
          const { data } = await api.POST(PARTS, { params: { path: { upload_id: id } }, body: { numbers } });
          if (!data) throw new Error("No links.");
          return data.links;
        },
        sent: setSent,
        waiting: setWaiting,
        signal,
        finish: async () => {
          letGo();
          try {
            return await api.POST(FILES, { body: { upload_id: id, title: title.trim() || file.name } });
          } catch (error) {
            // Parts that never came are sent again, unless it was cancelled meanwhile.
            if (ticket.data.parts && error instanceof ApiProblem && error.code === "kernel.upload_missing") hold(!signal.aborted);
            throw error;
          }
        },
      });
      toast({ tone: "success", text: `${title.trim() || file.name} is in the private files.` });
      void queryClient.invalidateQueries({ queryKey: ["get", FILES] });
      // Dismissed while the file was being kept: it's in the list, and the dialog
      // open now is another's to close (CodeRabbit on #221).
      if (!signal.aborted) onClose();
    } catch (error) {
      if (upload) void api.DELETE(UPLOAD, { params: { path: { upload_id: upload } } }).catch(() => undefined);
      if (!(error instanceof DOMException && error.name === "AbortError")) {
        setProblem(error instanceof ApiProblem || error instanceof Error ? error.message : "The upload didn't finish. Try again.");
      }
      setSent(null);
      setWaiting(false);
    } finally {
      signal.removeEventListener("abort", letGo);
      letGo();
    }
  };

  const leave = () => {
    cancel.current?.abort();
    onClose();
  };

  return (
    <Dialog title="Add a file" onClose={leave}>
      <form className="mf-downloads-form" onSubmit={(event) => void submit(event)}>
        <UploadBox
          label={file ? "Choose another file" : "Choose a file"}
          maxBytes={MAX_BYTES}
          disabled={sent !== null}
          hint="It goes straight to the private bucket and is never public."
          onFiles={([chosen]) => {
            if (!chosen) return;
            setFile(chosen);
            setProblem(null);
            if (!title) setTitle(chosen.name.replace(/\.[^.]+$/, ""));
          }}
        >
          {file ? (
            <p className="mf-downloads-chosen">
              {file.name}, {size(file.size)}
            </p>
          ) : null}
          {file && sent !== null ? <UploadBar doing={`Uploading ${file.name}`} bytes={file.size} sent={sent} waiting={waiting} finishing={finishing} /> : null}
        </UploadBox>
        <Field label="Title" hint="What buyers see: Night Drive (video).">
          <Input
            value={title}
            maxLength={200}
            onChange={(event) => {
              setTitle(event.currentTarget.value);
            }}
          />
        </Field>
        {problem ? <p role="alert">{problem}</p> : null}
        <div className="mf-downloads-dialog-actions">
          {/* A phone has no Escape, the only other way out. */}
          <Button onClick={leave}>{finishing ? "Close" : "Cancel"}</Button>
          <Button type="submit" variant="primary" disabled={sent !== null}>
            Add the file
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

// --- the Rules --------------------------------------------------------------------------------

function RulesCard({ rules }: { rules: Rules }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [perPurchase, setPerPurchase] = useState(String(rules.per_purchase));
  const [minutes, setMinutes] = useState(String(rules.link_minutes));
  const [shown, setShown] = useState(rules);
  // A new read (a save's, or another admin's) comes into the card as it stands: a field
  // still showing what was saved takes the new value, and one being typed in keeps its
  // words (CodeRabbit on #221).
  if (rules.version !== shown.version) {
    setShown(rules);
    if (perPurchase === String(shown.per_purchase)) setPerPurchase(String(rules.per_purchase));
    if (minutes === String(shown.link_minutes)) setMinutes(String(rules.link_minutes));
  }

  const save = async (changes: Partial<Omit<Rules, "version">>) => {
    try {
      await api.PUT(RULES, { body: { version: rules.version, changes } });
      toast({ tone: "success", text: "Saved." });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof ApiProblem ? error.detail : "That wasn't saved. Try again." });
    } finally {
      void queryClient.invalidateQueries({ queryKey: ["get", RULES] });
    }
  };
  const number = (text: string, low: number, high: number): number | null => {
    const value = Number(text);
    return Number.isInteger(value) && value >= low && value <= high ? value : null;
  };

  return (
    <Card className="mf-downloads-side">
      <div className="mf-downloads-card-head">
        <h2>Rules</h2>
      </div>
      <div className="mf-downloads-rules">
        <Field label="Downloads per purchase">
          <Input
            type="number"
            min={1}
            max={100}
            value={perPurchase}
            onChange={(event) => {
              setPerPurchase(event.currentTarget.value);
            }}
            onBlur={() => {
              const value = number(perPurchase, 1, 100);
              if (value !== null && value !== rules.per_purchase) void save({ per_purchase: value });
            }}
          />
        </Field>
        <Field label="Each link works for" hint="Minutes, up to 360.">
          <Input
            type="number"
            min={1}
            max={360}
            value={minutes}
            onChange={(event) => {
              setMinutes(event.currentTarget.value);
            }}
            onBlur={() => {
              const value = number(minutes, 1, 360);
              if (value !== null && value !== rules.link_minutes) void save({ link_minutes: value });
            }}
          />
        </Field>
      </div>
      <Switch
        label="Guests get their links by email"
        hint="No account needed to buy a download"
        checked={rules.email_guests}
        onChange={(checked) => void save({ email_guests: checked })}
      />
      <Switch
        label="Members also find them in their account"
        hint="Account, Downloads"
        checked={rules.in_account}
        onChange={(checked) => void save({ in_account: checked })}
      />
    </Card>
  );
}

export default function AdminDownloads() {
  const session = useSession();
  const can = (permission: string) => session.status === "signed-in" && session.can(permission);
  const access = can(MANAGE_ACCESS);
  const files = can(MANAGE_FILES);
  const rules = useApiQuery("get", RULES, {}, { enabled: access });
  const [adding, setAdding] = useState(false);
  // Add a file is for files' holders: someone who loses downloads.file.manage keeps the page
  // through downloads.access.manage, so the dialog closes, and stays closed (CodeRabbit on #242).
  if (adding && !files) setAdding(false);

  return (
    <AdminPage
      page="Downloads"
      title="Downloads"
      lead="Who can download what they bought, and how many times. Files are never public: each download makes a fresh link that works for a short time."
      actions={
        files ? (
          <Button
            variant="primary"
            icon="upload"
            onClick={() => {
              setAdding(true);
            }}
          >
            Add a file
          </Button>
        ) : null
      }
    >
      <div className="mf-downloads-page">
        {access ? <Purchases perPurchase={rules.data?.per_purchase ?? 5} /> : null}
        <div className="mf-downloads-two">
          {files ? <Files /> : null}
          {access && rules.data ? <RulesCard rules={rules.data} /> : null}
        </div>
      </div>
      {adding && files ? (
        <AddFile
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
