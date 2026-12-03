/** What each report reason reads as, in the Moderation queue and its log (decision 0078). */
export const REASON_WORDS: Readonly<Record<string, string>> = {
  spam: "Spam",
  harassment: "Harassment",
  hate: "Hate",
  sexual: "Sexual content",
  violence: "Violence",
  self_harm: "Self-harm",
  illegal: "Illegal",
  other: "Something else",
};
