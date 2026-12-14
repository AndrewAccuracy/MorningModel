# Test Checklist

## Local Test

- Run `uv sync` and `uv run python -m pytest`.
- Copy `.env.local.example` to `.env.local` and fill in local secrets.
- Confirm the model variables in `.env.local` match your provider.
- Run `./run.sh`.
- Confirm the run either sends email or creates `outputs/digests/daily-digest-YYYY-MM-DD.md` and `.html`.
- Confirm `AI Top 15`, `AI Research & Safety Top 15`, `Finance Top 15`, `China Economy Top 15`, and diagnostics are present.

## Secrets Check

- Confirm exactly one provider API key is set, or set `BETTER_MORNING_LLM_PROVIDER` explicitly.
- Confirm optional model override variables are empty unless intentionally overriding defaults.
- Confirm `BETTER_MORNING_SMTP_USERNAME` is set to the sender iCloud email address.
- Confirm `BETTER_MORNING_SMTP_PASSWORD` is an Apple app-specific password.
- Confirm `BETTER_MORNING_RECIPIENT_EMAIL` is set.

## Cron Check

- Confirm `.github/workflows/daily_digest.yml` has `workflow_dispatch`.
- Confirm there is no scheduled cron trigger when mac mini is the default deployment.

## Email Verification

- Confirm the subject is `[Morning Brief] AI + Finance Daily Digest | YYYY-MM-DD`.
- Confirm the body is Chinese.
- Confirm AI, AI Research & Safety, Finance, and China Economy sections render cleanly in the email client.
- Confirm each item includes original title, source, summary, and importance or market impact.

## Duplicate News Check

- Run once and verify `history/` is created.
- Run a second time after a successful output.
- Confirm `max_age = "last-digest"` reduces repeated stories.
- Check whether similar titles still recur across feeds; if so, tighten the collection filter or remove duplicate-heavy sources.

## Preview and Maintenance

- Run `sh scripts/preview_run.sh`; confirm it saves `outputs/previews/dry-run-digest-YYYY-MM-DD.html` without sending mail or submitting digest history.
- Run `uv run python scripts/cleanup_old_data.py --dry-run` before manual cleanup.
- Confirm feedback memory and scheduler state are preserved.
- See [maintenance guide](maintenance.md) for directory ownership and retention.
