// Cache the shell only. The reader keeps one daily issue in localStorage.
self.addEventListener("install", event => event.waitUntil(
  caches.open(version).then(cache=>cache.addAll(files))
));
self.addEventListener("activate",event=>event.waitUntil((async()=>{
  for(const name of await caches.keys())
    if(name.startsWith("folio-") && name!==version) await caches.delete(name);
  await self.clients.claim();
})()));
self.addEventListener("fetch",event=>{
  const req=event.request,url=new URL(req.url);
  if(req.method!=="GET" || url.origin!==location.origin) return;
  if(req.mode==="navigate" && url.pathname==="/"){
    event.respondWith(fetch(req).catch(()=>caches.match("/")));
  } else if(files.includes(url.pathname) && url.pathname!=="/"){
    event.respondWith(caches.match(req).then(hit=>hit||fetch(req)));
  }
});
