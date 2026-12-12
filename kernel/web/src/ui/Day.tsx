/** A day as the admin's tables and an invite's page show it: "12 Dec 2026", or "Never" for none. */
export function Day({ at }: { at: string | null }) {
  if (at === null) return <>Never</>;
  const moment = new Date(at);
  const shown = Number.isNaN(moment.getTime()) ? at : moment.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  return <time dateTime={at}>{shown}</time>;
}
