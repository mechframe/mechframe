// The Settings section "Beat licenses" (`admin.settings.section`): the credit every
// agreement prints. The Site tab's one Save sends it; when someone else saved it
// meanwhile, the question of which to keep is asked here.
import { Field, Input, LoadError, SaveConflict, failureWords, useSettings, useToast } from "@/kernel";

import "../licensing.css";

const MAX_CREDIT = 200;
const LABELS = { credit_line: "Credit line" };

export default function LicensingSettings() {
  const form = useSettings("licensing");
  const toast = useToast();
  // Never an empty editor in place of what's saved.
  if (form.read === "failed") return <LoadError what="The beat licenses' settings" error={form.problem} onRetry={form.retry} inline />;
  if (form.read === "loading") return <p className="mf-licensing-hint">Loading…</p>;
  return (
    <>
      <Field label={LABELS.credit_line} hint="How each agreement says a beat is credited. Blank: Produced by, then its makers." error={form.errors.credit_line}>
        <Input
          value={typeof form.values.credit_line === "string" ? form.values.credit_line : ""}
          maxLength={MAX_CREDIT}
          onChange={(event) => {
            form.set("credit_line", event.target.value);
          }}
        />
      </Field>
      {form.conflict ? (
        <SaveConflict
          conflict={form.conflict}
          labels={LABELS}
          saving={form.saving}
          onResolve={(choices) => {
            void form.resolve(choices).then((outcome) => {
              if (outcome.status === "refused") toast({ tone: "danger", text: outcome.problem instanceof Error ? failureWords(outcome.problem) : "That didn't go through. Try again." });
              else if (outcome.status !== "conflict") toast({ tone: "success", text: "The credit line is saved." });
            });
          }}
          onCancel={form.dropConflict}
        />
      ) : null}
    </>
  );
}
