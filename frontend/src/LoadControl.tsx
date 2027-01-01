import { useEffect, useRef, useState } from "react";
import { fetchLoad, startLoad, type LoadPayload } from "./api";

export default function LoadControl({ onFinished }: { onFinished?: () => void }) {
  const [load, setLoad] = useState<LoadPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyClick, setBusyClick] = useState(false);
  const onFinishedRef = useRef(onFinished);
  const previousStatus = useRef<LoadPayload["status"] | null>(null);
  onFinishedRef.current = onFinished;

  useEffect(() => {
    let cancelled = false;
    function refreshStatus() {
      fetchLoad()
        .then((payload) => {
          if (cancelled) return;
          if (previousStatus.current === "running" && payload.status === "finished") {
            onFinishedRef.current?.();
          }
          previousStatus.current = payload.status;
          setLoad(payload);
          if (payload.status !== "running") setBusyClick(false);
        })
        .catch((err: Error) => {
          if (!cancelled) setError(err.message);
        });
    }
    refreshStatus();
    const timer = window.setInterval(refreshStatus, 1000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  async function kickOff(refresh: boolean) {
    setError(null);
    setBusyClick(true);
    try {
      const payload = await startLoad(refresh);
      previousStatus.current = payload.status;
      setLoad(payload);
    } catch (err) {
      const message = err instanceof Error ? err.message : "The data load did not start.";
      setError(message);
      try {
        const payload = await fetchLoad();
        previousStatus.current = payload.status;
        setLoad(payload);
      } catch {
        setLoad((previous) =>
          previous
            ? { ...previous, status: previous.status === "running" ? "running" : "failed", message }
            : {
                status: "failed",
                refresh,
                message,
                started_at: null,
                finished_at: null,
                key_present: false,
              },
        );
      }
    } finally {
      setBusyClick(false);
    }
  }

  const statusLabel =
    load?.status === "running"
      ? "Running"
      : load?.status === "finished"
        ? "Finished"
        : load?.status === "failed"
          ? "Failed"
          : "Idle";
  const showError =
    load?.status === "failed" ||
    Boolean(error) ||
    (load != null && !load.key_present && load.status !== "running");

  return (
    <section className="load-control" aria-labelledby="load-control-heading">
      <h2 id="load-control-heading">Trade data</h2>
      <p>
        Load status: <strong>{statusLabel}</strong>
      </p>
      <p className={showError ? "error" : undefined}>
        {error || load?.message || "Checking whether a data load is running."}
      </p>
      <div className="load-actions">
        <button type="button" onClick={() => kickOff(false)} disabled={busyClick}>
          Load missing slices
        </button>
        <button
          type="button"
          className="load-refresh"
          onClick={() => kickOff(true)}
          disabled={busyClick}
        >
          Refresh stored slices
        </button>
      </div>
    </section>
  );
}
