// A place's picker as a hook (`dev plans/contracts/swap-picker.md` §2), for a
// site's own page (`public.ts`). It draws nothing: the page spreads the props
// on its own buttons and panel, and gets the arrow keys, the focus and a screen
// reader's words right without writing them. The choices are a radio group,
// since one is always picked, and the panel is a live region, so a new choice
// is heard with its allergen line and not only its name.
import { useRef, useState, type KeyboardEvent } from "react";

import type { ApiProblem } from "@/kernel";

import { isEmpty, PUBLIC_ONE, useApiQuery, type LiveChoice, type LivePicker } from "./api";

export type SwapGroupProps = { role: "radiogroup"; "aria-label": string };
export type SwapChoiceProps = {
  type: "button";
  role: "radio";
  "aria-checked": boolean;
  tabIndex: 0 | -1;
  /** The choice's color, for the site's CSS; not there when it has none. */
  "data-color"?: string;
  ref: (button: HTMLButtonElement | null) => void;
  onClick: () => void;
  onKeyDown: (event: KeyboardEvent) => void;
};
export type SwapPanelProps = { "aria-live": "polite"; "aria-atomic": true; "data-color"?: string };

export type SwapPickerRead = {
  /** The picker, or null while it's read, and while the place has none on the site: that's
   *  an answer, not an error, so `isPending` is false and `error` null. */
  picker: LivePicker | null;
  /** The choice picked: the first as the page opens. */
  picked: LiveChoice | null;
  isPending: boolean;
  /** Why it couldn't be read: 404 `swap-picker.picker_not_found` for a place the code doesn't name. */
  error: ApiProblem | null;
  /** On what holds the choices' buttons. */
  groupProps: SwapGroupProps;
  /** On each choice's own `<button>`. */
  choiceProps: (choice: LiveChoice) => SwapChoiceProps;
  /** On what shows the picked choice: its picture, its words and its allergen line. Keep the
   *  element itself in place from choice to choice, and change only what's in it. */
  panelProps: SwapPanelProps;
};

/** How far each key moves, or an end to go to. */
const KEYS: Partial<Record<string, 1 | -1 | "first" | "last">> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1, Home: "first", End: "last" };

function colored(choice: LiveChoice | null): { "data-color"?: string } {
  return choice?.color ? { "data-color": choice.color } : {};
}

export function useSwapPicker(place: string): SwapPickerRead {
  const read = useApiQuery("get", PUBLIC_ONE, { params: { path: { place } } }, { enabled: place !== "" });
  const [chosen, setChosen] = useState<string | null>(null);
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  const picker = read.data && !isEmpty(read.data) ? read.data : null;
  const choices = picker?.choices ?? [];
  // One that was removed since is nobody's pick: the first is again.
  const picked = choices.find((each) => each.id === chosen) ?? choices[0] ?? null;

  function choiceProps(choice: LiveChoice): SwapChoiceProps {
    const isPicked = choice.id === picked?.id;
    return {
      type: "button",
      role: "radio",
      "aria-checked": isPicked,
      tabIndex: isPicked ? 0 : -1,
      ...colored(choice),
      ref: (button) => {
        if (button) buttons.current.set(choice.id, button);
        else buttons.current.delete(choice.id);
      },
      onClick: () => {
        setChosen(choice.id);
      },
      onKeyDown: (event) => {
        const move = KEYS[event.key];
        if (move === undefined || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        event.preventDefault(); // the arrows would scroll the page too
        const at = choices.findIndex((each) => each.id === choice.id);
        const to = move === "first" ? 0 : move === "last" ? choices.length - 1 : (at + move + choices.length) % choices.length;
        const next = choices[to];
        if (!next) return;
        setChosen(next.id);
        buttons.current.get(next.id)?.focus();
      },
    };
  }

  return {
    picker,
    picked,
    isPending: read.isPending,
    error: read.error,
    groupProps: { role: "radiogroup", "aria-label": picker?.title ?? "" },
    choiceProps,
    panelProps: { "aria-live": "polite", "aria-atomic": true, ...colored(picked) },
  };
}
