# 代码结构与维护指南

本轮整理日期：2026-11-16。项目是单进程 Python 晨报任务，保留现有抓取、摘要和投递方案，按职责归类。

## 代码放在哪里

```text
src/
├── main.py                       # 兼容原有执行命令的小入口
└── better_morning/
    ├── __main__.py               # python -m better_morning
    ├── main.py                   # 所有栏目编排、汇总、投递和历史提交
    ├── pipeline.py               # 单个栏目的抓取 → 筛选 → 抽取 → 摘要
    ├── models.py                 # 共用 Article 数据模型，不依赖网络抓取
    ├── config.py                 # 配置模型、栏目合并与环境变量覆盖
    ├── storage.py                # 本地晨报、预览路径与成对输出
    ├── article_utils.py          # 来源、标题、主题等共用文本工具
    ├── prompt_security.py        # 不可信文本和模型输出处理
    ├── sources/                  # 获取原始资料
    │   ├── rss_fetcher.py
    │   ├── feed_adapters.py
    │   └── content_extractor.py
    ├── editorial/                # 选稿、摘要与周报
    │   ├── article_selection.py  # 评分、来源平衡、事件去重，不调用模型
    │   ├── llm_summarizer.py     # 模型请求、单篇摘要和栏目综合
    │   ├── prompts.py           # 默认提示词
    │   └── finance_weekly.py
    ├── delivery/                 # 文档呈现和投递
    │   └── document_generator.py
    └── memory/                   # 自动统计与人工反馈
        ├── search_memory.py
        ├── feedback_memory.py
        └── feedback_parser.py
collections/                      # 当前启用的栏目、信息源、提示词覆盖
scripts/                          # 调度、反馈收取、重发和清理工具
tests/                           # 测试
outputs/digests/                  # 本地晨报 Markdown 与 HTML
outputs/previews/                 # 预演 Markdown 与 HTML
history/                          # 去重记录、上下文、反馈、调度状态
```

常见修改位置：

| 要调整的内容 | 修改位置 |
|---|---|
| 栏目、信息源、栏目选稿规则 | `collections/*.toml` |
| 全局模型、输出设置 | `config.toml`、`.env.local` |
| 某网站抓取失败 | `sources/` |
| 标题相似度、主题提取 | `article_utils.py` |
| 同题去重、来源权重和候选排序 | `editorial/article_selection.py` |
| 默认摘要要求、模型调用 | `editorial/prompts.py`、`editorial/llm_summarizer.py` |
| 邮件版式、附件、投递 | `delivery/document_generator.py` |
| 反馈偏好和自动统计 | `memory/` |
| 本地保存位置 | `storage.py` |

共用数据模型放 `models.py`，避免摘要或反馈模块为了使用 Article 而导入整个抓取模块。新功能优先放进已有职责目录，不新增一层仅用于转发调用的抽象。

## 怎么运行和检查

所有命令在项目根目录执行：

```sh
uv sync
uv run python -m pytest
./run.sh                         # 正常运行，会按配置投递
sh scripts/preview_run.sh        # 只生成预览，不投递、不提交历史
PYTHONPATH=src uv run python -m better_morning
```

`run_local.py` 和 `src/main.py` 保留为旧命令的入口，均调用包内的 `main()`。本地入口不再注入虚假 API key 或 GitHub 仓库名；真实环境配置由运行脚本加载。

项目曾搬迁目录，旧虚拟环境中的部分命令脚本仍含原路径，所以测试和浏览器安装优先使用 `uv run python -m pytest`、`uv run python -m playwright install` 这类经当前解释器启动的方式。

`uv sync` 默认安装开发依赖；只部署运行环境时可使用 `uv sync --no-dev`。测试工具已从运行依赖中分离。

## 数据保留与清理

正常运行的 `run.sh` 会先调用清理工具；是否定时触发运行仍由已有的本机调度器决定，本轮没有新增后台任务。

| 数据 | 默认处理 |
|---|---|
| `outputs/digests/` 和 `outputs/previews/` 的标准晨报文件 | 修改时间超过 90 天删除 |
| 旧版根目录的标准晨报、预演文件 | 同样纳入 90 天规则 |
| `history/*_articles.json` 和 `history/digest_history.json` | 仅移除记录日期超过 90 天的条目 |
| `tmp/` 顶层、`tmp/generated/`、`debug/` 中的已知产物格式 | 修改时间超过 30 天删除 |
| `run.log`、`run.err.log`、`run-preview.log` | 超过 5 MB 时保留末尾约 512 KB |
| 人工反馈、自动统计、调度状态、每栏目的最后投递时间 | 不通过通用清理脚本删除 |
| 源码、配置、PDF 原始资料、`tmp/` 的其他子目录 | 不自动删除 |

清理前可以随时预览：

```sh
uv run python scripts/cleanup_old_data.py --dry-run
uv run python scripts/cleanup_old_data.py
uv run python scripts/cleanup_old_data.py --days 180 --temp-days 60 --dry-run
```

清理跳过符号链接及其下的文件，保留无法解析日期的记录和损坏的 JSON。临时产物格式包括 Markdown、HTML、JSON、日志、图片、纯文本和 CSV；临时脚本不会按日期自动删除。新的可丢弃临时产物优先写入 `tmp/generated/`。

日志默认不再每次运行清空。如明确需要清空，可以执行 `BETTER_MORNING_CLEAR_LOGS_ON_RUN=1 ./run.sh`。保留根目录日志位置，以兼容本机调度器已经配置的输出路径。

不要清空整个 `history/`：这会同时影响去重、阅读偏好和调度。自动搜索统计会在加载时按现有回看窗口淘汰过期来源与主题。修改栏目名称前也要考虑旧名称对应的历史文件是否仍需要。

## 本轮结论与后续改进

已经处理：

- 将业务代码归入抓取、编辑、投递、记忆四类。
- 统一真正的运行入口，拆出单栏目处理流程及共用 Article 模型。
- 将确定性的选稿逻辑和默认提示词从摘要模块中拆出。
- 删除两段生成后立即被覆盖的提示词、一份从未使用的文章列表、启动时的演示配置和部分 API key 日志输出。
- 统一保存晨报的 Markdown 和 HTML，补齐凭据缺失时的 HTML 回退。
- 预览脚本改为真正的 dry-run，直接使用邮件 HTML，不再二次转换 Markdown。
- 将测试工具归为开发依赖，补充生成目录和工具缓存的忽略规则。
- 为清理增加预览、保留期限、日志尾部保留和针对性测试。

代码现在更容易按职责找到，但还不能称为已经完全精简：

1. `editorial/llm_summarizer.py` 仍有较长的栏目综合方法，包含重试、补稿、条数校正。下一次调整这部分业务时，可把输出校验和候选补稿继续拆成独立函数，并保留现有回归测试。
2. `delivery/document_generator.py` 同时处理历史上下文、Markdown、HTML、SMTP 和 GitHub。下一次修改投递能力时，适合分离呈现与发送，避免目前一次性改动全部渠道。
3. 同步网络请求仍出现在部分异步流程中。这属于运行性能改造，需结合实际耗时和失败记录单独验证。

没有删除抓取降级、PDF 识别、浏览器回退、投递失败回退或安全处理，它们都有实际功能和测试覆盖。


## 本轮验证与实际清理

- 全量回归测试：141 个通过，1 个沿用原有跳过（异步超时测试原本标记为耗时过长）。
- 新增及扩展了清理预览、过期处理、符号链接保护、日志尾部保留、邮件回退和旧目录重发查找的检查。
- 依赖锁文件一致性、运行脚本语法、模块导入检查通过；未调用真实模型或执行真实邮件投递。
- 16 个根目录晨报和预览文件完成分类；其中 8 个超过 90 天的生成文件已删除，约 0.39 MiB。
- 清除了 64 个可重建缓存和系统元数据文件，约 0.91 MiB。缓存会在后续运行中按需重建。
- 本轮没有删除历史记录，也没有清空日志。

## 大目录是否可以删

本轮盘点时，旧工作副本 `.claude/worktrees/` 约 893 MB，虚拟环境 `.venv/` 约 386 MB。12 个旧工作副本中 4 个带未提交或未跟踪内容，其余工作副本也可能有独立分支提交，不能仅凭目录旧或工作区干净就认定内容多余。因此未删除工作副本、分支和虚拟环境，也不把它们纳入定时清理。

释放这些空间前，需要逐一检查独立提交和本地文件，再做可恢复归档。`.venv/` 可由依赖锁文件重建，但删除后本机定时任务会失去运行环境。测试缓存、字节码缓存和 `.DS_Store` 则可重建，适合按需清理。

## 周报阅读导览与图表

`config.toml` 顶层的 `reading_guide_enabled = true` 启用阅读编辑步骤：开头3–5条本期重要变化、AI产业对照、研究问题/结果/局限标记、新闻旁的数据表或比较图。原新闻正文和条数完整保留，不将后面的新闻缩减为一句话；WSJ精选仍维持链接加一句话。

- `editorial/reading_guide.py` 从本期已入选的新闻、关联文章摘要提取资料，用一次独立编辑请求生成导览建议。故事编号和来源由程序绑定，表格数值与口径核对后才采用；部分行无法核实时跳过该行，不足两个有效观察时不画比较图。不把不同基准或统计口径画成排名。
- `delivery/reading_layout.py` 负责导览导航、产业表、研究阅读标记、正文旁的表格/PNG。标签插入保留原有正文；未披露研究局限时明确提示需查看原文。模型没有输出可靠结构时保留原始新闻并退回来源导航。
- 纳指周览在国际财经正文之前，图后解释价格路径，市场背景单独附报道依据；WSJ精选放在该栏末尾。PNG沿用邮件Content-ID内嵌方案。文末“接下来值得留意／后续观察”已移除，编辑请求不再生成该内容。
- 导览、表格和图像不写入新闻去重历史，下一期仍按原始新闻摘要去重。HTML与Markdown、预演与正式投递、本地回退均接入同一份导览。

版式检查样例位于 `outputs/previews/weekly-reading-preview-2026-11-16.html`，正文沿用上一期已核实材料，供比较阅读结构，不代表重新抓取了全部新闻。

## 事件选取与编辑检查（2026-11-23）

全局 `[editorial_settings].enabled = true` 时，四栏共用一轮事件编辑；旧的逐篇流程仍保留用于兼容。
新的角色、出刊条件、资源限额与回放方法见 [编辑策略](editorial-policy.md)。

- `editorial/event_pipeline.py`：独立发现、RSS发现、事件整理、核验、选取、查漏和成稿检查的编排。
- `editorial/event_editor.py`：各角色的数据交接、证据约束和有限补查。
- `editorial/event_models.py`：事件、证据、决策记录和投递后的历史提交。
- `sources/news_search.py`：无额外密钥的 Bing 新闻 RSS 发现与网页查询；搜索摘要只作线索。
- `outputs/editorial/<UTC时间>/audit.json`：保留本期来源、事件、取舍、合并和复核结果；同目录 `report.md` 可直接阅读。
- `history/editorial_events.json`：已投递事件及其已覆盖进展；预演或暂停发送不会写入。

这些编辑角色是有界模型调用，不是常驻后台进程。`review_model` 可指定复核模型；未配置时复用主模型，不能据此声称模型判断彼此独立。独立查漏使用单独的发现输入与查询。

## 复核生成预算与长度重试（2026-12-10）

`[editorial_settings]` 中，普通编辑任务使用 `max_output_tokens = 8192`，推理复核（`review=True`）单独使用 `review_max_output_tokens = 16384`。合并复核按 `merge_review_batch_size = 4` 组一批，只携带该批方案涉及的事件；所有批次的方案编号、通过标记和理由验证完整后才执行合并。

当服务商返回 `finish_reason=length` 时，即使正文碰巧可以解析为 JSON，也视为未完成；下一次请求将生成预算翻倍，但不超过 `retry_max_output_tokens = 32768`。已达上限时立即暂停，不重复相同预算的请求。每次调用仍计入原有运行和每日调用限额，最多尝试三次。其他 JSON 格式错误保持原预算重试。

审核记录新增 `event_merge_review_batch`（每批方案及事件编号）、`output_limit_retry`（预算变化或停止原因）；`model_response` 保留结束原因、token 用量及响应 ID。提高预算不能保证成功，超时、缺失审核或到达调用上限仍会暂停出刊。
