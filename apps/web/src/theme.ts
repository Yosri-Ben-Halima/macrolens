import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark";

/** Colors drawn into chart canvases, which cannot read CSS. Kept in step with the Macro Monitor tokens in monitor.css. */
export const chartPalettes = {
  light: {
    background: "#ffffff", text: "#5b6673", title: "#0f1720", grid: "#e8ecf1",
    crosshair: "#9aa6b2", crosshairSoft: "#c3ccd5", label: "#0891b2",
    series: ["#0891b2", "#ea6a0a", "#7c3aed", "#16a34a", "#b7791f"],
  },
  dark: {
    background: "#0b0d10", text: "#8b94a1", title: "#e6e8eb", grid: "#1a1e24",
    crosshair: "#4a5563", crosshairSoft: "#323a45", label: "#39d5e5",
    series: ["#39d5e5", "#ff8a1f", "#a78bfa", "#33d17a", "#f5c84b"],
  },
} as const;

function current(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

/** The theme App writes to <html data-theme>, so canvases redraw when it changes. */
export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, current, () => "light");
}
