# MorningModel · 模型与邮件配置

[README](../README.zh-CN.md)

## LLM providers

MorningModel 使用 [LiteLLM](https://github.com/BerriAI/litellm) 模型名。先在 `.env.local` 填 **一个** provider key：

```bash
BETTER_MORNING_OPENAI_API_KEY=""
BETTER_MORNING_DEEPSEEK_API_KEY=""
BETTER_MORNING_GEMINI_API_KEY=""
BETTER_MORNING_LLM_PROVIDER="auto"   # auto | openai | deepseek | gemini
```

如果配置了多个 key，请指定 provider：

```bash
BETTER_MORNING_LLM_PROVIDER="openai"
```

默认模型配置：

| Provider | Reasoner（选择 + 总览） | Light（单篇摘要） | Filter |
| --- | --- | --- | --- |
| **OpenAI** | `openai/gpt-4o` | `openai/gpt-4o-mini` | `openai/gpt-4o` |
| **DeepSeek** | `deepseek/deepseek-reasoner` | `deepseek/deepseek-chat` | `deepseek/deepseek-chat` |
| **Gemini** | `gemini/gemini-2.5-pro` | `gemini/gemini-2.5-flash` | `gemini/gemini-2.5-flash` |

如需手动覆盖：

```bash
BETTER_MORNING_REASONER_MODEL=""
BETTER_MORNING_LIGHT_MODEL=""
BETTER_MORNING_FILTER_MODEL=""
```

留空则使用 provider 默认值。

---

## Email setup

默认邮件通道是 iCloud Mail：

```toml
[output_settings]
output_type = "email"
email_provider = "icloud"
```

`.env.local` 中配置：

```bash
BETTER_MORNING_SMTP_USERNAME="sender@example.org"
BETTER_MORNING_SMTP_PASSWORD="your-icloud-app-specific-password"
BETTER_MORNING_RECIPIENT_EMAIL="sender@example.org,another@example.com"
```

`BETTER_MORNING_SMTP_USERNAME` 既是 SMTP 登录账号，也是邮件发件人。iCloud 必须使用 Apple app-specific password，不要用 Apple ID 密码。多个收件人可用逗号、分号或换行分隔。
