"use client";
import { useState, useEffect } from "react";
import Masthead from "./masthead";
import { topicLabel, countLabel, monthName } from "./locale";
import TabIcon from "./tabicon";
import {latestIssues,download} from "./offline";
import Calendar from "./calendar";
import Review from "./review";
import dynamic from "next/dynamic";
const Market = dynamic(() => import("./market"), { ssr: false });
const modes = ["日报", "周报", "月报", "收藏", "年报"];
const editions = ["daily", "weekly", "monthly", "favorites", "yearly"];
const period = (x, m) => [x.day, x.week, x.day.slice(0, 7), "全部"][m];
const key = (i) => i.title + "|" + (i.links[0]?.[1] || "");

function weekRange(id, en) {
  const [year, week] = id.split("-W").map(Number);
  const fourth = new Date(Date.UTC(year, 0, 4));
  const monday = 4 - (fourth.getUTCDay() + 6) % 7 + (week - 1) * 7;
  const format = (offset) => {
    const day = new Date(Date.UTC(year, 0, monday + offset));
    if (en) return monthName(day.toISOString()) + " " + day.getUTCDate();
    return (day.getUTCMonth() + 1) + " 月 " + day.getUTCDate() + " 日";
  };
  return format(0) + " — " + format(6);
}

export default function Reader() {
  const [en, setEn] = useState(false);
  const [offline,setOffline] = useState(false);
  const [dark, setDark] = useState(false);
  const [full, setFull] = useState(false);
  const [archive, setArchive] = useState({weekly:{}, monthly:{}, yearly:{}});
  const [savedItems, saveItems] = useState([]);
  const [issues, set] = useState([]),
    [mode, M] = useState(0),
    [date, D] = useState(""),
    [topic, T] = useState("全部");
  const [query, Q] = useState(""),
    [stars, S] = useState([]),
    [status, msg] = useState("正在读取晨报…");
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    if (params.has("year")) M(4);
    else if (params.has("month")) M(2);
    else if (params.has("week")) M(1);
    D(params.get("year") || params.get("month") || params.get("week") || params.get("date") || "");
    setFull(localStorage.readingMode === "full");
    S(JSON.parse(localStorage.stars || "[]"));
    setEn(localStorage.language === "en");
    setDark(localStorage.theme ? localStorage.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
    if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js").catch(()=>{});
    saveItems(JSON.parse(localStorage.savedArticles || "[]"));
    Promise.all([latestIssues(), fetch("/api/archive",{signal:AbortSignal.timeout(12000)})
      .then(r=>r.json()).catch(()=>({weekly:{},monthly:{},yearly:{}}))])
      .then(([{data,offline}, reports]) => {
        if (offline) {setOffline(true);M(0);D("");}
        setArchive(reports);
        // Migrate older URL-only bookmarks while their source edition is available.
        const ids = new Set(JSON.parse(localStorage.stars || "[]"));
        if (ids.size) {
          const all = [...JSON.parse(localStorage.savedArticles || "[]"),
            ...data.flatMap(x=>x.items.map(i=>({...i,day:x.day}))),
            ...Object.values(reports).flatMap(all=>Object.values(all).flatMap(x=>x.selected ?? x.items))];
          const copies = [...new Map(all.filter(i=>ids.has(key(i))).map(i=>[key(i),i])).values()];
          saveItems(copies);
          try {localStorage.savedArticles=JSON.stringify(copies);} catch { /* storage full */ }
        }
        if (!data.length && !params.size) M(1);
        set(data);
        msg("暂无已发布的晨报");
      })
      .catch(() => msg("未能读取晨报，请刷新重试"));
  }, []);
  useEffect(() => {
    document.body.classList.toggle("dark", dark);
    document.documentElement.lang = en ? "en" : "zh-CN";
    document.title = en ? "Folio · AI & Finance" : "Folio · AI 与财经";
  }, [en, dark]);
  if (!issues.length && !Object.keys(archive.weekly).length && !Object.keys(archive.monthly).length && !Object.keys(archive.yearly).length) return <main>{en ? ({
    "正在读取晨报…": "Loading issues…",
    "暂无已发布的晨报": "No issues published yet.",
    "未能读取晨报，请刷新重试": "Could not load issues. Please refresh."
  })[status] : status}</main>;
  const reports = archive[editions[mode]] ?? {};
  const dates = mode === 0 ? issues.map(x=>x.day) : mode === 3 ? ["全部"] : Object.keys(reports).sort().reverse();
  const current = dates.includes(date) ? date : dates[0] ?? "";
  function selectIssue(id) {
    D(id);
    T("全部");
    history.replaceState(history.state, "", "?" + ["date","week","month","","year"][mode] + "=" + id);
  }
  const group = issues.filter((x) => query || period(x, mode) === current);
  const recap = query ? null : reports[current];
  const library = query || mode === 3 ? [
    ...Object.values(archive).flatMap(all=>Object.values(all).flatMap(x=>x.selected ?? x.items)),
    ...savedItems
  ] : [];
  const seen = new Set(),
    items = (recap?.selected ?? recap?.items ?? [
      ...group.flatMap(x=>x.items.map(i=>({...i,day:x.day}))),
      ...library,
    ])
      .filter((i) => {
        const id = key(i);
        if (
          seen.has(id) ||
          (mode === 3 && !stars.includes(id)) ||
          !("" + i.title + i.body + i.topic + topicLabel(i.topic, en))
            .toLowerCase()
            .includes(query.toLowerCase())
        )
          return false;
        seen.add(id);
        return true;
      });
  const topics = [...new Set(items.map((i) => i.topic))];
  const visible = items.filter((i) => topic === "全部" || topic === i.topic);
  if (mode === 0 && !query && topic === "全部") {
    const leads = topics.map(t => items.find(i => i.topic === t));
    visible.sort((a,b) => Number(leads.includes(b)) - Number(leads.includes(a)));
  }
  const highlights = group[0]?.intro ?? [];
  const available = items.filter(i=>stars.includes(key(i)));
  function storeBookmarks(next, additions) {
    const copies = [...new Map([...savedItems,...additions].filter(i=>next.includes(key(i))).map(i=>[key(i),i])).values()];
    try {localStorage.savedArticles = JSON.stringify(copies);} catch { /* preserve bookmark IDs */ }
    saveItems(copies);
  }
  function star(i) {
    const id = key(i),
      next = stars.includes(id)
        ? stars.filter((s) => s !== id)
        : [...stars, id];
    localStorage.stars = JSON.stringify(next);
    storeBookmarks(next, [...available,i]);
    S(next);
  }
  function story(i, n) {
    const saved = stars.includes(key(i));
    return (
      <article id={"story-"+n} key={key(i)}>
        <div className="flex justify-between items-center">
          <small>
            {String(n + 1).padStart(2, "0")}　{topicLabel(i.topic,en)}　·　{i.day}
          </small>
          <button
            aria-label={en ? (saved ? "Remove bookmark" : "Bookmark article") : saved ? "取消收藏" : "收藏文章"}
            aria-pressed={saved}
            onClick={() => star(i)}
          >
            {saved ? "★" : "☆"}
          </button>
        </div>
        <h3>{i.title}</h3>
        <details>
          <summary>
            {i.body.split("。")[0]}
            {i.body.includes("。") ? "。" : ""}
          </summary>
          <p>
            {i.body.slice(
              i.body.indexOf("。") < 0
                ? i.body.length
                : i.body.indexOf("。") + 1,
            )}
          </p>
          {i.detail && <p>{i.detail}</p>}
        </details>
        {i.links.map(([title, url], j) => (
          <a key={j} href={url} title={title} target="_blank" rel="noreferrer">
            {new URL(url).hostname.replace(/^www\./, "")} ↗　
          </a>
        ))}
      </article>
    );
  }
  const cover = !query && current && mode < 3 && topic === "全部";
  return (
    <main data-edition={editions[mode]}>
      <Masthead en={en} dark={dark}
        toggleLanguage={() => {
          localStorage.language = en ? "zh-CN" : "en";
          setEn(!en);
        }}
        toggleTheme={() => {
          localStorage.theme = dark ? "light" : "dark";
          setDark(!dark);
        }} />
      <div className="editions flex flex-wrap justify-between gap-2 my-5">
        <div className="edition-tabs" role="navigation" aria-label={en?"Editions":"刊物"}>
        {[0,1,2,4,3].map(j => (
          <button
            key={j}
            aria-current={j === mode}
            onClick={() => {
              history.replaceState(history.state, "", location.pathname + (["","?week=","?month=","","?year="][j]));
              window.scrollTo(0,0);
              M(j);
              D("");
              T("全部");
              Q("");
            }}
          >
            <TabIcon mode={[0,1,2,4,3].indexOf(j)}/>
            {en ? ["Daily","Weekly","Monthly","Saved","Annual"][j] : modes[j]}
          </button>
        ))}
        </div>
        <input
          type="search"
          placeholder={en ? "Search all issues" : "搜索全部期刊"}
          aria-label={en ? "Search all issues" : "搜索全部期刊"}
          value={query}
          onChange={(e) => {
            Q(e.target.value);
            T("全部");
          }}
        />
      </div>
      {offline && <div className="offline-note" role="status">{en?"Offline copy":"正在阅读离线副本"} · {issues[0].day} <button onClick={()=>location.reload()}>{en?"Retry":"重新连接"}</button></div>}
      <header className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <small className="eyebrow">
            {en ? (query ? "ALL ISSUES" : [
              "DAILY   /   " + current.replaceAll("-", " · "),
              "WEEKLY   /   " + current,
              "MONTHLY   /   " + current,
              "PERSONAL ARCHIVE", "ANNUAL   /   " + current
            ][mode]) : query ? "跨期检索" : mode === 1 ? "WEEKLY   /   " + current.slice(0, 4) + " 年 第 " + Number(current.slice(-2)) + " 周" :
              mode === 2 ? "MONTHLY   /   " + current.slice(0,4) + " 年 " + Number(current.slice(5)) + " 月" : mode === 0 ? "DAILY   /   " + current.replaceAll("-", " · ") : mode === 4 ? "ANNUAL   /   " + current : "PERSONAL ARCHIVE"}
          </small>
          <h1>
            {en ? (query ? "Search Results" : <>
              <span>{["Morning","Weekly","Monthly","My","Annual"][mode]}</span>{" "}
              {["Brief","Review","Review","Bookmarks","Review"][mode]}
            </>) : query ? "搜索结果"
              : mode < 2 ? <><span>{mode ? "一周" : "早安"}</span>{mode ? "回望" : "晨报"}</> : mode === 2 ? <><span>月度</span>回顾</> : mode === 4 ? <><span>年度</span>特刊</> : <><span>我的</span>收藏</>}
          </h1>
          {!query && mode === 2 && (
            <div className="week-range">
              {en ? <>
                {recap?.partial ? "Through " + recap.end : "Full month"} · {countLabel(recap?.weeks?.length ?? 0, "weekly issue")}
                {recap && " / " + countLabel(recap.sourceCount, "report")}
              </> : <>{recap?.partial ? "月中更新 · 截至 " + recap.end : "自然月回顾"}　·　收录 {recap?.weeks?.length ?? 0} 期周报
              {recap && "　/　" + recap.sourceCount + " 条周报精选"}</>}
            </div>
          )}
          {!query && mode === 1 && (
            <div className="week-range">{weekRange(current,en)} · {en ? "" : "收录 "}{recap?.days.length ?? group.length} / 7 {en ? "issues" : "期晨报"}</div>
          )}
        </div>
        {!query && current && mode < 3 && (
          <Calendar key={current} edition={editions[mode]} en={en} dates={dates}
            current={current} onSelect={selectIssue} />
        )}
        {!query && mode === 4 && dates.map(y=><button key={y} aria-current={current===y} onClick={()=>selectIssue(y)}>{y}</button>)}
      </header>
      {mode===0 && current && !query && <button className="save-issue" onClick={()=>download(group[0], en)}>↓　{en?"Download offline copy":"下载离线版"} · {current}</button>}
      {!query && mode === 4 ? <div className="annual">
        {!recap ? <aside><small>ANNUAL REVIEW · 2026</small>
          <p>{en ? "The first annual review will appear after December closes." : "首期年报将在 12 月月报定稿后发布。"}</p>
          {Object.keys(archive.monthly).sort().map(m=><a key={m} href={"?month="+m}>{m} ↗　</a>)}
        </aside> : <>
          <div className="reading-bar">
            <div>{[false,true].map(v=><button key={String(v)} aria-pressed={full===v}
              onClick={()=>{setFull(v);localStorage.readingMode=v?"full":"brief";}}>
              {v ? (en?"Full edition":"完整版") : (en?"Brief":"精华版")}</button>)}</div>
            {recap.months.length} / 12 {en?"months":"个月"} · {recap.months[0]} — {recap.months.at(-1)}
          </div>
          <div className="front-page"><aside><small>{en?"Year in review":"年度回顾"}</small>
            {recap.intro.map((x,n)=><p key={n}>{x}</p>)}</aside>
            <div className="sidebar">{recap.chart.length>0 && <Market en={en} annual month points={recap.chart} baseline={recap.baseline}/>}</div>
          </div>
          {full && <><h2 className="section-title">{en?"Key events":"年度大事"}</h2>
            <div className="stories">{items.map(story)}</div>
            <h2 className="section-title">{en?"Timeline":"逐月回顾"}</h2>
            <div className="stories">{recap.timeline.map((i,n)=>story(i,n+items.length))}</div></>}
        </>}
      </div> : !query && mode < 3 && !current ? <p>{en?"No issues yet":"暂无已发布的期刊"}</p> : !query && (mode === 1 || mode === 2) ?
        <Review weeks={archive.weekly} key={current} {...{recap, items, group, story, Market, full, en}} monthly={mode === 2}
          change={value => {
            setFull(value);
            localStorage.readingMode = value ? "full" : "brief";
          }} /> : <>
      <section className="flex flex-wrap gap-x-6">
        <span><strong>{items.length}</strong> {en ? "Articles" : "条收录"}</span>
        <span><strong>{topics.length}</strong> {en ? "Sections" : "个栏目"}</span>
        <span>
          <strong>{
            new Set(
              items.flatMap((i) => i.links.map((l) => new URL(l[1]).hostname)),
            ).size
          }</strong>{" "}
          {en ? "Sources" : "个来源站点"}
        </span>
      </section>
      {cover && (
        <div className="front-page">
          <aside>
            <small>{en ? "Top Stories" : "本期头条"}</small>
            {highlights.length ? highlights.slice(0, 3).map((t, n) => (
              <p key={n}>{t}</p>
            )) : items.slice(0, 3).map(i => <p key={key(i)}>{i.title}</p>)}
          </aside>
          <div className="sidebar">
            {mode === 0 && <div className="quick">
              <small>{en ? "Around the Sections" : "栏目速览"}</small>
              {topics.map(t => {
                const item = items.find(x => x.topic === t);
                return <button key={t} onClick={() => T(t)}>
                  <span>{topicLabel(t,en)}　↗</span>{item.title}
                </button>;
              })}
            </div>}
            <div className="contents">
              <small>{en ? "Contents" : "本期目录"}</small>
              {topics.map((t) => (
                <button key={t} onClick={() => T(t)}>
                  {topicLabel(t,en)}<span>{items.filter(i => i.topic === t).length}{en ? "" : " 条"}　↗</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
      <div className="flex flex-wrap gap-1 py-4">
        {["全部", ...topics].map((t) => (
          <button key={t} aria-current={topic === t} onClick={() => T(t)}>
            {topicLabel(t,en)}
          </button>
        ))}
      </div>
      {visible.length ? (
        cover && visible.length > 3 ? <>
          <h2 className="section-title">{en ? "In Focus" : "重点阅读"}</h2>
          <div className="stories">{visible.slice(0,3).map(story)}</div>
          <h2 className="section-title">{en ? "News in Brief" : "更多快讯"}</h2>
          <div className="stories brief-list">{visible.slice(3).map((i,n) => story(i,n+3))}</div>
        </> : <div className="stories">{visible.map(story)}</div>
      ) : (
        <p>
          {en ? (mode === 3 ? "Select the star beside an article to save it in this browser." : "No matching articles.") : mode === 3
            ? "点击文章旁的星号，收藏将保存在当前浏览器。"
            : "没有匹配的文章"}
        </p>
      )}
      </>}
      <footer>Folio　 /　{en ? "Private edition · Bookmarks are saved in this browser only" : "私人阅读版　 ·　 收藏仅保存在当前浏览器"}</footer>
    </main>
  );
}
