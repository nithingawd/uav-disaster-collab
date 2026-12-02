// Field-tablet class (PRD 21.3, 8B.9 adapt): device detection and the operations sheet.
// Layout lives in design/console.css under :root[data-device="tablet"].
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../components/Icon";
import { TABLET_QUERY } from "../design/theme";
import { setSnapshot, useConsole } from "../state/store";

/** Watch the tablet media query and publish the device class to the store. */
export function useDeviceClass(): void {
  useEffect(() => {
    const mq = window.matchMedia?.(TABLET_QUERY);
    if (!mq) return; // no matchMedia (jsdom): stay on the laptop anchor
    const apply = () => setSnapshot({ device: mq.matches ? "tablet" : "laptop" });
    apply();
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, []);
}

const SNAPS = ["peek", "half", "full"] as const;
type Snap = (typeof SNAPS)[number];
const SNAP_LABEL: Record<Snap, string> = { peek: "tabs only", half: "half", full: "full" };

/** Nearest snap for a dragged sheet height, as a share of the viewport height. */
export function snapFor(share: number): Snap {
  return share < 0.3 ? "peek" : share < 0.55 ? "half" : "full";
}

/** Operations sheet under the map: a grip to drag between snap points (tap cycles). */
export function OperationsSheet({ children }: { children: ReactNode }) {
  const [chosen, setChosen] = useState<Snap>("half");
  const ref = useRef<HTMLElement>(null);
  // Landscape: while a UAV's course drawer is open the sheet sits at peek so the map keeps
  // its room; it returns to the chosen snap when the drawer closes. A tap or drag on the
  // grip still wins for that UAV.
  const drawerFor = useConsole((s) => (s.selection?.kind === "uav" ? s.selection.id : null));
  const [overrideFor, setOverrideFor] = useState<string | null>(null);
  const landscape = window.matchMedia?.("(orientation: landscape)").matches ?? false;
  const snap: Snap = drawerFor && landscape && overrideFor !== drawerFor ? "peek" : chosen;
  const setSnap = (s: Snap) => {
    setChosen(s);
    setOverrideFor(drawerFor);
  };
  const drag = useRef<{ y: number; h: number; moved: boolean } | null>(null);
  const end = (y: number) => {
    const d = drag.current;
    const el = ref.current;
    drag.current = null;
    if (!d || !el) return;
    el.parentElement?.style.removeProperty("--sheet");
    // A tap cycles in onClick: changing the layout here would send the tap's click to
    // whatever slides under the finger (a fleet row).
    dragged.current = d.moved;
    if (d.moved) setSnap(snapFor((d.h + d.y - y) / window.innerHeight));
  };
  const dragged = useRef(false);
  return (
    <section className="side sheet" aria-label="Operations" data-snap={snap} ref={ref}>
      <button
        type="button"
        className="sheet-grip"
        data-testid="sheet-grip"
        aria-label={`Panel size: ${SNAP_LABEL[snap]}. Tap to change, drag to resize.`}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          dragged.current = false;
          drag.current = { y: e.clientY, h: ref.current?.offsetHeight ?? 0, moved: false };
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (!d || !ref.current) return;
          if (Math.abs(e.clientY - d.y) > 6) d.moved = true;
          if (d.moved)
            ref.current.parentElement?.style.setProperty(
              "--sheet",
              `${Math.max(0, d.h + d.y - e.clientY)}px`,
            );
        }}
        onPointerUp={(e) => end(e.clientY)}
        onPointerCancel={(e) => end(e.clientY)}
        onClick={() => {
          // taps and Enter/Space cycle; the click that may follow a drag does not
          if (!dragged.current) setSnap(SNAPS[(SNAPS.indexOf(snap) + 1) % SNAPS.length]!);
          dragged.current = false;
        }}
      >
        <Icon name="resize" />
      </button>
      {children}
    </section>
  );
}
