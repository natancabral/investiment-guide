import { AreaSeries, ColorType, createChart, type Time } from "lightweight-charts";
import { useEffect, useRef } from "react";
import { useTheme } from "../theme";

export default function AreaChart({ data, height = 180 }: { data: { time: string; value: number }[]; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const theme = useTheme();
  useEffect(() => {
    if (!ref.current) return;
    const css = getComputedStyle(document.documentElement);
    const up = data.length < 2 || data[data.length - 1].value >= data[0].value;
    const color = css.getPropertyValue(up ? "--good" : "--bad").trim();
    const chart = createChart(ref.current, {
      height, autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: css.getPropertyValue("--mute").trim() },
      grid: { vertLines: { visible: false }, horzLines: { color: css.getPropertyValue("--line").trim() } },
      rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false },
      handleScroll: false, handleScale: false,
    });
    chart.addSeries(AreaSeries, { lineColor: color, lineWidth: 2, topColor: `${color}55`, bottomColor: `${color}05`, priceLineVisible: false })
      .setData(data.map((d) => ({ time: d.time as Time, value: d.value })));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data, height, theme]);
  return <div ref={ref} style={{ height }} />;
}
