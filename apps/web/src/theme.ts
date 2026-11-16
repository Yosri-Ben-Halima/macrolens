import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark";

/** Colors drawn into chart canvases, which cannot read CSS. Kept in step with the dark rules in styles.css. */
export const chartPalettes = {
  light: {
    background: "#ffffff", text: "#607288", title: "#152b46", grid: "#e8edf2",
    crosshair: "#9bb3c4", crosshairSoft: "#b8c8d3", label: "#152b46",
    series: ["#06a6c1", "#152b46", "#8471bb", "#b27b32", "#4c7b78"],
  },
  dark: {
    background: "#142332", text: "#aab8c8", title: "#e4edf7", grid: "#22374b",
    crosshair: "#5d7d96", crosshairSoft: "#46637b", label: "#55cbe2",
    series: ["#55cbe2", "#e4edf7", "#b7a6ef", "#e0aa5f", "#7fc2bc"],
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
