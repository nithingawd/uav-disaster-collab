// Wall display (PRODUCT.md device classes): 0 below WALL_MIN_PX, else the viewport width over
// it, so map sizes scale with the wall the way the vw-based CSS tokens do.
import { useSyncExternalStore } from "react";
import { WALL_MIN_PX } from "../design/theme";

function subscribe(cb: () => void): () => void {
  window.addEventListener("resize", cb);
  return () => window.removeEventListener("resize", cb);
}

export function wallScale(): number {
  return window.innerWidth >= WALL_MIN_PX ? window.innerWidth / WALL_MIN_PX : 0;
}

export function useWall(): number {
  return useSyncExternalStore(subscribe, wallScale);
}
