import { useEffect, useRef } from "react";
import { init, use } from "echarts/core";
import { LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
use([LineChart, GridComponent, TooltipComponent, SVGRenderer]);
export default function Market({ annual, en, points, month, baseline }) {
  const ref = useRef(null);
  const last = points.at(-1)[1];
  const price = v => v.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
  const change = baseline ? (last / baseline[1] - 1) * 100 : null;
  const sorted = [...points].sort((a,b) => a[1] - b[1]);
  useEffect(() => {
    const chart = init(ref.current, null, { renderer: "svg" });
    const paint = () => {
      const style = getComputedStyle(ref.current);
      const tone = name => style.getPropertyValue(name).trim();
      const fontFamily = style.fontFamily;
      chart.setOption({
      animation: false,
      textStyle: { fontFamily, color: tone("--quiet") },
      grid: { left: 65, right: 26, top: 14, bottom: 32 },
      tooltip: {
        trigger: "axis",
        backgroundColor: tone("--paper"),
        borderColor: tone("--line"),
        textStyle: { fontFamily, color: tone("--ink") },
        axisPointer: { lineStyle: { color: tone("--accent") } },
      },
      xAxis: {
        axisLabel: { fontFamily, color: tone("--quiet")},
        type: "category",
        axisLine: { lineStyle: { color: tone("--line") } },
        data: points.map((p) => p[0].slice(5)),
        boundaryGap: false,
      },
      yAxis: {
        axisLabel: { fontFamily, color: tone("--quiet")},
        type: "value",
        scale: true,
        splitNumber: 3,
        splitLine: { lineStyle: { color: tone("--line") } },
      },
      series: [
        {
          type: "line",
          data: points.map((p) => p[1]),
          color: tone("--accent"),
          symbolSize: month ? 4 : 7,
          areaStyle: { opacity: 0.09 },
        },
      ],
    });
    };
    paint();
    const theme = new MutationObserver(paint);
    theme.observe(document.body, {attributes: true, attributeFilter:["class"]});
    theme.observe(ref.current.closest("main"), {attributes:true, attributeFilter:["data-edition"]});
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(ref.current);
    return () => {
      theme.disconnect();
      observer.disconnect();
      chart.dispose();
    };
  }, [points, month]);
  return (
    <section>
      <small>
        {annual ? (en?"Nasdaq this year":"纳指年度走势") : en ? (month ? "Nasdaq this month" : "Markets this week") : month ? "纳指月度走势" : "市场一周"}　/　{points[0][0]} — {points.at(-1)[0]}
      </small>
      <h3>{en ? "Nasdaq Composite" : "纳斯达克综合指数"}　{price(last)}{!en && " 点"}</h3>
      {month && change !== null && <div className="month-change">
        <strong>{change >= 0 ? "+" : ""}{change.toFixed(2)}%</strong>
        {en ? "vs." : annual ? "较上年末" : "较上月末"} {baseline[0].slice(5)} {en ? "close" : "收盘"} {price(baseline[1])}
      </div>}
      <div ref={ref} style={{ height: month ? 220 : 184 }} />
      <div className="market-range">
        {[sorted.at(-1),sorted[0]].map(([d,v],i) => <div key={i}>
          {en ? (i ? "Lowest close" : "Highest close") : i ? "最低收盘" : "最高收盘"} · {d.slice(5)}<strong>{price(v)}</strong>
        </div>)}
      </div>
      <a href="https://fred.stlouisfed.org/series/NASDAQCOM">
        {points.length} {en ? "trading days" : "个交易日收盘"} · Nasdaq / FRED ↗
      </a>
    </section>
  );
}
