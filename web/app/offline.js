export async function latestIssues() {
  try {
    const response = await fetch("/api/issues", {signal: AbortSignal.timeout(12000)});
    if (!response.ok) throw Error("daily");
    const data = await response.json();
    try {
      if (data.length) localStorage.setItem("folio.daily", JSON.stringify(data[0]));
    } catch { /* Private storage may be full. */ }
    return {data, offline:false};
  } catch (err) {
    const latest = JSON.parse(localStorage.getItem("folio.daily") || "null");
    if (!latest?.items) throw err;
    return {data:[latest], offline:true};
  }
}

// A script-free document can also be read in Files without an HTTPS origin.
export function download(issue, en) {
  const doc = document.implementation.createHTMLDocument("Folio · "+issue.day);
  doc.documentElement.lang = en ? "en" : "zh-CN";
  const viewport = doc.createElement("meta");
  viewport.name = "viewport";
  viewport.content = "width=device-width,initial-scale=1";
  doc.head.append(viewport);
  const style = doc.createElement("style");
  style.textContent = "body{margin:24px auto;padding:0 5%;max-width:42em;font:17px/1.8 Georgia,serif;color:#39261a;background:#fffaf3;overflow-wrap:anywhere}h2{font-size:21px;line-height:1.5}small,h1{color:#a54400}p{white-space:pre-line}article{border-top:1px solid #ac927d;padding:20px 0}@media(prefers-color-scheme:dark){body{background:#211913;color:#fff3db}small,h1{color:#ffa26a}}";
  doc.head.append(style);
  function add(parent, tag, text) {
    const node = doc.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }
  add(doc.body,"h1","Folio · "+issue.day);
  for (const text of issue.intro || []) add(doc.body,"p",text);
  for (const item of issue.items) {
    const article = add(doc.body,"article","");
    add(article,"small",item.topic);
    add(article,"h2",item.title);
    add(article,"p",item.body);
    if (item.detail) add(article,"p",item.detail);
    for (const [title,url] of item.links) add(article,"small",title+" · "+url+" ");
  }
  const a = document.createElement("a");
  a.download = "Folio-"+issue.day+".html";
  a.href = URL.createObjectURL(new Blob(["<!doctype html><meta charset=utf-8>",doc.documentElement.outerHTML],{type:"text/html;charset=utf-8"}));
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),60000);
}
