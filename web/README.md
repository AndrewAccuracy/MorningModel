# Folio · 私人阅读器

[中文快速开始](../README.zh-CN.md) · [English quickstart](../README.md)

## 本机部署

按主 README 安装依赖、生成日报并构建静态页面。在仓库根目录运行以下命令，即可访问 [本机阅读器](http://127.0.0.1:8080)。

```sh
web/.venv/bin/python -m uvicorn web.server:app --host 127.0.0.1 --port 8080
```

修改前端后重新运行 `sh web/build.sh`，它会同时生成离线资源清单。新刊物只需刷新网页。修改 Python 服务后需重启。

## macOS 登录启动与手机访问

先停止上面的临时服务，避免占用同一个端口。运行 `web/.venv/bin/python web/install.py` 默认只安装本机服务。若要额外绑定局域网或 Tailscale 接口，在 `web/interfaces.local.json` 中填写这台机器实际分配到的地址。以下为示例，可删除不用的字段。

```json
{"lan":"192.168.1.20","tail":"100.64.0.20"}
```

保存后重新运行安装命令。手机连接对应网络，访问 `http://设备地址:8080`。也可只启动本机服务，使用已配置的 Tailscale Serve 转发到 `http://127.0.0.1:8080`。请勿将无登录验证的阅读器公开到互联网。

删除 JSON 字段不会注销已安装的服务。停用某个接口时将以下命令中的 `lan` 替换为对应的 `local`、`lan` 或 `tail`。

```sh
launchctl bootout gui/$(id -u)/com.hy.morningmodel.reader.lan
mv ~/Library/LaunchAgents/com.hy.morningmodel.reader.lan.plist ~/.Trash/
```

## 阅读和离线

- Safari 的“分享 → 添加到主屏幕”可创建 Folio 入口。固定使用同一个地址，便于保留收藏和阅读模式。
- 最新一期日报保存在浏览器本地。HTTPS 或本机回环地址可启用 Service Worker。普通局域网 HTTP 地址建议提前下载独立 HTML 文件。
- `/api/issues` 提供近期日报，`/api/archive` 独立读取周报、月报和年报。全站搜索在浏览器完成。
