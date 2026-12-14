import "@fontsource-variable/source-serif-4/opsz.css";
import "@fontsource-variable/source-serif-4/opsz-italic.css";
import "./style.css";
export const viewport = {width:"device-width", initialScale:1, viewportFit:"cover"};
export const metadata = {manifest:"/manifest.webmanifest", icons:{apple:"/folio-180.png",icon:"/folio-192.png"}, appleWebApp:{capable:true,title:"Folio"}, title: "Folio · AI 与财经" };
export default function Layout({ children }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
