import { monthName, countLabel } from "./locale";
import { useState } from "react";

const pad = n => String(n).padStart(2, "0");
const iso = date => date.toISOString().slice(0, 10);
const shift = (date, n) => new Date(date.getTime() + n * 86400000);

// Assign a cross-month week to its Thursday, just as ISO weeks use Thursday for the year.
function firstThursday(year) {
  const jan = new Date(Date.UTC(year, 0, 1));
  return shift(jan, (4 - jan.getUTCDay() + 7) % 7);
}

function pageFor(id, edition) {
  if (edition === "monthly") return id.slice(0, 4);
  if (edition === "daily") return id.slice(0, 7);
  const [year, week] = id.split("-W").map(Number);
  return iso(shift(firstThursday(year), (week - 1) * 7)).slice(0, 7);
}

function periods(page, edition, en) {
  const [year, month] = page.split("-").map(Number);
  if (edition === "weekly") {
    const rows = [];
    let thursday = firstThursday(year);
    for (let week = 1; thursday.getUTCFullYear() === year; week++, thursday = shift(thursday, 7)) {
      if (thursday.getUTCMonth() + 1 !== month) continue;
      const start = iso(shift(thursday, -3)).slice(5).replace("-", "/");
      const end = iso(shift(thursday, 3)).slice(5).replace("-", "/");
      rows.push({ id: year + "-W" + pad(week), label: en ? "W" + week : "第" + week + "周", range: start + " – " + end });
    }
    return rows;
  }
  const length = edition === "monthly" ? 12 : new Date(Date.UTC(year, month, 0)).getUTCDate();
  return Array.from({length}, (_, i) => {
    const id = page + "-" + pad(i + 1);
    const label = edition === "daily" ? i + 1 : en ? monthName(id) : (i + 1) + "月";
    return { id, label };
  });
}

export default function Calendar({ edition, en, dates, current, onSelect }) {
  const [open, setOpen] = useState(false);
  const daily = edition === "daily";
  const monthly = edition === "monthly";
  const [page, setPage] = useState(() => pageFor(current, edition));
  const [year, number] = page.split("-").map(Number);
  const rows = periods(page, edition, en);
  const count = rows.filter(row => dates.includes(row.id)).length;
  const move = delta => setPage(monthly ? String(year + delta) :
    iso(new Date(Date.UTC(year, number - 1 + delta, 1))).slice(0, 7));
  const [y, m] = current.split("-");
  const heading = monthly ? (en ? page : page + " 年") :
    en ? monthName(page) + " " + year : year + " 年 " + number + " 月";
  const unit = monthly ? (en ? "year" : "一年") : (en ? "month" : "个月");
  const name = en ? edition : {daily:"日报",weekly:"周报",monthly:"月报"}[edition];
  return (
    <div className="calendar" data-open={open} role="group" aria-label={name + (en ? " calendar" : "日历")}>
      <button className="pick-date" aria-expanded={open} onClick={()=>setOpen(!open)}>
        <span>{en?"Browse issues":"选择期刊"}</span><strong>{current}　{open?"⌃":"⌄"}</strong>
      </button>
      <div className="calendar-date" aria-live="polite">
        <span>{en ? (current === dates[0] ? "Latest issue" : "Reading") : current === dates[0] ? "最新一期" : "正在阅读"}</span>
        <strong>{current.slice(-2)}</strong>
        {daily ? <>
          <div>{en ? monthName(current)+" "+y : y+" 年 "+Number(m)+" 月"}</div>
          <div>{en ? new Date(current).toLocaleString("en",{weekday:"long",timeZone:"UTC"}) : "星期"+"日一二三四五六"[new Date(current).getUTCDay()]}</div>
        </> : <div>{monthly ? (en ? monthName(current)+" "+y : y+" 年 "+Number(m)+" 月") :
          en ? y+" · Week "+Number(m.slice(1)) : y+" 年 第 "+Number(m.slice(1))+" 周"}</div>}
      </div>
      <div className="calendar-month">
        <div className="month-controls">
          <button aria-label={(en ? "Previous " : "上")+unit} disabled={page <= pageFor(dates.at(-1),edition)} onClick={() => move(-1)}>‹</button>
          <span aria-live="polite">{heading}</span>
          <span>{en ? countLabel(count,"issue") : count+" 期"}</span>
          <button aria-label={(en ? "Next " : "下")+unit} disabled={page >= pageFor(dates[0],edition)} onClick={() => move(1)}>›</button>
        </div>
        <div className={daily ? "calendar-grid" : "period-grid " + edition}>
          {daily && (en ? ["M","Tu","W","Th","F","Sa","Su"] : [..."一二三四五六日"]).map(w => <span key={w}>{w}</span>)}
          {rows.map(({id, label, range}, i) => {
            const available = dates.includes(id);
            return (
              <button key={id} disabled={!available}
                style={daily && !i ? {gridColumnStart: (new Date(id).getUTCDay()+6)%7+1} : undefined}
                aria-current={id === current ? "date" : undefined}
                aria-label={(daily ? id : year+" "+label) + (available ? " "+name : en ? " Unpublished" : " 未出刊")}
                data-day={daily ? label : undefined} onClick={() => {setOpen(false);onSelect(id);}}>
                {!daily && label}{range && <span>{range}</span>}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
