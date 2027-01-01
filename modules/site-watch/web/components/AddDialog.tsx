// One more site to watch: its address is all it takes. What it opens there is picked by the
// first look, and can be changed on the site's own page.
import { useRef, useState, type SubmitEvent } from "react";

import { ApiProblem, Button, Dialog, Field, Input, failureWords } from "@/kernel";

import { SITES, api } from "../api";

export function AddDialog({ onAdded, onClose }: { onAdded: (id: string) => void; onClose: () => void }) {
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [refused, setRefused] = useState("");
  const box = useRef<HTMLInputElement>(null);

  const add = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    setRefused("");
    if (!address.trim()) {
      setRefused("Type the site's address.");
      box.current?.focus();
      return;
    }
    setBusy(true);
    try {
      const { data } = await api.POST(SITES, { body: { address } });
      if (data) onAdded(data.id);
    } catch (error) {
      setRefused((error instanceof ApiProblem && error.errors["body.address"]?.join(" ")) || failureWords(error));
      setBusy(false);
      box.current?.focus();
    }
  };
  return (
    <Dialog title="Watch a site" onClose={onClose}>
      <form className="mf-site-watch-stack" noValidate onSubmit={(event) => void add(event)}>
        <Field label="Its address" hint="Like example.com." error={refused}>
          <Input
            ref={box}
            value={address}
            maxLength={2000}
            inputMode="url"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            onChange={(event) => {
              setAddress(event.target.value);
            }}
          />
        </Field>
        <p className="mf-site-watch-quiet">
          It opens the home page and a few more the site lists, and watches the certificate and the domain. On a MechFrame site it also tries the forms and the checkout, with nothing kept and nothing
          charged.
        </p>
        <div className="mf-dialog-actions">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy}>
            Watch it
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
