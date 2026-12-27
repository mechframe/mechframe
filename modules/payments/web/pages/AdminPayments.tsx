// Marketplace › Payments (`dev plans/contracts/marketplace.md` §2 A, §8 1 and 4), drawn
// to VM Website's AdminPayments board: a banner while the Marketplace can't take
// payments, the five steps before it opens, the provider, and the money settings.
// "Connect Stripe" opens a dialog for a restricted key and the webhook's signing
// secret, listing the key's permissions; the key is checked with Stripe before it's
// kept and needs a recent sign-in (the kernel's client asks for it). Payments never
// answers a key: the page shows its last four characters and its mode.
import { useRef, useState, type SubmitEvent } from "react";
import { useSearchParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Attention,
  Button,
  Card,
  Dialog,
  Field,
  Icon,
  Input,
  LinkButton,
  LoadError,
  Pill,
  Select,
  Switch,
  TextArea,
  TimeAgo,
  failureWords,
  useToast,
} from "@/kernel";

import {
  CURRENCIES,
  KEY_PERMISSIONS,
  PAGE,
  api,
  doneWords,
  stepWords,
  useApiQuery,
  type NoticesChecked,
  type PaymentsPage,
  type Step,
} from "../api";
import "../payments.css";

type Errors = Record<string, string[]>;

/** The person closed the step-up dialog: nothing to say. */
function closedStepUp(error: unknown): boolean {
  return error instanceof ApiProblem && error.code === "auth.step_up_required";
}

function fieldErrors(error: unknown): Errors | null {
  if (!(error instanceof ApiProblem)) return null;
  if (error.code === "payments.key_refused") return { secret_key: [error.detail] };
  if (error.code === "kernel.invalid_request" || error.code === "payments.not_ready") return error.errors;
  return null;
}

function Banner({ page }: { page: PaymentsPage }) {
  const connect = { label: "Connect Stripe", to: "/admin/payments?connect" };
  if (page.unreadable) {
    return (
      <Attention
        tone="danger"
        what="The kept Stripe key can't be read"
        why="The site's encryption keys changed, so checkout is switched off. Connect Stripe again."
        action={connect}
      />
    );
  }
  if (!page.connected) {
    return (
      <Attention
        tone="danger"
        what="The Marketplace can't take payments yet"
        why={`Stripe isn't connected, so checkout is switched off and the Marketplace shows "Opening soon".`}
        action={connect}
      />
    );
  }
  if (!page.open) {
    return (
      <Attention
        tone="info"
        what="The Marketplace isn't open yet"
        why={
          page.mode === "live"
            ? `It shows "Opening soon", and only you can check out. Your Stripe key is live, so an order charges a real card. Open it once every step is done.`
            : `It shows "Opening soon", and only you can check out: a test order. Open it once every step is done.`
        }
      />
    );
  }
  if (page.mode === "test") {
    return (
      <Attention
        tone="warning"
        what="The Marketplace is taking test payments"
        why="Its Stripe key is a test key, so no real money moves. Connect your live key when you're ready."
      />
    );
  }
  return null;
}

/** A dialog's dismissal while its request is out: it stays, so the answer can't
 * close a dialog opened after it (CodeRabbit on #211). */
const stay = () => undefined;

function ConnectDialog({ page, onClose, onDone }: { page: PaymentsPage; onClose: () => void; onDone: (next: PaymentsPage) => void }) {
  const toast = useToast();
  const [key, setKey] = useState("");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const submit = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    try {
      const { data } = await api.PUT("/api/payments/admin/payments/stripe", {
        body: { secret_key: key.trim(), webhook_secret: secret.trim() },
      });
      if (data) onDone(data);
      toast({ tone: "success", text: `Stripe is connected in ${data?.mode === "live" ? "live" : "test"} mode.` });
      onClose();
    } catch (error) {
      const found = fieldErrors(error);
      if (found) setErrors(found);
      else if (!closedStepUp(error)) toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title={page.connected ? "Replace the Stripe key" : "Connect Stripe"} onClose={busy ? stay : onClose} wide>
      <form className="mf-payments-form" onSubmit={(event) => void submit(event)}>
        <ol className="mf-payments-how">
          <li>
            In Stripe, under Developers › API keys, create a restricted key with these permissions, and copy it here.
            <ul className="mf-payments-permissions" aria-label="The key's permissions">
              {KEY_PERMISSIONS.map(([what, level]) => (
                <li key={what}>
                  <span>{what}</span>
                  <span className="mf-payments-quiet">{level}</span>
                </li>
              ))}
            </ul>
          </li>
          <li>
            Under Developers › Webhooks, add an endpoint. Choose <strong>Snapshot</strong>, not Thin: Stripe recommends Thin, but this site
            can't read it, so no order would show as paid. Give it the address{" "}
            <code className="mf-payments-code">{page.webhook_url}</code> and the events{" "}
            {page.events.map((name, index) => (
              <span key={name}>
                {index === 0 ? "" : index === page.events.length - 1 ? " and " : ", "}
                <code className="mf-payments-code">{name}</code>
              </span>
            ))}
            , then copy its signing secret here.
          </li>
        </ol>
        <Field label="Restricted key" hint="Starts rk_test_ or rk_live_. It's kept sealed and never shown again." error={errors.secret_key}>
          <Input
            type="password"
            autoComplete="off"
            spellCheck={false}
            required
            maxLength={260}
            value={key}
            onChange={(event) => {
              setKey(event.target.value);
            }}
          />
        </Field>
        <Field label="Signing secret" hint="Starts whsec_, from the webhook endpoint." error={errors.webhook_secret}>
          <Input
            type="password"
            autoComplete="off"
            spellCheck={false}
            required
            maxLength={260}
            value={secret}
            onChange={(event) => {
              setSecret(event.target.value);
            }}
          />
        </Field>
        <p className="mf-payments-quiet">Changing where payouts go asks you to sign in again first.</p>
        <div className="mf-payments-actions">
          <Button disabled={busy} onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={busy || !key.trim() || !secret.trim()}>
            {busy ? "Checking with Stripe…" : "Connect Stripe"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

type DetailsProps = {
  page: PaymentsPage;
  onClose: () => void;
  onDone: (next: PaymentsPage) => void;
  /** Someone else saved meanwhile: the page is read again, for its version. True once it is. */
  onConflict: () => Promise<boolean>;
};

function DetailsDialog({ page, onClose, onDone, onConflict }: DetailsProps) {
  const toast = useToast();
  const [name, setName] = useState(page.seller_name);
  const [address, setAddress] = useState(page.seller_address);
  const [policies, setPolicies] = useState(page.policies_url);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  // After a conflict, Save waits until the page is read again: saved at the
  // old version, it would only meet the conflict again (CodeRabbit on #211).
  const [stale, setStale] = useState(false);

  const readAgain = async () => {
    setStale(true);
    const fresh = await onConflict();
    setStale(!fresh);
    return fresh;
  };

  // Reading again saves nothing, so it's a plain button the form's checks never hold.
  const tryAgain = async () => {
    setBusy(true);
    if (!(await readAgain())) toast({ tone: "danger", text: "The settings still couldn't be read again. Try again in a moment." });
    setBusy(false);
  };

  const submit = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (stale) {
      await tryAgain();
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      const { data } = await api.PUT("/api/payments/admin/payments/settings", {
        body: {
          version: page.version,
          changes: { seller_name: name.trim(), seller_address: address.trim(), policies_url: policies.trim() },
        },
      });
      if (data) onDone(data);
      toast({ tone: "success", text: "Your business details are saved." });
      onClose();
    } catch (error) {
      const found = fieldErrors(error);
      if (found) setErrors(found);
      else if (error instanceof ApiProblem && error.code === "kernel.settings_conflict") {
        // What was typed stays: saved again, it goes at the version just read.
        const fresh = await readAgain();
        toast({
          tone: "danger",
          text: fresh
            ? "Someone else changed these settings meanwhile. Save again to keep yours."
            : "Someone else changed these settings meanwhile, and they couldn't be read again. Read them again before you save.",
        });
      } else toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title="Your business details" onClose={busy ? stay : onClose}>
      <form className="mf-payments-form" onSubmit={(event) => void submit(event)}>
        <Field label="Business name" hint="On receipts and Stripe's page: who's selling." error={errors.seller_name}>
          <Input
            required
            maxLength={200}
            value={name}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </Field>
        <Field label="Business address" hint="On receipts." error={errors.seller_address}>
          <TextArea
            required
            rows={3}
            maxLength={400}
            value={address}
            onChange={(event) => {
              setAddress(event.target.value);
            }}
          />
        </Field>
        <Field
          label="Shipping, returns and refunds"
          hint="A page of this site (/policies) or an address starting https://, shown on Stripe's page."
          error={errors.policies_url}
        >
          <Input
            maxLength={500}
            value={policies}
            onChange={(event) => {
              setPolicies(event.target.value);
            }}
          />
        </Field>
        <div className="mf-payments-actions">
          <Button disabled={busy} onClick={onClose}>
            Cancel
          </Button>
          {stale ? (
            <Button variant="primary" disabled={busy} onClick={() => void tryAgain()}>
              {busy ? "Reading the settings again…" : "Read the settings again"}
            </Button>
          ) : (
            <Button type="submit" variant="primary" disabled={busy || !name.trim() || !address.trim()}>
              {busy ? "Saving…" : "Save the details"}
            </Button>
          )}
        </div>
      </form>
    </Dialog>
  );
}

function DisconnectDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const disconnect = async () => {
    setBusy(true);
    try {
      await api.DELETE("/api/payments/admin/payments/stripe");
      onDone();
      toast({ tone: "success", text: "Stripe is disconnected. Checkout is switched off." });
      onClose();
    } catch (error) {
      if (!closedStepUp(error)) toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title="Disconnect Stripe?" onClose={busy ? stay : onClose}>
      <p>The key and the signing secret are forgotten, and nobody can check out until Stripe is connected again.</p>
      <div className="mf-payments-actions">
        <Button disabled={busy} onClick={onClose}>
          Keep it
        </Button>
        <Button variant="strong" disabled={busy} onClick={() => void disconnect()}>
          {busy ? "Disconnecting…" : "Disconnect"}
        </Button>
      </div>
    </Dialog>
  );
}

type StepsProps = {
  page: PaymentsPage;
  busy: boolean;
  checked: NoticesChecked | null;
  onConnect: () => void;
  onCheck: () => void;
  onDetails: () => void;
  onOpen: (open: boolean) => void;
};

function StepAction({ step, page, busy, onConnect, onCheck, onDetails, onOpen }: StepsProps & { step: Step }) {
  const ready = page.steps.filter((each) => each.key !== "open").every((each) => each.done);
  switch (step.key) {
    case "connect":
      return step.done ? <Pill tone="success">Done</Pill> : <Button variant="primary" onClick={onConnect}>Connect Stripe</Button>;
    case "test_order":
      return step.done ? (
        <Pill tone="success">Done</Pill>
      ) : (
        <LinkButton to="/" reloadDocument>
          {page.mode === "live" ? "Place a real order" : "Run a test order"}
        </LinkButton>
      );
    case "notices":
      return (
        <Button disabled={busy || !page.connected} onClick={onCheck}>
          {busy ? "Checking…" : "Check"}
        </Button>
      );
    case "details":
      return <Button onClick={onDetails}>{step.done ? "Edit details" : "Add details"}</Button>;
    case "open":
      return page.open ? (
        <Button disabled={busy} onClick={() => { onOpen(false); }}>
          Close it
        </Button>
      ) : (
        // PY3: primary only once it's the next step; till then outlined, so the page's one primary is the next step's.
        <Button variant={ready ? "primary" : "secondary"} disabled={busy || !ready} onClick={() => { onOpen(true); }}>
          Open it
        </Button>
      );
  }
}

function Steps(props: StepsProps) {
  const { page, checked } = props;
  const done = page.steps.filter((step) => step.done).length;
  return (
    <Card title="Before the shop opens" actions={<span className="mf-payments-quiet">{doneWords(page.steps)}</span>}>
      <div
        className="mf-payments-progress"
        role="progressbar"
        aria-label="Steps done"
        aria-valuemin={0}
        aria-valuemax={page.steps.length}
        aria-valuenow={done}
      >
        <span style={{ inlineSize: `${String((done / page.steps.length) * 100)}%` }} />
      </div>
      <ol className="mf-payments-steps">
        {page.steps.map((step, index) => {
          const words = stepWords(step.key, page.mode);
          return (
            <li key={step.key} className={step.done ? "mf-payments-step is-done" : "mf-payments-step"}>
              <span className="mf-payments-step-mark" aria-hidden="true">
                {step.done ? <Icon name="check" size={14} /> : index + 1}
              </span>
              <span className="mf-payments-step-words">
                <span className="mf-payments-step-title">
                  {words.title}
                  {step.done ? <span className="mf-visually-hidden"> (done)</span> : null}
                </span>
                <span className="mf-payments-quiet">{words.why}</span>
                {step.key === "notices" && checked ? (
                  <span className="mf-payments-checked" role="status">
                    {checked.ok
                      ? "Stripe sends this site every notice it needs."
                      : `${checked.problem ?? ""} The address: ${checked.webhook_url}.`}
                  </span>
                ) : null}
                {step.key === "open" && !page.open && !page.steps.slice(0, 4).every((each) => each.done) ? (
                  <span className="mf-payments-quiet">Finish the steps above first.</span>
                ) : null}
              </span>
              <span className="mf-payments-step-action">
                <StepAction {...props} step={step} />
              </span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function Providers({ page, onConnect, onDisconnect }: { page: PaymentsPage; onConnect: () => void; onDisconnect: () => void }) {
  return (
    <Card title="Providers">
      <ul className="mf-payments-rows">
        <li>
          <span className="mf-payments-row-words">
            <span className="mf-payments-row-name">Stripe</span>
            <span className="mf-payments-quiet">Cards, Apple Pay and Google Pay, on Stripe's own page</span>
            {page.connected ? (
              <span className="mf-payments-quiet">
                Key ending {page.key_hint}
                {page.last_event ? (
                  <>
                    {" · last notice "}
                    <TimeAgo at={page.last_event.received_at} />
                  </>
                ) : (
                  " · no notice yet"
                )}
              </span>
            ) : null}
          </span>
          {page.connected ? (
            page.mode === "live" ? <Pill tone="success">Live</Pill> : <Pill tone="warning">Test mode</Pill>
          ) : (
            <Pill tone="danger">Not connected</Pill>
          )}
        </li>
        {page.connected ? (
          <li className="mf-payments-row-actions">
            <Button size="small" onClick={onConnect}>
              Replace the key
            </Button>
            <Button size="small" onClick={onDisconnect}>
              Disconnect
            </Button>
          </li>
        ) : null}
        <li>
          <span className="mf-payments-row-words">
            <span className="mf-payments-row-name">PayPal</span>
            <span className="mf-payments-quiet">Comes after Stripe</span>
          </span>
          <Pill>Later</Pill>
        </li>
      </ul>
    </Card>
  );
}

function Money({ page, busy, onSave }: { page: PaymentsPage; busy: boolean; onSave: (changes: Record<string, unknown>) => void }) {
  return (
    <Card title="Money settings">
      <div className="mf-payments-form">
        <Field label="Currency" hint={page.currency_fixed ? "Fixed once a checkout has been made in it." : undefined}>
          <Select
            value={page.currency}
            disabled={busy || page.currency_fixed}
            onChange={(event) => {
              onSave({ currency: event.target.value });
            }}
          >
            {Object.entries(CURRENCIES).map(([code, name]) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
            {page.currency in CURRENCIES ? null : <option value={page.currency}>{page.currency.toUpperCase()}</option>}
          </Select>
        </Field>
        <Switch
          label="Sales tax"
          hint="Stripe Tax works it out at checkout. Turn Stripe Tax on in Stripe first."
          checked={page.collect_tax}
          disabled={busy}
          onChange={(checked) => {
            onSave({ collect_tax: checked });
          }}
        />
      </div>
      <p className="mf-payments-quiet mf-payments-foot">Changing where payouts go asks you to sign in again first.</p>
    </Card>
  );
}

export default function AdminPayments() {
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const read = useApiQuery("get", PAGE);
  const [dialog, setDialog] = useState<"connect" | "details" | "disconnect" | null>(null);
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState<NoticesChecked | null>(null);
  const [shown, setShown] = useState<PaymentsPage | null>(null);
  const page = shown ?? read.data ?? null;
  const asked = params.has("connect");
  const latestRef = useRef(0);

  // A save's answer stays shown until a read after it succeeds: a read that
  // fails, or an older one that ends later, leaves it (CodeRabbit on #211).
  // True when this read succeeded.
  const reread = async (next?: PaymentsPage) => {
    latestRef.current += 1;
    const mine = latestRef.current;
    if (next) setShown(next);
    const result = await read.refetch();
    if (mine === latestRef.current && result.isSuccess) setShown(null);
    return result.isSuccess;
  };
  const refresh = (next?: PaymentsPage) => {
    void reread(next);
  };

  const close = () => {
    setDialog(null);
    if (asked) setParams({}, { replace: true });
  };

  const save = async (changes: Record<string, unknown>, done: string) => {
    if (!page) return;
    setBusy(true);
    try {
      const { data } = await api.PUT("/api/payments/admin/payments/settings", { body: { version: page.version, changes } });
      refresh(data);
      toast({ tone: "success", text: done });
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "kernel.settings_conflict") {
        // Said only once the page holds theirs; the controls wait until then.
        const fresh = await reread();
        toast({
          tone: "danger",
          text: fresh
            ? "Someone else changed these settings meanwhile. The page shows theirs now."
            : "Someone else changed these settings meanwhile, and the page couldn't read them. Reload it before you save again.",
        });
      } else {
        toast({ tone: "danger", text: failureWords(error) });
      }
    } finally {
      setBusy(false);
    }
  };

  const check = async () => {
    setBusy(true);
    try {
      const { data } = await api.POST("/api/payments/admin/payments/check");
      setChecked(data ?? null);
      refresh();
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <AdminPage page="Payments" title="Payments" lead="How the Marketplace gets paid. The site opens the shop once every step here is done.">
      {read.isError && !page ? (
        <LoadError what="Payments" error={read.error} onRetry={() => void read.refetch()} />
      ) : !page ? (
        <p className="mf-payments-quiet">Loading…</p>
      ) : (
        <div className="mf-payments">
          <Banner page={page} />
          <div className="mf-payments-grid">
            <Steps
              page={page}
              busy={busy}
              checked={checked}
              onConnect={() => {
                setDialog("connect");
              }}
              onCheck={() => void check()}
              onDetails={() => {
                setDialog("details");
              }}
              onOpen={(open) =>
                void save({ open }, open ? "The Marketplace is open." : "The Marketplace is closed: it shows \"Opening soon\".")
              }
            />
            <div className="mf-payments-side">
              <Providers
                page={page}
                onConnect={() => {
                  setDialog("connect");
                }}
                onDisconnect={() => {
                  setDialog("disconnect");
                }}
              />
              <Money page={page} busy={busy} onSave={(changes) => void save(changes, "Saved.")} />
            </div>
          </div>
          {dialog === "connect" || (asked && dialog === null) ? <ConnectDialog page={page} onClose={close} onDone={refresh} /> : null}
          {dialog === "details" ? (
            <DetailsDialog
              page={page}
              onClose={close}
              onDone={refresh}
              onConflict={() => reread()}
            />
          ) : null}
          {dialog === "disconnect" ? (
            <DisconnectDialog
              onClose={close}
              onDone={() => {
                setChecked(null);
                refresh();
              }}
            />
          ) : null}
        </div>
      )}
    </AdminPage>
  );
}
