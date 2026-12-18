// campaigns' part of the kernel's Create an account (the slot `auth.sign_up`, decision
// 0104): the news box under the password, drawn only while sign-ups are open and never
// ticked for anyone. The kernel keeps the answer until they press the link in an email
// that says it signs them up, then emits `auth.news.requested`, which campaigns hears.
import "./campaigns.css";

import type { SignUpPartProps } from "@/kernel";

import { useNewsletterOn } from "./reads";

export default function SignUpNews({ news, onNews }: SignUpPartProps) {
  if (!useNewsletterOn()) return null;
  return (
    <label className="mf-newsletter-box">
      <input
        type="checkbox"
        name="news"
        checked={news}
        onChange={(event) => {
          onNews(event.target.checked);
        }}
      />
      Send me news and releases
    </label>
  );
}
