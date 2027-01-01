/** What's said when a browser won't copy: the words are in a box then, selected. */
export const NOT_COPIED = "Your browser didn't copy it. It's selected: copy it yourself.";

/** Whether the browser put `text` where a paste finds it. */
export async function copied(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
