# MorningModel · Models and email

[README](../README.md)

## LLM providers

MorningModel uses [LiteLLM](https://github.com/BerriAI/litellm) model names. Fill **one** key in `.env.local`:

```bash
BETTER_MORNING_OPENAI_API_KEY=""
BETTER_MORNING_DEEPSEEK_API_KEY=""
BETTER_MORNING_GEMINI_API_KEY=""
BETTER_MORNING_LLM_PROVIDER="auto"   # auto | openai | deepseek | gemini
```

If more than one key is set, pin the provider:

```bash
BETTER_MORNING_LLM_PROVIDER="openai"
```

Default model profiles:

| Provider | Reasoner (selection + overview) | Light (per-article summary) | Filter |
| --- | --- | --- | --- |
| **OpenAI** | `openai/gpt-4o` | `openai/gpt-4o-mini` | `openai/gpt-4o` |
| **DeepSeek** | `deepseek/deepseek-reasoner` | `deepseek/deepseek-chat` | `deepseek/deepseek-chat` |
| **Gemini** | `gemini/gemini-2.5-pro` | `gemini/gemini-2.5-flash` | `gemini/gemini-2.5-flash` |

Override any slot:

```bash
BETTER_MORNING_REASONER_MODEL=""
BETTER_MORNING_LIGHT_MODEL=""
BETTER_MORNING_FILTER_MODEL=""
```

Leave empty to keep provider defaults.

---

## Email setup

Default transport is iCloud Mail (`config.toml`):

```toml
[output_settings]
output_type = "email"
email_provider = "icloud"
```

Secrets in `.env.local`:

```bash
BETTER_MORNING_SMTP_USERNAME="sender@example.org"      # also the visible sender
BETTER_MORNING_SMTP_PASSWORD="your-icloud-app-password" # Apple app-specific password
BETTER_MORNING_RECIPIENT_EMAIL="reader@example.org,other@example.com"
```

Use commas, semicolons, or newlines for multiple recipients.
