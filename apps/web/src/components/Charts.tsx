import { useEffect, useRef } from "react";
import {
  CandlestickSeries, ColorType, HistogramSeries, LineSeries, createChart, type IChartApi, type UTCTimestamp,
} from "lightweight-charts";
import type { Bar } from "../api";

const t = (d: string) => (Date.parse(d + "T00:00:00Z") / 1000) as UTCTimestamp;
const base = {
  layout: { background: { type: ColorType.Solid, color: "#0f141c" }, textColor: "#9aa5b5", fontSize: 11 },
  grid: { vertLines: { color: "#1a2230" }, horzLines: { color: "#1a2230" } },
  rightPriceScale: { borderColor: "#263041" },
  timeScale: { borderColor: "#263041" },
  autoSize: true,
};

function sma(bars: Bar[], n: number) {
  const out: { time: UTCTimestamp; value: number }[] = [];
  let sum = 0;
  bars.forEach((b, i) => {
    sum += b.close;
    if (i >= n) sum -= bars[i - n].close;
    if (i >= n - 1) out.push({ time: t(b.date), value: sum / n });
  });
  return out;
}

export function PriceChart({ bars, height = 420 }: { bars: Bar[]; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current || !bars.length) return;
    const chart: IChartApi = createChart(ref.current, base);
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: "#22c55e", downColor: "#ef4444", borderVisible: false, wickUpColor: "#22c55e", wickDownColor: "#ef4444",
    });
    candles.setData(bars.map((b) => ({ time: t(b.date), open: b.open, high: b.high, low: b.low, close: b.close })));
    chart.addSeries(LineSeries, { color: "#3b82f6", lineWidth: 1, priceLineVisible: false, lastValueVisible: false }).setData(sma(bars, 20));
    chart.addSeries(LineSeries, { color: "#f59e0b", lineWidth: 1, priceLineVisible: false, lastValueVisible: false }).setData(sma(bars, 50));
    chart.addSeries(LineSeries, { color: "#a855f7", lineWidth: 1, priceLineVisible: false, lastValueVisible: false }).setData(sma(bars, 200));
    const vol = chart.addSeries(HistogramSeries, { priceScaleId: "vol", priceFormat: { type: "volume" } });
    chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    vol.setData(bars.map((b) => ({ time: t(b.date), value: b.volume, color: b.close >= b.open ? "#22c55e55" : "#ef444455" })));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [bars]);
  return <div ref={ref} style={{ height }} />;
}

export function EquityChart({ series, height = 300 }: { series: { name: string; color: string; points: { date: string; equity: number }[] }[]; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = createChart(ref.current, base);
    series.forEach((s) =>
      chart.addSeries(LineSeries, { color: s.color, lineWidth: 2, title: s.name }).setData(s.points.map((p) => ({ time: t(p.date), value: p.equity }))),
    );
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [series]);
  return <div ref={ref} style={{ height }} />;
}
