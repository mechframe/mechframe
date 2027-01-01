// The open errors as words, to hand to whoever fixes them: a person, or an agent.
import { useRef } from "react";

import { Button, Dialog, Field, LoadError, TextArea, useToast } from "@/kernel";

import { TEXT, count, plural, useApiQuery } from "../api";
import { NOT_COPIED, copied } from "../copy";

export function TextDialog({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const box = useRef<HTMLTextAreaElement>(null);
  const read = useApiQuery("get", TEXT, {}, { gcTime: 0 });
  const found = read.data;

  const copy = async (text: string) => {
    if (await copied(text)) {
      toast({ tone: "success", text: "It's copied." });
      return;
    }
    box.current?.focus();
    box.current?.select();
    toast({ tone: "danger", text: NOT_COPIED });
  };
  return (
    <Dialog title="The open errors, as text" wide onClose={onClose}>
      {read.error && !found ? (
        <LoadError inline what="The text" error={read.error} onRetry={() => void read.refetch()} />
      ) : !found ? (
        <p className="mf-error-desk-quiet">Loading…</p>
      ) : found.count === 0 ? (
        <p className="mf-dialog-lead">There are no open errors.</p>
      ) : (
        <div className="mf-error-desk-stack">
          <p className="mf-dialog-lead">Paste it to whoever fixes the site, a person or an AI agent. Each says its page, its browser and where it is in the code.</p>
          <Field label={found.count < found.total ? `The last ${count(found.count)} of ${plural(found.total, "error")}` : plural(found.total, "error")}>
            <TextArea ref={box} className="mf-error-desk-text" readOnly rows={14} value={found.text} />
          </Field>
        </div>
      )}
      <div className="mf-dialog-actions">
        <Button onClick={onClose}>Close</Button>
        {found && found.count > 0 ? (
          <Button variant="primary" onClick={() => void copy(found.text)}>
            Copy it
          </Button>
        ) : null}
      </div>
    </Dialog>
  );
}
