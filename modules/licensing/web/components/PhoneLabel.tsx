/** A cell's own label, on a phone alone: there a list's rows are blocks, and its headings aren't drawn. */
export function PhoneLabel({ children }: { children: string }) {
  return <span className="mf-licensing-phone-label">{children}: </span>;
}
