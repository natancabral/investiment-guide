import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark";
const KEY = "tema";

const initial = (): Theme => {
  const saved = localStorage.getItem(KEY);
  if (saved === "light" || saved === "dark") return saved;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
};

let theme = initial();
document.documentElement.dataset.theme = theme;
const listeners = new Set<() => void>();

export function toggleTheme() {
  theme = theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  localStorage.setItem(KEY, theme);
  listeners.forEach((l) => l());
}

export const useTheme = () =>
  useSyncExternalStore((l) => { listeners.add(l); return () => { listeners.delete(l); }; }, () => theme);
