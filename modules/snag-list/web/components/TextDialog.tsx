// Everything to fix as words, to hand to whoever fixes it: a person, or an agent.
import { useRef } from "react";

import { Button, Dialog, Field, LoadError, TextArea, useToast } from "@/kernel";

import { TEXT, count, plural, useApiQuery } from "../api";

export function TextDialog({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const box = useRef<HTMLTextAreaElement>(null);
  const read = useApiQuery("get", TEXT, {}, { gcTime: 0 });
  const found = read.data;

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast({ tone: "success", text: "It's copied." });
    } catch {
      box.current?.focus();
      box.current?.select();
      toast({ tone: "danger", text: "Your browser didn't copy it. It's selected: copy it yourself." });
    }
  };
  return (
    <Dialog title="What's to fix, as text" wide onClose={onClose}>
      {read.error && !found ? (
        <LoadError inline what="The text" error={read.error} onRetry={() => void read.refetch()} />
      ) : !found ? (
        <p className="mf-snag-quiet">Loading…</p>
      ) : found.count === 0 ? (
        <p className="mf-dialog-lead">There&apos;s nothing to fix.</p>
      ) : (
        <div className="mf-snag-stack">
          <p className="mf-dialog-lead">Paste it to whoever fixes the site, a person or an AI agent. Each says its page, its spot and the screen.</p>
          <Field label={found.count < found.total ? `The first ${count(found.count)} of ${plural(found.total, "thing")}` : plural(found.total, "thing")}>
            <TextArea ref={box} className="mf-snag-text" readOnly rows={14} value={found.text} />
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
