import { CandlestickSeries, ColorType, createChart, LineSeries, type Time } from "lightweight-charts";
import { useEffect, useRef } from "react";
import { useTheme } from "../theme";

interface Candle { time: string; open: number | null; high: number | null; low: number | null; close: number | null }

export default function PriceChart({ data, height = 220 }: { data: Candle[]; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const theme = useTheme();
  useEffect(() => {
    if (!ref.current) return;
    const dark = theme === "dark";
    const chart = createChart(ref.current, {
      height, autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: dark ? "#a09cb3" : "#646c77" },
      grid: { vertLines: { visible: false }, horzLines: { color: dark ? "#2e2a40" : "#e5e7ec" } },
    });
    const ok = data.filter((d) => d.open != null && d.high != null && d.low != null && d.close != null);
    const candles = chart.addSeries(CandlestickSeries, { upColor: "#15803d", downColor: "#b91c1c", borderVisible: false, wickUpColor: "#15803d", wickDownColor: "#b91c1c" });
    candles.setData(ok.map((d) => ({ time: d.time as Time, open: d.open!, high: d.high!, low: d.low!, close: d.close! })));
    const ma = chart.addSeries(LineSeries, { color: "#8b5cf6", lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
    const closes = ok.map((d) => d.close!);
    ma.setData(ok.flatMap((d, i) => {
      if (i < 199) return [];
      const avg = closes.slice(i - 199, i + 1).reduce((a, b) => a + b, 0) / 200;
      return [{ time: d.time as Time, value: avg }];
    }));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data, height, theme]);
  return <div ref={ref} style={{ height }} />;
}
