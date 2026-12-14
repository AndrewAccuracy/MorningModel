# MorningModel · Folio

**[简体中文](README.zh-CN.md)** · [Reader setup](web/README.md) · [Models and email](docs/configuration.md) · [License](LICENSE)

**Read the news each morning. Follow the story each week. Revisit the evidence each month.**

MorningModel publishes a Chinese-language briefing on AI, research and safety, China’s economy, and global markets. Folio is the private reader. Catch the headlines on your phone, compare a developing story with last week’s account on a larger screen, and return to the original reporting from a monthly review.

[Try the demo](#demo) · [Reader tour](#tour) · [Editorial process](#editorial) · [Local setup](#setup) · [FAQ](#faq)

<p align="center">
  <img src="docs/assets/folio-reader.png" width="76%" alt="Folio desktop edition with a calendar, headlines and section index">
  <img src="docs/assets/folio-mobile.png" width="20%" alt="Folio in dark mode with mobile navigation">
</p>

*Screenshots use sample copy. The interface switches between Chinese and English. Article language is set at generation time.*

<a id="demo"></a>

## Try a sample issue without an API key

From the repository root, use Node.js 22 LTS or newer, npm and Python 3. The demo serves fictional data locally. It needs no model credentials, email account or published archive.

```sh
npm ci --prefix web
sh web/build.sh
python3 web/demo.py
```

Open the [sample week](http://127.0.0.1:8081/?week=2026-W50), then switch the [sample month](http://127.0.0.1:8081/?month=2026-12) to **Full edition**. Select EN for English navigation. Search for `翻译` (translation), star a result and open Saved. Stop the demo with Ctrl+C.

<a id="tour"></a>

## One story, a month later

**Weekly brief · Five highlights.** A team releases an offline translation model. The announcement gives a download size. Can an older phone run it for an hour? The weekly review leaves that question open. Alongside the headlines, the market panel shows daily Nasdaq closes, highs and lows, and a link to the data.

[![Weekly highlights with the Nasdaq chart and week selector](docs/assets/folio-week.png)](docs/assets/folio-week.png)

**Monthly review · What changed?** The first battery tests are in, but testers used different devices and screen brightness settings. Follow-ups place the earlier claim next to the new evidence. Dated links let you check the original sources.

[![Monthly feature and side-by-side comparison of two reporting periods](docs/assets/folio-month.png)](docs/assets/folio-month.png)

*The events, market values and source links in this demo are fictional. Published reviews include features, comparisons and questions to watch when supporting material is available.*

| When | Edition | What to try |
| --- | --- | --- |
| On the commute | Daily | Select a date, expand a story, bookmark it or download the issue |
| Catching up | Weekly brief | Scan five headlines alongside the market chart |
| Following a story | Full weekly or monthly review | Jump to features, period comparisons, topic lists and open questions |
| Looking back | Annual review | Browse major events, the monthly timeline and available market closes |

## From the morning brief to the annual review

| Edition | Source and reading experience | Retention |
| --- | --- | --- |
| Daily | Original reporting, ranked stories, expandable details and source links | 31 calendar days |
| Weekly | Daily selections grouped by topic, follow-ups and a Nasdaq Composite chart | 8 issues |
| Monthly | Dated weekly selections, longer features and a month of market data | 12 issues |
| Annual | Closed monthly reviews, key events and a month-by-month timeline | Permanent |

Weekly and monthly reviews share one set of sources across brief and full views. Switching views or searching the archive makes no model calls. Charts depend on available [FRED data](https://fred.stlouisfed.org/series/NASDAQCOM). A week spanning two months is split by the dates of its selected entries.

<a id="editorial"></a>

## How a story earns a place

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

1. **Discover leads.** [Collection files](collections/) define the scope. The editor combines RSS and independent search, then reads the underlying articles.
2. **Identify events.** Extract the subject, action, date and evidence. A product launch, an independent test and a correction from the same company can be three distinct developments.
3. **Check evidence.** The [event editor](src/better_morning/editorial/event_editor.py) checks quotations, revisits merges and rejected candidates, and reviews drafts. Saved audits support local replay. Models can still misread a source, so check consequential claims against the original.
4. **Build the archive.** [Weekly reviews](scripts/publish_week.py) select published daily stories. [Monthly reviews](scripts/publish_month.py) use dated weekly selections. [Annual editions](scripts/period_archive.py) use closed months. Retained reviews preserve selected findings and sources after older inputs expire.

### Make it your own

| Goal | Start here |
| --- | --- |
| Change sources | [AI industry](collections/ai_news.toml) · [Research and safety](collections/ai_research_safety.toml) · [China’s economy](collections/china_economy.toml) · [Global finance](collections/finance_news.toml) |
| Tune models and review budgets | `editorial_settings` and `llm_settings` in [config.toml](config.toml) |
| Change the reader | [Pages and search](web/app/page.jsx) · [Calendar](web/app/calendar.jsx) · [Reading modes](web/app/review.jsx) · [Market chart](web/app/market.jsx) |

<a id="setup"></a>

## Run locally

Use Python 3.13+, uv, Node.js 22 LTS or newer, npm and system libmagic. On macOS, install libmagic with `brew install libmagic`. Run commands from the repository root.

```sh
uv sync --frozen
uv run playwright install chromium
cp -n .env.local.example .env.local
```

Set one provider key in `.env.local` for OpenAI, DeepSeek or Gemini. Review the [model settings](docs/configuration.md) and [source collections](collections/). Generation uses external services and can incur charges.

```sh
MORNINGMODEL_WEB_ONLY=1 ./run.sh
uv venv web/.venv
uv pip install --python web/.venv/bin/python -r web/requirements.txt
npm ci --prefix web
sh web/build.sh
web/.venv/bin/python -m uvicorn web.server:app --host 127.0.0.1 --port 8080
```

Open [Folio on localhost](http://127.0.0.1:8080). The reader needs a published issue in `outputs/digests/`. For a separate HTML preview, run `sh scripts/preview_run.sh`. Previews stay in `outputs/previews/` and do not populate the reader.

## Publishing and storage

| Command | Result |
| --- | --- |
| `.venv/bin/python scripts/publish_week.py --web` | Build the current ISO week without sending email |
| `.venv/bin/python scripts/publish_month.py` | Refresh monthly reviews and compile eligible closed years |
| `.venv/bin/python scripts/cleanup_old_data.py --tiered --temp-days 14 --dry-run` | Inspect retention decisions without deleting data |
| `.venv/bin/python -m pytest` | Run the Python test suite |

On macOS, `.venv/bin/python scripts/install_publications.py` installs or replaces user launch agents. With the system set to Asia/Shanghai, the daily job runs at 06:00, the weekly job on Sundays at 20:00 and the monthly refresh every day at 09:00. The first annual volume covers October–December 2026. Later volumes require all twelve months.

The scheduled cleanup checks parent coverage before expiring source editions. Editorial audit snapshots are compressed after 24 hours and expire after 14 days. Generated previews expire after seven days. Local outputs, history, credentials and interface addresses stay outside Git.

## Reading on a phone

The reader has no login. Keep it on loopback or a trusted private network. Use [the deployment guide](web/README.md) for LAN and Tailscale access. Bookmarks and reading preferences belong to the current browser and origin. A downloaded daily HTML file works offline. Reopening the app offline requires a supported secure origin and a previous successful visit.

<a id="faq"></a>

## FAQ

**What leaves my machine?** Collection contacts source sites. Generation sends relevant material to the configured model provider. The demo skips both steps. History, bookmarks and editorial snapshots stay outside the Git repository.

**How much does a run cost?** Candidate count, article length, model choice and retries all matter. `max_model_calls_per_day` caps budgeted calls. Token usage still affects the bill. Opening an existing issue does not regenerate it.

**Why are some dates or comparisons missing?** Only published days are selectable. A comparison needs evidence about the same topic in both periods. Try the demo while your own archive grows.

## Project guide

- [Editorial policy](docs/editorial-policy.md) and [source catalogue](docs/rss_sources.md)
- [Python pipeline](src/better_morning/), [publication scripts](scripts/) and [Next.js reader](web/)
- [Maintenance](docs/maintenance.md) and [test checklist](docs/test_checklist.md)

Adapted from [00sapo/better-morning](https://github.com/00sapo/better-morning). Distributed under [GPL-3.0](LICENSE). The bundled [Source Serif 4 license](web/public/source-serif-4-LICENSE.txt) applies to the typeface.
