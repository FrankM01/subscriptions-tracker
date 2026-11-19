import { useSyncExternalStore } from "react";

export type Theme = "dark" | "light";
export const THEME_STORAGE_KEY = "control-budget.theme";
const THEME_EVENT = "control-budget:theme-change";

export function getTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#000000" : "#f5f7f5");
}

export function setTheme(theme: Theme) {
  applyTheme(theme);
  try { localStorage.setItem(THEME_STORAGE_KEY, theme); } catch { /* Theme still works when storage is unavailable. */ }
  window.dispatchEvent(new Event(THEME_EVENT));
}

function subscribe(listener: () => void) {
  function synchronize(event: StorageEvent) {
    if (event.key !== THEME_STORAGE_KEY && event.key !== null) return;
    try { applyTheme(localStorage.getItem(THEME_STORAGE_KEY) === "light" ? "light" : "dark"); } catch { return; }
    listener();
  }
  window.addEventListener(THEME_EVENT, listener);
  window.addEventListener("storage", synchronize);
  return () => {
    window.removeEventListener(THEME_EVENT, listener);
    window.removeEventListener("storage", synchronize);
  };
}

export function useTheme() {
  return useSyncExternalStore(subscribe, getTheme, () => "dark" as const);
}
