import { vi } from "vitest";

const clock = performance.now.bind(performance);
let ahead = 0;

/**
 * For the tests alone: the browser's passkey prompt as a person meets it, up for
 * 3 seconds before `answer`. No test waits: the page's clock goes on by that much,
 * which is all that tells a prompt someone closed from one never shown (`auth/passkey.ts`).
 */
export function afterAPrompt<T>(answer: () => Promise<T>): () => Promise<T> {
  vi.spyOn(performance, "now").mockImplementation(() => clock() + ahead);
  return () => {
    ahead += 3000;
    return answer();
  };
}
