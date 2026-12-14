import {readFileSync,writeFileSync,readdirSync} from "node:fs";
const build = readFileSync(".next/BUILD_ID","utf8").trim();
const files = readdirSync("out/_next/static",{recursive:true})
  .filter(path=>/\.(js|css|woff2)$/.test(path)).map(path=>"/_next/static/"+path);
files.push("/", "/manifest.webmanifest", "/folio-180.png","/folio-192.png","/folio-512.png");
writeFileSync("out/sw.js", "const version="+JSON.stringify("folio-"+build)+", files="+JSON.stringify(files)+";\n"+readFileSync("worker.js","utf8"));
