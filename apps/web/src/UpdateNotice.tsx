import { useEffect, useState } from "react";
import { RotateCw, X } from "lucide-react";

const BUNDLE = /\/assets\/index-[\w-]+\.js/;
const CHECK_MS = 5 * 60_000;

/** The hashed app bundle a page or HTML text points at; null under the Vite dev server, which has no hash. */
function bundleOf(text: string | null | undefined): string | null {
  return text?.match(BUNDLE)?.[0] ?? null;
}

function loadedBundle(): string | null {
  return [...document.scripts].map((script) => bundleOf(script.src)).find(Boolean) ?? null;
}

/** Tells an open tab that a deploy replaced its code, so new features (and fixes) are not silently missing. */
export default function UpdateNotice() {
  const [outdated, setOutdated] = useState(false);
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    const loaded = loadedBundle();
    if (!loaded) return;
    let stopped = false;
    async function check() {
      if (stopped || document.visibilityState !== "visible") return;
      try {
        const served = bundleOf(await (await fetch("/", { cache: "no-store" })).text());
        if (!stopped && served && served !== loaded) setOutdated(true);
      } catch {
        // Offline or the server is waking up: try again on the next check.
      }
    }
    const timer = setInterval(() => void check(), CHECK_MS);
    document.addEventListener("visibilitychange", check);
    return () => {
      stopped = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, []);

  if (!outdated || dismissed) return null;
  return (
    <div className="update-notice" role="status">
      <span>MacroLens was updated. Reload to get the latest version.</span>
      <button className="primary-button" onClick={() => window.location.reload()}><RotateCw size={14} /> Reload</button>
      <button className="icon-button" aria-label="Dismiss update notice" onClick={() => setDismissed(true)}><X size={14} /></button>
    </div>
  );
}
