// A row's dates (`dev plans/contracts/featured.md` §8, 7: what the board doesn't
// draw): when it starts and when it ends, each in the viewer's own time, either
// left blank. A start alone waits for its day; an end alone takes it off then;
// neither is always. Saving the list puts them live.
import { useState } from "react";

import { Button, DatePicker, Dialog, isoOf, localOf } from "@/kernel";

export type DatesDialogProps = {
  title: string;
  starts: string | null;
  ends: string | null;
  onSave: (starts: string | null, ends: string | null) => void;
  onClose: () => void;
};

export function DatesDialog({ title, starts, ends, onSave, onClose }: DatesDialogProps) {
  const [start, setStart] = useState(localOf(starts));
  const [end, setEnd] = useState(localOf(ends));
  const [startWrong, setStartWrong] = useState("");
  const [endWrong, setEndWrong] = useState("");
  // Cleared, the fields are drawn new: one may hold a time that was never handed up.
  const [cleared, setCleared] = useState(0);
  // A date left as it was keeps its own time to the second: the input holds only minutes.
  const startAt = start === localOf(starts) ? starts : isoOf(start);
  const endAt = end === localOf(ends) ? ends : isoOf(end);
  const order = startAt && endAt && Date.parse(endAt) <= Date.parse(startAt) ? "The end has to be after the start." : "";
  // One the clocks skip is no date here, so it holds the save: none would mean "always" (cubic on #157).
  const wrong = [startWrong, endWrong, order].some(Boolean);
  return (
    <Dialog title={`Dates of ${title}`} onClose={onClose}>
      <form
        className="mf-featured-stack"
        onSubmit={(event) => {
          event.preventDefault();
          if (wrong) return;
          onSave(startAt, endAt);
        }}
      >
        <p className="mf-featured-hint">Leave a date blank for none: with neither, it plays always.</p>
        <DatePicker
          key={`starts-${String(cleared)}`}
          time
          label="Starts"
          hint="It goes live then."
          value={start}
          onChange={(value, problem) => {
            setStart(value);
            setStartWrong(problem);
          }}
        />
        <DatePicker
          key={`ends-${String(cleared)}`}
          time
          label="Ends"
          hint="It comes off then."
          error={order || undefined}
          value={end}
          onChange={(value, problem) => {
            setEnd(value);
            setEndWrong(problem);
          }}
        />
        <div className="mf-dialog-actions">
          <Button
            type="button"
            onClick={() => {
              setStart("");
              setEnd("");
              setStartWrong("");
              setEndWrong("");
              setCleared(cleared + 1);
            }}
          >
            Clear both
          </Button>
          <Button type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={wrong}>
            Set the dates
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
