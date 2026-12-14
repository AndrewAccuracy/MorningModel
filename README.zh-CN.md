# MorningModel · Folio

**[English](README.md)** · [阅读器部署](web/README.md) · [模型与邮件配置](docs/configuration.zh-CN.md) · [开源许可](LICENSE)

MorningModel 从订阅源和原始报道中整理中文晨报，覆盖 AI 产业、研究与安全、中国经济和全球金融。**Folio** 是配套的私人阅读网站。你可以先读五件大事，再展开专题、查看市场走势，或沿着引用回到原文。

<p align="center">
  <img src="docs/assets/folio-reader.png" width="76%" alt="桌面版晨报，包含日历、头条与栏目速览">
  <img src="docs/assets/folio-mobile.png" width="20%" alt="手机深色模式及底部导航">
</p>

*截图使用示例文案。中英文切换只改变界面，文章语言由生成时的配置决定。*

## 从一天读到一年

| 刊物 | 内容与来源 | 保留时间 |
| --- | --- | --- |
| 日报 | 从原始报道选出要闻，可展开详情、查阅来源 | 最近 31 个自然日 |
| 周报 | 汇总日报，按栏目精选，追踪事件进展与纳指周线 | 最近 8 期 |
| 月报 | 按日期整理周报精选，串联月度专题与市场变化 | 最近 12 期 |
| 年报 | 从定稿月报提炼年度事件，按月回顾 | 永久保留 |

周报和月报的精华版、完整版共用同一批材料。切换模式和搜索存档都不会调用模型。跨月周报按入选条目的日期拆分，纳斯达克综合指数图表取决于 [FRED 数据](https://fred.stlouisfed.org/series/NASDAQCOM)的可用性。

## 本地运行

准备 Python 3.13 以上版本、uv、Node.js 22 LTS 或更新版本、npm 和系统库 libmagic。macOS 可运行 `brew install libmagic`。以下命令均在项目根目录执行。

```sh
uv sync --frozen
uv run playwright install chromium
cp -n .env.local.example .env.local
```

在 `.env.local` 填入 OpenAI、DeepSeek 或 Gemini 中一个服务商的密钥。生成前可查看[模型配置](docs/configuration.zh-CN.md)和[栏目订阅源](collections/)。生成过程会访问外部服务，可能产生费用。

```sh
MORNINGMODEL_WEB_ONLY=1 ./run.sh
uv venv web/.venv
uv pip install --python web/.venv/bin/python -r web/requirements.txt
npm ci --prefix web
sh web/build.sh
web/.venv/bin/python -m uvicorn web.server:app --host 127.0.0.1 --port 8080
```

打开[本机 Folio](http://127.0.0.1:8080)。第一条命令会生成正式日报，关闭本次邮件投递。网页读取 `outputs/digests/` 下的正式稿。只想预览时可运行 `sh scripts/preview_run.sh`，结果保存在 `outputs/previews/`，不会进入阅读器。

## 发布与存储

| 命令 | 用途 |
| --- | --- |
| `.venv/bin/python scripts/publish_week.py --web` | 生成当前 ISO 周的网页版周报，不发邮件 |
| `.venv/bin/python scripts/publish_month.py` | 刷新月报，检查并生成符合条件的年报 |
| `.venv/bin/python scripts/cleanup_old_data.py --tiered --temp-days 14 --dry-run` | 预览清理范围，不删除数据 |
| `.venv/bin/python -m pytest` | 运行 Python 测试 |

macOS 可使用 `.venv/bin/python scripts/install_publications.py` 安装或替换当前用户的定时任务。系统时区需为上海。日报每天 06:00 运行，周报每周日 20:00 运行，月报每天 09:00 刷新。首期年报覆盖 2026 年 10 至 12 月，后续年度需集齐 12 期定稿月报。

清理前会检查上一级报告是否已收录对应材料。编辑快照满 24 小时后压缩，保留 14 天，生成的预览保留 7 天。正式刊物、历史记录、密钥和本机地址均留在本地。

## 手机阅读

网站没有登录验证，请仅在本机或可信私有网络使用。[部署指南](web/README.md)介绍局域网与 Tailscale 访问方式。收藏和阅读偏好按浏览器与访问地址分别保存。通过“下载离线版”保存的 HTML 可以断网阅读。离线重新启动网站需要浏览器支持安全来源，并已成功在线访问。

## 项目导航

- [编辑与复核规则](docs/editorial-policy.md)、[订阅源目录](docs/rss_sources.md)
- [Python 生成流程](src/better_morning/)、[发布脚本](scripts/)、[Next.js 阅读器](web/)
- [维护指南](docs/maintenance.md)、[测试清单](docs/test_checklist.md)

基于 [00sapo/better-morning](https://github.com/00sapo/better-morning) 改造，沿用 [GPL-3.0 许可](LICENSE)。字体见 [Source Serif 4 许可](web/public/source-serif-4-LICENSE.txt)。
