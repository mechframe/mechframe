/**
 * What a test copy of a live site says of itself on every page, the admin's and the sign-in's
 * too (`dev plans/contracts/test-copy.md` §2; decision 0168): whose copy it is, when it was
 * made, and that nothing leaves it. A live site draws nothing here.
 *
 * It sits over the page's foot and moves nothing, so a page looks as it does on the live site.
 * Hide puts it away until the page is loaded again: never for good, since somebody else may be
 * the next to look.
 */
import { useState } from "react";

import { useSite } from "../site/site";
import { Day } from "../ui/Day";

export function TestCopy() {
  const copy = useSite()?.test_copy;
  const [hidden, setHidden] = useState(false);
  if (!copy || hidden) return null;
  return (
    <aside className="mf-test-copy" aria-label="Test copy">
      <p>
        <strong>Test copy of {copy.of},</strong> made <Day at={copy.made_at} />. The people are made up, and no email, post or real payment leaves it.
      </p>
      <button type="button" className="mf-test-copy-hide" onClick={() => { setHidden(true); }}>
        Hide
      </button>
    </aside>
  );
}
