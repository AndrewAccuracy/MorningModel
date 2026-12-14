# MorningModel · Folio

**[简体中文](README.zh-CN.md)** · [Reader setup](web/README.md) · [Models and email](docs/configuration.md) · [License](LICENSE)

MorningModel turns feeds and source articles into a private Chinese-language briefing on AI, research and safety, China’s economy, and global markets. **Folio** is its web reader. Start with five highlights, open a longer review, or follow a citation back to the original reporting.

<p align="center">
  <img src="docs/assets/folio-reader.png" width="76%" alt="Folio desktop edition with a calendar, headlines and section index">
  <img src="docs/assets/folio-mobile.png" width="20%" alt="Folio in dark mode with mobile navigation">
</p>

*Screenshots use sample copy. The interface switches between Chinese and English. Article language is set at generation time.*

## From the morning brief to the annual review

| Edition | Source and reading experience | Retention |
| --- | --- | --- |
| Daily | Original reporting, ranked stories, expandable details and source links | 31 calendar days |
| Weekly | Daily selections grouped by topic, follow-ups and a Nasdaq Composite chart | 8 issues |
| Monthly | Dated weekly selections, longer features and a month of market data | 12 issues |
| Annual | Closed monthly reviews, key events and a month-by-month timeline | Permanent |

Weekly and monthly reviews share one set of sources across brief and full views. Switching views or searching the archive makes no model calls. Charts depend on available [FRED data](https://fred.stlouisfed.org/series/NASDAQCOM). A week spanning two months is split by the dates of its selected entries.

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

## Project guide

- [Editorial policy](docs/editorial-policy.md) and [source catalogue](docs/rss_sources.md)
- [Python pipeline](src/better_morning/), [publication scripts](scripts/) and [Next.js reader](web/)
- [Maintenance](docs/maintenance.md) and [test checklist](docs/test_checklist.md)

Adapted from [00sapo/better-morning](https://github.com/00sapo/better-morning). Distributed under [GPL-3.0](LICENSE). The bundled [Source Serif 4 license](web/public/source-serif-4-LICENSE.txt) applies to the typeface.
