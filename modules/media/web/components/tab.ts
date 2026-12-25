// The browser's own question before the tab is closed or reloaded while a file
// goes up, as that loses it. It's asked on any of the site's pages: an upload
// goes on when its page is left (the owner, 2026-12-24).

/** Whether something would be lost with the tab, told as it changes. */
export function tabHold(): (holds: boolean) => void {
  const ask = (event: BeforeUnloadEvent) => {
    event.preventDefault();
  };
  return (holds) => {
    if (holds) window.addEventListener("beforeunload", ask);
    else window.removeEventListener("beforeunload", ask);
  };
}
