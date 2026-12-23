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

export type ChartColors = { main: string; second: string; ref: string; up: string; down: string; text: string; grid: string };

/** Cores dos gráficos lidas das variáveis CSS do tema atual (recharts e lightweight-charts não leem var()). */
export function chartColors(): ChartColors {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string) => css.getPropertyValue(name).trim();
  return { main: v("--chart-1"), second: v("--chart-2"), ref: v("--chart-ref"), up: v("--chart-up"), down: v("--chart-down"), text: v("--mute"), grid: v("--line") };
}

/** Igual a chartColors, mas recalcula quando o tema muda. */
const cached: Partial<Record<Theme, ChartColors>> = {};
export const useChartColors = (): ChartColors => {
  const t = useTheme();
  return (cached[t] ??= chartColors());
};
