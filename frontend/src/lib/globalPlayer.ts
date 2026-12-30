import type { ArtistTrackItem } from "../types";
import type { Lang } from "./i18n";

export interface GlobalStreamState {
  tracks: ArtistTrackItem[];
  index: number;
  streamUrl: string;
  fallbackUrl: string | null;
  lang: Lang;
}

type Listener = (state: GlobalStreamState | null) => void;

let currentState: GlobalStreamState | null = null;
const listeners = new Set<Listener>();

function emit() {
  for (const fn of listeners) {
    fn(currentState);
  }
}

export function getGlobalStream(): GlobalStreamState | null {
  return currentState;
}

export function setGlobalStream(next: GlobalStreamState | null): void {
  currentState = next;
  emit();
}

export function subscribeGlobalStream(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
