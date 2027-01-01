// A license's files and its agreement, each behind a fresh link of 5 minutes: the
// same for the account's Licenses and for the page a mailed key opens. One its
// buyer's bank has gives none, and says so (decision 0153), or that the bank gave
// them the money back (decision 0164).
import { useState } from "react";

import { ApiProblem, Button } from "@/kernel";

import { fileWord } from "../admin";
import { browser } from "../api";
import { LOST, ON_HOLD, type LicenseFile, type MyLicense } from "../store";

function refusal(error: unknown): string {
  if (error instanceof ApiProblem) {
    if (error.code === "licensing.revoked" || error.status === 403) return "This license was refunded or ended, so its files are closed.";
    if (error.code === "licensing.held") return error.extra.lost === true ? LOST : ON_HOLD;
    if (error.status === 429) return "That's a lot of tries. Wait a few minutes, then try again.";
    if (error.code === "licensing.file_not_found") return "That file isn't here right now. Ask the site for it.";
  }
  return "The link couldn't be made. Try again in a moment.";
}

export type LicenseFilesProps = {
  /** With `held`, its buyer's bank has the payment, and with `lost` gave it back to them: it says so and offers no file. */
  license: Pick<MyLicense, "beat" | "tier" | "files"> & { held?: boolean; lost?: boolean };
  /** Makes the link to one of its files. */
  link: (format: LicenseFile) => Promise<{ url: string }>;
};

export function LicenseFiles({ license, link }: LicenseFilesProps) {
  const [busy, setBusy] = useState<LicenseFile | null>(null);
  const [problem, setProblem] = useState("");
  const download = async (format: LicenseFile): Promise<void> => {
    // One at a time, and never a disabled button: that one would lose the focus.
    if (busy) return;
    setBusy(format);
    setProblem("");
    try {
      browser.go((await link(format)).url);
    } catch (error) {
      setProblem(refusal(error));
    } finally {
      setBusy(null);
    }
  };
  if (license.held) return <p className="mf-beats-quiet">{license.lost ? LOST : ON_HOLD}</p>;
  return (
    <div className="mf-beats-files">
      {license.files.map((format) => (
        <Button key={format} onClick={() => void download(format)}>
          {busy === format ? `Preparing ${fileWord(format)}…` : `Download ${fileWord(format)}`}{" "}
          <span className="mf-visually-hidden">
            for {license.beat}, {license.tier}
          </span>
        </Button>
      ))}
      {/* The button pressed says it too, but its new words aren't read out by themselves. */}
      <span className="mf-visually-hidden" role="status">
        {busy ? `Preparing your ${fileWord(busy)}…` : ""}
      </span>
      {problem ? (
        <p role="alert" className="mf-beats-problem">
          {problem}
        </p>
      ) : null}
    </div>
  );
}
