import { topicLabel, countLabel } from "./locale";
function Sources({ item }) {
  const sources = item.sources ?? item.links.map(([title,url]) => ({title,url,day:item.day}));
  return <div className="references">
    {sources.map(({day,url,title},n) =>
      <a key={n} href={url} target="_blank" rel="noreferrer" title={title}>
        {day.slice(5)} · {new URL(url).hostname.replace(/^www\./,"")} ↗
      </a>)}
  </div>;
}

export default function Review({weeks, recap, items, group, story, Market, full, change, monthly, en}) {
  const period = monthly ? "month" : "week";
  const unit = monthly ? "月" : "周";
  const {five, features = [], tracking = [], watch = []} = recap?.reading ?? {};
  const leads = five ?? (recap?.items ?? items).slice(0,5);
  // Estimate the initially visible text. Optional expanded source material varies by reader.
  const reading = full ? [...leads, ...features, ...tracking, ...watch,
    ...items.map(i => ({title:i.title, body:i.body.split("。")[0]}))] : leads;
  const minutes = Math.ceil(reading.reduce((sum,i) =>
    sum + i.title.length + (i.body ?? i.before + i.after).length, 0) / 400) + (recap?.chart?.length ? 1 : 0);
  const sections = monthly && recap ? ["月度主题"] : [...new Set(items.map(x=>x.topic))];
  const next = en ? (monthly && recap?.partial ? "What to Watch" : "Next " + period) : monthly && recap?.partial ? "后续观察" : "下"+unit+"观察";
  const chapters = [
    ...(features.length ? [["features",en ? "Features" : "深度专题",features.length]] : []),
    ...(tracking.length ? [["tracking",en ? "Follow-ups" : "跨期追踪",tracking.length]] : []),
    ...sections.map((t,n)=>["group-"+n,topicLabel(t,en),monthly && recap ? items.length : items.filter(i=>i.topic===t).length]),
    ...(watch.length ? [["watch", next, watch.length]] : [])
  ];
  function expand() {
    change(true);
    requestAnimationFrame(()=>document.getElementById(chapters[0]?.[0])?.scrollIntoView());
  }
  return <div className="review">
    <div className="reading-bar">
      <div role="group" aria-label={en ? "Reading mode" : "阅读模式"}>
        <button aria-pressed={!full} onClick={()=>change(false)}>{en ? "Brief" : "精华版"}</button>
        <button aria-pressed={full} onClick={()=>change(true)}>{en ? "Full edition" : "完整版"}</button>
      </div>
      {en ? <span>{minutes} min · {!recap ? "Daily archive · No review yet" : full ?
        [countLabel(items.length,monthly ? "theme" : "selection"), features.length && countLabel(features.length,"feature"),
          tracking.length && countLabel(tracking.length,"follow-up")].filter(Boolean).join(" · ")
        : countLabel(leads.length,"highlight")+" · Markets"}</span> : <span>约 {minutes} 分钟　·　{!recap ? "日报存档 · 尚无独立回顾" : full ?
        [items.length+(monthly?" 个主题":" 条精选"), features.length && features.length+" 篇专题",tracking.length && tracking.length+" 组追踪"].filter(Boolean).join("　·　")
        : leads.length+" 件大事　·　市场回顾"}</span>}
    </div>
    <div className="front-page">
      <div>
        <h2 className="section-title">{en ? (recap ? (monthly ? "Monthly Highlights" : "Weekly Highlights") : "From the Archive") : recap ? "本"+unit+"要闻" : "存档精选"}</h2>
        {leads.map((item,n)=><div className="review-lead" key={n}>
          <span>{String(n+1).padStart(2,"0")}</span>
          <div><h3>{item.title}</h3><p>{item.body}</p><Sources item={item}/></div>
        </div>)}
      </div>
      <div className="sidebar">
        {recap?.chart?.length ? <Market en={en} points={recap.chart} month={monthly} baseline={recap.baseline}/> :
          <p>{en ? "Nasdaq data unavailable this "+period : "本"+unit+"纳指收盘数据暂缺"}</p>}
        {full ? <div className="contents">
          <small>{en ? "Contents" : "完整版目录"}</small>
          {chapters.map(([id,title,count])=><button key={id} onClick={()=>document.getElementById(id).scrollIntoView()}>
            {title}<span>{count}　↘</span>
          </button>)}
        </div> : <div className="preview-depth">
          <small>{en ? "Further Reading" : "延伸阅读"}</small>
          {features.map((f,n)=><p key={n}>{f.title.replace(/^专题[一二三四五0-9]+[：:]\s*/, "")}</p>)}
          <button onClick={expand}>{en ? "Full edition ↓" : "展开完整版　↓"}</button>
        </div>}
        <div className="day-links">
          {monthly ? recap?.weeks?.filter(w=>weeks[w]).map(w=><a key={w} href={"?week="+w}>{w} ↗</a>) : group.map(x=><a key={x.day} href={"?date="+x.day}>{x.day.slice(5)} {en ? "Daily" : "晨报"} ↗</a>)}
        </div>
      </div>
    </div>
    {full && <>
      {features.length > 0 && <div id="features">
        <h2 className="section-title">{en ? "Features" : "深度专题"}</h2>
        {features.map((f,n)=><div className="feature" key={n}>
          <h3>{f.title.replace(/^专题[一二三四五0-9]+[：:]\s*/, "")}</h3>
          <div><p>{f.body}</p><Sources item={f}/></div>
        </div>)}
      </div>}
      {tracking.length > 0 && <div id="tracking">
        <h2 className="section-title">{en ? "Follow-ups" : "跨期追踪"}</h2>
        {tracking.map((item,n)=><div className="comparison" key={n}>
          <h3>{item.title}</h3>
          <div className="stories">
            <div><small>{en ? "Last "+period : "上"+unit}</small><p>{item.before}</p></div>
            <div><small>{en ? "This "+period : "本"+unit}</small><p>{item.after}</p></div>
          </div>
          <Sources item={item}/>
        </div>)}
      </div>}
      {sections.map((t,n)=><div key={t} id={"group-"+n}>
        <h2 className="section-title">{topicLabel(t,en)}</h2>
        <div className="stories brief-list">
          {items.filter(i=>monthly && recap || i.topic===t).map(i=>story(i,items.indexOf(i)))}
        </div>
      </div>)}
      {watch.length > 0 && <div id="watch">
        <h2 className="section-title">{next}</h2>
        <div className="stories">{watch.map((item,n)=><article key={n}>
          <h3>{item.title}</h3><p>{item.body}</p><Sources item={item}/>
        </article>)}</div>
      </div>}
    </>}
    <button className="read-again" onClick={()=>{if(!full) expand(); else document.querySelector(".reading-bar").scrollIntoView();}}>
      {en ? (full ? "Back to reading mode ↑" : "Read full edition ↓") : full ? "回到阅读模式　↑" : "继续阅读完整版　↓"}
    </button>
  </div>;
}
