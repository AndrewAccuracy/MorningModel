# MorningModel · Folio

**[English](README.md)** · [阅读器部署](web/README.md) · [模型与邮件配置](docs/configuration.zh-CN.md) · [开源许可](LICENSE)

**每天读新消息，周末看进展，月底回头验证。**

MorningModel 将 AI 产业、研究与安全、中国经济、全球金融四个栏目的报道整理成中文刊物。Folio 是它的私人阅读器。你可以在手机上读完今晨头条，周末用电脑对照上周的说法，再从月报追到原始报道。

[免密钥试读](#demo) · [周报与月报](#tour) · [编辑流程](#editorial) · [本地运行](#setup) · [常见问题](#faq)

<p align="center">
  <img src="docs/assets/folio-reader.png" width="76%" alt="桌面版晨报，包含日历、头条与栏目速览">
  <img src="docs/assets/folio-mobile.png" width="20%" alt="手机深色模式及底部导航">
</p>

*截图使用示例文案。中英文切换只改变界面，文章语言由生成时的配置决定。*

<a id="demo"></a>

## 先试读一份演示刊

在项目根目录执行以下命令。需要 Node.js 22 LTS 或更新版本、npm 和 Python 3。演示只读取内置虚构数据，不需要模型密钥、邮件账号或正式存档。

```sh
npm ci --prefix web
sh web/build.sh
python3 web/demo.py
```

打开 [演示周报](http://127.0.0.1:8081/?week=2026-W50)，再进入 [演示月报](http://127.0.0.1:8081/?month=2026-12) 切换到「完整版」。试着搜索「翻译」，给一条新闻加星，然后打开「收藏」。按 Ctrl+C 停止演示服务。

<a id="tour"></a>

## 同一条新闻，隔一个月再读

**周报 · 先看五件大事。** 假设一款离线翻译模型刚刚开放下载。厂商公布了安装包大小，旧手机能不能连续跑一小时，发布说明里却没写。周报把这个问题留给后续报道。右侧可以查看同一周的纳指收盘走势、区间高低点和原始数据入口。

[![周报精华版，左栏为本周要闻，右栏为纳指图表](docs/assets/folio-week.png)](docs/assets/folio-week.png)

**月报 · 看哪些疑问有了答案。** 第一批耗电记录出现了，但测试设备和屏幕亮度仍有差异。「跨期追踪」把上月的说法和本月的证据并排放在一起。点击日期旁的来源就能核对原文。

[![月报完整版，专题下方对照上月与本月的进展](docs/assets/folio-month.png)](docs/assets/folio-month.png)

*以上为演示截图，行情、事件和来源链接均为示例。正式刊物中的专题、跨期对照和观察问题随可用材料变化。*

| 阅读场景 | 打开哪里 | 可以做什么 |
| --- | --- | --- |
| 通勤时快速浏览 | 日报 | 选日期、展开单条新闻、收藏或下载整期 |
| 周末补读 | 周报精华版 | 浏览五件大事与市场图表，按需展开完整版 |
| 追踪长期变化 | 周报或月报完整版 | 通过目录跳转到专题、跨期追踪、分类精选和下期观察 |
| 回顾全年 | 年度特刊 | 查看年度要闻、逐月时间线及有数据的交易日走势 |

## 从一天读到一年

| 刊物 | 内容与来源 | 保留时间 |
| --- | --- | --- |
| 日报 | 从原始报道选出要闻，可展开详情、查阅来源 | 最近 31 个自然日 |
| 周报 | 汇总日报，按栏目精选，追踪事件进展与纳指周线 | 最近 8 期 |
| 月报 | 按日期整理周报精选，串联月度专题与市场变化 | 最近 12 期 |
| 年报 | 从定稿月报提炼年度事件，按月回顾 | 永久保留 |

周报和月报的精华版、完整版共用同一批材料。切换模式和搜索存档都不会调用模型。跨月周报按入选条目的日期拆分，纳斯达克综合指数图表取决于 [FRED 数据](https://fred.stlouisfed.org/series/NASDAQCOM)的可用性。

<a id="editorial"></a>

## 一条报道怎样入选

```mermaid
flowchart LR
  A[RSS + Search] --> B[Source articles]
  B --> C[Event review]
  C --> D[Daily]
  D --> W[Weekly]
  W --> M[Monthly]
  M --> Y[Annual]
  D --> R[Folio]
  W --> R
  M --> R
  Y --> R
```

1. **发现线索。** [栏目配置](collections/)定义关注范围。编辑流程结合 RSS 和独立搜索，回到原文读取内容。
2. **按事件整理。** 从报道中提取对象、行动、日期和证据。同一公司发布产品、第三方复测、厂商修正说法，可能是三个不同进展。
3. **检查证据。** [事件编辑器](src/better_morning/editorial/event_editor.py)核对引句、复查合并与落选决定，再检查草稿。审计快照可供本地回放。模型仍可能误读材料，关键结论请回到原文确认。
4. **跨期汇总。** [周报](scripts/publish_week.py)从已发布日报选材，[月报](scripts/publish_month.py)读取带日期的周报精选，[年报](scripts/period_archive.py)使用定稿月报。较早的原稿过期后，仍能从保留的综述查阅入选内容和来源。

### 按自己的兴趣调整

| 想调整什么 | 从哪里开始 |
| --- | --- |
| 增减新闻来源 | [AI 产业](collections/ai_news.toml) · [研究与安全](collections/ai_research_safety.toml) · [中国经济](collections/china_economy.toml) · [全球金融](collections/finance_news.toml) |
| 调整模型与核验预算 | [config.toml](config.toml) 中的 `editorial_settings` 和 `llm_settings` |
| 改阅读界面 | [页面与搜索](web/app/page.jsx) · [日历](web/app/calendar.jsx) · [精华版与完整版](web/app/review.jsx) · [行情图](web/app/market.jsx) |

<a id="setup"></a>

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

<a id="faq"></a>

## 常见问题

**在本机部署，哪些数据还会离开设备？** 采集会请求来源网站，生成会向配置的模型服务提交处理所需的材料。演示版不运行采集与生成。正式版的历史文件、收藏和编辑快照不会随 Git 上传。

**每天会花多少额度？** 取决于候选文章数量、正文长度、模型和重试次数。`max_model_calls_per_day` 限制受预算管理的调用次数，实际费用还受输入输出量影响。打开已生成的刊物不会重新生成内容。

**为什么日历有空白，或者没有跨期对照？** 未出刊的日期没有可打开的日报。对照需要两期中都能找到同一议题的依据。新部署可先看演示刊，再逐步积累自己的存档。

## 项目导航

- [编辑与复核规则](docs/editorial-policy.md)、[订阅源目录](docs/rss_sources.md)
- [Python 生成流程](src/better_morning/)、[发布脚本](scripts/)、[Next.js 阅读器](web/)
- [维护指南](docs/maintenance.md)、[测试清单](docs/test_checklist.md)

基于 [00sapo/better-morning](https://github.com/00sapo/better-morning) 改造，沿用 [GPL-3.0 许可](LICENSE)。字体见 [Source Serif 4 许可](web/public/source-serif-4-LICENSE.txt)。
