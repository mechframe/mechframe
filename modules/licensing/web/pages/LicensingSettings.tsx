// The Settings section "Beat licenses" (`admin.settings.section`): the credit every
// agreement prints. The Site tab's one Save sends it.
import { Field, Input, LoadError, useSettings } from "@/kernel";

import "../licensing.css";

const MAX_CREDIT = 200;

export default function LicensingSettings() {
  const form = useSettings("licensing");
  // Never an empty editor in place of what's saved.
  if (form.read === "failed") return <LoadError what="The beat licenses' settings" error={form.problem} onRetry={form.retry} inline />;
  if (form.read === "loading") return <p className="mf-licensing-hint">Loading…</p>;
  return (
    <Field label="Credit line" hint="How each agreement says a beat is credited. Blank: Produced by, then its makers." error={form.errors.credit_line}>
      <Input
        value={typeof form.values.credit_line === "string" ? form.values.credit_line : ""}
        maxLength={MAX_CREDIT}
        onChange={(event) => {
          form.set("credit_line", event.target.value);
        }}
      />
    </Field>
  );
}
