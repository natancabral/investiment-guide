import { CandlestickSeries, ColorType, createChart, LineSeries, type Time } from "lightweight-charts";
import { useEffect, useRef } from "react";
import { useChartColors } from "../theme";

interface Candle { time: string; open: number | null; high: number | null; low: number | null; close: number | null }

/** `days` limita o trecho visível sem cortar os dados: a média de 200 dias continua certa no início da janela. */
export default function PriceChart({ data, height = 220, days }: { data: Candle[]; height?: number; days?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const c = useChartColors();
  useEffect(() => {
    if (!ref.current) return;
    const chart = createChart(ref.current, {
      height, autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: c.text, fontFamily: "Inter, system-ui, sans-serif", fontSize: 11 },
      grid: { vertLines: { visible: false }, horzLines: { color: c.grid } },
    });
    const ok = data.filter((d) => d.open != null && d.high != null && d.low != null && d.close != null);
    const candles = chart.addSeries(CandlestickSeries, { upColor: c.up, downColor: c.down, borderVisible: false, wickUpColor: c.up, wickDownColor: c.down });
    candles.setData(ok.map((d) => ({ time: d.time as Time, open: d.open!, high: d.high!, low: d.low!, close: d.close! })));
    const ma = chart.addSeries(LineSeries, { color: c.main, lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
    const closes = ok.map((d) => d.close!);
    ma.setData(ok.flatMap((d, i) => {
      if (i < 199) return [];
      const avg = closes.slice(i - 199, i + 1).reduce((a, b) => a + b, 0) / 200;
      return [{ time: d.time as Time, value: avg }];
    }));
    const last = ok.at(-1)?.time;
    const from = days && last ? new Date(Date.parse(last) - days * 86_400_000).toISOString().slice(0, 10) : null;
    if (from && last && from > ok[0].time) chart.timeScale().setVisibleRange({ from: from as Time, to: last as Time });
    else chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data, height, days, c]);
  return <div ref={ref} style={{ height }} />;
}
