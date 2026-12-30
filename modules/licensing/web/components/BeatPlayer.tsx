// A beat's tagged preview: Play, as the Beat store board draws it (a round button,
// three bars while it plays), and its waveform, which moves through it once it plays.
import { Equalizer, PlayButton, Waveform, usePlayer, type PlayerItem } from "@/modules/audio-player/public";

import type { LiveBeat } from "../store";

export type BeatPlayerProps = { beat: LiveBeat; queue: readonly PlayerItem[]; bars?: number };

export function indexOf(queue: readonly PlayerItem[], beat: Pick<LiveBeat, "slug">): number {
  return queue.findIndex((each) => each.key === `licensing:${beat.slug}`);
}

export function BeatPlay({ beat, queue }: BeatPlayerProps) {
  const player = usePlayer();
  const index = indexOf(queue, beat);
  const item = queue[index];
  if (!item) return <span className="mf-beats-play mf-beats-play--none" aria-hidden="true" />;
  const playing = player.item?.key === item.key && player.state === "playing";
  return (
    <PlayButton queue={queue} index={index} label={beat.title} className="mf-player-button mf-beats-play">
      {playing ? <Equalizer playing /> : undefined}
    </PlayButton>
  );
}

export function BeatWave({ beat, queue, bars = 60 }: BeatPlayerProps) {
  const item = queue[indexOf(queue, beat)];
  return item ? <Waveform item={item} bars={bars} /> : null;
}
