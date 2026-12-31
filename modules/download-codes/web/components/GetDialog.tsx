// The codes, out of the site: cards to print at home, the list for a print shop, and for a
// code everyone shares, the code itself with its QR code.
import { useRef, useState } from "react";

import { Button, Dialog, QrCode, failureWords, useToast } from "@/kernel";

import { CARDS, LIST, api, contentOf, many, save, type BatchView } from "../api";

/** The QR code as a file that prints at any size: black on white, whatever the theme. */
export function pictureOf(svg: SVGSVGElement): string {
  const copy = svg.cloneNode(true) as SVGSVGElement;
  for (const name of ["class", "role", "aria-label", "width", "height"]) copy.removeAttribute(name);
  copy.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copy.querySelector("path")?.setAttribute("fill", "black");
  const ground = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  for (const [name, value] of [
    ["width", "100%"],
    ["height", "100%"],
    ["fill", "white"],
  ] as const)
    ground.setAttribute(name, value);
  copy.prepend(ground);
  return new XMLSerializer().serializeToString(copy);
}

function Everyones({ code, link }: { code: string; link: string }) {
  const toast = useToast();
  const drawn = useRef<HTMLDivElement>(null);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      toast({ tone: "success", text: "The link is copied." });
    } catch {
      toast({ tone: "danger", text: "Your browser didn't copy it. Select the link and copy it." });
    }
  };
  const saveQr = () => {
    const svg = drawn.current?.querySelector("svg");
    if (svg) save(new Blob([pictureOf(svg)], { type: "image/svg+xml" }), `${code}.svg`);
  };
  return (
    <div className="mf-codes-shared">
      <div ref={drawn} className="mf-codes-qr">
        <QrCode value={link} label={`A QR code for ${code}`} size={176} />
      </div>
      <div className="mf-codes-form">
        <p className="mf-codes-code">{code}</p>
        <p className="mf-codes-quiet">{link}</p>
        <div className="mf-codes-buttons">
          <Button onClick={() => void copy()}>Copy the link</Button>
          <Button onClick={saveQr}>Save the QR code</Button>
        </div>
      </div>
    </div>
  );
}

export function GetDialog({ batch, onClose }: { batch: BatchView; onClose: () => void }) {
  const [making, setMaking] = useState<typeof CARDS | typeof LIST | null>(null);
  const [problem, setProblem] = useState("");
  const get = async (what: typeof CARDS | typeof LIST) => {
    setMaking(what);
    setProblem("");
    try {
      const { data } = await api.POST(what, { params: { path: { batch_id: batch.id } } });
      if (data) save(contentOf(data), data.filename);
    } catch (error) {
      setProblem(failureWords(error));
    } finally {
      setMaking(null);
    }
  };
  return (
    <Dialog title="Get the codes" onClose={onClose}>
      <div className="mf-codes-form">
        <p className="mf-codes-name">{batch.name}</p>
        {batch.code && batch.link ? <Everyones code={batch.code} link={batch.link} /> : <p>{many(batch.count, "code")}, and each opens for one person.</p>}
        <ul className="mf-codes-ways">
          <li>
            <span className="mf-codes-words">
              <span className="mf-codes-name">Cards to print yourself</span>
              <span className="mf-codes-quiet">
                {batch.prints
                  ? "A PDF, ten business cards to a page, each with its QR code. Print it at 100%, on business card paper or any paper you can cut."
                  : "For 500 codes or fewer. Send a print shop the list for this many."}
              </span>
            </span>
            {batch.prints ? (
              <Button variant="primary" disabled={making !== null} onClick={() => void get(CARDS)}>
                {making === CARDS ? "Making them…" : "Get the cards"}
              </Button>
            ) : null}
          </li>
          {batch.shared ? null : (
            <li>
              <span className="mf-codes-words">
                <span className="mf-codes-name">The list for a print shop</span>
                <span className="mf-codes-quiet">Each code, its link for a QR code, and the day it was opened. Whoever has a code has the files, so keep it as you would cash.</span>
              </span>
              <Button disabled={making !== null} onClick={() => void get(LIST)}>
                Get the list
              </Button>
            </li>
          )}
        </ul>
        {problem ? (
          <p className="mf-dialog-error" role="alert">
            {problem}
          </p>
        ) : null}
        <div className="mf-dialog-actions">
          <Button onClick={onClose}>Done</Button>
        </div>
      </div>
    </Dialog>
  );
}
