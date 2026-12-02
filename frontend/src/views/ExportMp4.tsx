// Export MP4 (replay only): renders the replayed mission from this view into a video file,
// with progress and cancel. Engineering placeholder copy (PRD 21.5 clarify owns the final text).
import { useRef, useState } from "react";
import { Icon } from "../components/Icon";
import { exportReplay, type ExportProgress } from "../replay/export";
import { setSnapshot } from "../state/store";

export function ExportMp4() {
  const [progress, setProgress] = useState<ExportProgress | null>(null);
  const abort = useRef<AbortController | null>(null);

  async function run() {
    const ctl = new AbortController();
    abort.current = ctl;
    setProgress({ done: 0, total: 1 });
    try {
      const { blob, filename } = await exportReplay(setProgress, ctl.signal);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      if (!ctl.signal.aborted)
        setSnapshot({ error: e instanceof Error ? e.message : "MP4 export failed." });
    } finally {
      abort.current = null;
      setProgress(null);
    }
  }

  if (!progress)
    return (
      <button type="button" className="btn btn-sm" onClick={() => void run()}>
        <Icon name="film" />
        Export MP4
      </button>
    );
  const pct = Math.round((100 * progress.done) / progress.total);
  return (
    <span className="group export-progress" role="status" data-testid="export-progress">
      <progress max={progress.total} value={progress.done} aria-label="MP4 export progress" />
      Exporting {pct} %
      <button type="button" className="btn btn-sm" onClick={() => abort.current?.abort()}>
        Cancel
      </button>
    </span>
  );
}
