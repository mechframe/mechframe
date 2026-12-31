// The Settings section "Review requests" (`admin.settings.section`;
// `dev plans/contracts/review-requests.md` §2): where a review is written, the
// email's words and postal address, and when it goes. The switch isn't here: it's on
// the Review requests page, for whoever may use it (`OWN_ROUTE`). The Site tab's one
// Save sends the section; when someone else saved one of these meanwhile, which to
// keep is asked here.
import { useState } from "react";

import { Field, Input, LoadError, SaveConflict, Select, Switch, TextArea, failureWords, useSettings, useToast } from "@/kernel";

import { hours } from "../api";
import "../review-requests.css";

const LABELS = {
  google_link: "Your Google review link",
  other_link: "Link to one other place",
  other_name: "What to call that place",
  subject: "The email's subject",
  message: "The email's words",
  postal_address: "Your postal address",
  wait_days: "Days to wait after the work",
  send_hour: "Time of day",
  remind: "Send one reminder",
  remind_days: "Days until the reminder",
  per_day: "Most emails a day",
};

const text = (value: unknown): string => (typeof value === "string" ? value : "");

type WholeProps = { value: unknown; otherwise: number; min: number; max: number; onChange: (value: number) => void };

/** A whole number. The field keeps what's typed, empty included; only a number becomes the setting. */
function Whole({ value, otherwise, min, max, onChange }: WholeProps) {
  const [typed, setTyped] = useState<string | null>(null);
  return (
    <Input
      type="number"
      inputMode="numeric"
      min={min}
      max={max}
      value={typed ?? String(typeof value === "number" ? value : otherwise)}
      onChange={(event) => {
        const words = event.target.value;
        setTyped(words);
        if (/^\d+$/.test(words)) onChange(Number.parseInt(words, 10));
      }}
      onBlur={() => {
        setTyped(null);
      }}
    />
  );
}

export default function ReviewSettings() {
  const form = useSettings("review-requests");
  const toast = useToast();
  if (form.read === "failed") return <LoadError what="The review requests' settings" error={form.problem} onRetry={form.retry} inline />;
  if (form.read === "loading") return <p className="mf-reviews-quiet">Loading…</p>;
  const { values, errors } = form;
  const remind = values.remind === true;
  return (
    <div className="mf-reviews-settings">
      {form.conflict ? (
        <SaveConflict
          conflict={form.conflict}
          labels={LABELS}
          saving={form.saving}
          onResolve={(choices) => {
            void form.resolve(choices).then((outcome) => {
              if (outcome.status === "refused") toast({ tone: "danger", text: outcome.problem instanceof Error ? failureWords(outcome.problem) : "That didn't go through. Try again." });
              else if (outcome.status !== "conflict") toast({ tone: "success", text: "Settings saved." });
            });
          }}
          onCancel={form.dropConflict}
        />
      ) : null}
      <p className="mf-reviews-quiet">Everyone gets the same words and the same link. Google doesn&rsquo;t allow giving anything for a review, or asking only the happy customers, and asking only the happy ones can break US law too.</p>
      <Field
        label={LABELS.google_link}
        hint="Sign in to Google with your business's account and search for your business. Choose Read reviews, then Get more reviews, and copy the link."
        error={errors.google_link}
      >
        <Input
          type="url"
          maxLength={500}
          placeholder="https://g.page/r/…/review"
          value={text(values.google_link)}
          onChange={(event) => {
            form.set("google_link", event.target.value);
          }}
        />
      </Field>
      <Field label={LABELS.other_link} hint="Optional: Facebook, Angi, or anywhere else people look you up. Not Yelp, which marks a business down for asking." error={errors.other_link}>
        <Input
          type="url"
          maxLength={500}
          value={text(values.other_link)}
          onChange={(event) => {
            form.set("other_link", event.target.value);
          }}
        />
      </Field>
      <Field label={LABELS.other_name} hint="Its button says “Review us on” and this name." error={errors.other_name}>
        <Input
          maxLength={40}
          value={text(values.other_name)}
          onChange={(event) => {
            form.set("other_name", event.target.value);
          }}
        />
      </Field>
      <Field label={LABELS.subject} hint="${name} is the customer's name, and ${site_name} is your site's." error={errors.subject}>
        <Input
          maxLength={120}
          value={text(values.subject)}
          onChange={(event) => {
            form.set("subject", event.target.value);
          }}
        />
      </Field>
      <Field label={LABELS.message} hint="The buttons, what the work was, your address and a way to stop go under it. Leave an empty line between paragraphs." error={errors.message}>
        <TextArea
          rows={7}
          maxLength={2000}
          value={text(values.message)}
          onChange={(event) => {
            form.set("message", event.target.value);
          }}
        />
      </Field>
      <Field label={LABELS.postal_address} hint="US law puts one in an email like this. A P.O. box will do. Nothing sends until it's set." error={errors.postal_address}>
        <TextArea
          rows={3}
          maxLength={300}
          value={text(values.postal_address)}
          onChange={(event) => {
            form.set("postal_address", event.target.value);
          }}
        />
      </Field>
      <Field label={LABELS.wait_days} hint="0 to 60. Give them time to live with it, and not so long they forget." error={errors.wait_days}>
        <Whole
          value={values.wait_days}
          otherwise={3}
          min={0}
          max={60}
          onChange={(value) => {
            form.set("wait_days", value);
          }}
        />
      </Field>
      <Field label={LABELS.send_hour} hint="The hour the day's emails start going, by your own clock. They're out within 8 hours, so pick a morning." error={errors.send_hour}>
        <Select
          value={String(typeof values.send_hour === "number" ? values.send_hour : 15)}
          onChange={(event) => {
            form.set("send_hour", Number.parseInt(event.target.value, 10));
          }}
        >
          {hours().map(({ utc, label }) => (
            <option key={utc} value={String(utc)}>
              {label}
            </option>
          ))}
        </Select>
      </Field>
      <Switch
        label={LABELS.remind}
        hint="To someone who hasn't stopped the emails, and who you haven't marked as reviewed. Never more than one."
        checked={remind}
        onChange={(on) => {
          form.set("remind", on);
        }}
      />
      {/* Shown with reminders off too while its number isn't one the site takes, or nobody could see what to put right. */}
      {remind || errors.remind_days ? (
        <Field label={LABELS.remind_days} hint="3 to 30, counted from the email." error={errors.remind_days}>
          <Whole
            value={values.remind_days}
            otherwise={7}
            min={3}
            max={30}
            onChange={(value) => {
              form.set("remind_days", value);
            }}
          />
        </Field>
      ) : null}
      <Field label={LABELS.per_day} hint="1 to 500. The rest wait for the next day." error={errors.per_day}>
        <Whole
          value={values.per_day}
          otherwise={50}
          min={1}
          max={500}
          onChange={(value) => {
            form.set("per_day", value);
          }}
        />
      </Field>
    </div>
  );
}
