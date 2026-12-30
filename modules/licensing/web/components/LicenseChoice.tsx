// The licenses a beat sells, one to pick (VM Website's Beat store board): each with
// its files and its price, the picked one in the accent. Radio buttons, so the
// keyboard and a screen reader read them as one choice.
import { useId } from "react";

import { money } from "../admin";
import { filesLine, sells, type BeatOffer, type LiveBeat } from "../store";

export type LicenseChoiceProps = {
  beat: LiveBeat;
  /** The picked license's key, or "" for none. */
  value: string;
  onChange: (key: string) => void;
  /** Whether this person may place the store's own test order while it isn't open. */
  tests?: boolean;
  legend: string;
  /** Only read out, where a heading already says it. */
  legendHidden?: boolean;
};

function priceWords(offer: BeatOffer, currency: string): string {
  return offer.price === null ? "Not offered" : money(offer.price, currency);
}

export function LicenseChoice({ beat, value, onChange, tests = false, legend, legendHidden = false }: LicenseChoiceProps) {
  const id = useId();
  return (
    <fieldset className="mf-beats-choice">
      <legend className={legendHidden ? "mf-visually-hidden" : undefined}>{legend}</legend>
      {beat.tiers.map((offer) => {
        const buyable = sells(offer, tests);
        return (
          <label key={offer.key} className="mf-beats-option">
            <input
              type="radio"
              name={`${id}-license`}
              value={offer.key}
              checked={value === offer.key}
              disabled={!buyable}
              onChange={() => {
                onChange(offer.key);
              }}
            />
            <span className="mf-beats-option-words">
              <span className="mf-beats-option-name">{offer.name}</span>{" "}
              <span className="mf-beats-option-files">
                {filesLine(offer)}
                {offer.exclusive ? ". Sold once, to one artist" : ""}
              </span>
            </span>{" "}
            <span className="mf-beats-option-price">{priceWords(offer, beat.currency)}</span>
          </label>
        );
      })}
    </fieldset>
  );
}
