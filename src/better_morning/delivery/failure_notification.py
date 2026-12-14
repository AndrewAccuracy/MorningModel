"""Send a short diagnostic email when digest generation fails before delivery."""

from datetime import datetime
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from better_morning.config import get_secret, load_global_config
from better_morning.delivery.document_generator import DocumentGenerator


REPORT_PATH = re.compile(r"outputs/editorial/[^\s]+/report\.md")


def failure_message(error: Exception) -> str:
    detail = f"{type(error).__name__}: {error}"
    lines = [
        "本期晨报生成失败，未发送正式周报。",
        "自动定时运行已暂停。请检查错误和审核报告，处理后运行 ./run.sh --force；成功后自动调度恢复。",
        "",
        f"失败时间：{datetime.now(ZoneInfo('Asia/Shanghai')):%Y-%m-%d %H:%M}（北京时间）",
        f"错误：{detail}",
    ]
    match = REPORT_PATH.search(str(error))
    if match:
        report_path = Path(match.group())
        lines.append(f"审核报告：{report_path}")
        try:
            issues = [line for line in report_path.read_text(encoding="utf-8").splitlines() if line.startswith("- ")]
            if issues:
                lines.extend(["", "审核未通过的原因：", *(issue[:500] for issue in issues[:8])])
        except OSError:
            pass
    return "\n".join(lines)


def notify_generation_failure(error: Exception) -> bool:
    """Attempt notification without replacing the original failure."""
    import os
    if os.getenv("MORNINGMODEL_WEB_ONLY") == "1":
        return False
    try:
        config = load_global_config()
        if config.output_settings.output_type != "email":
            return False
        recipient = config.output_settings.failure_recipient_email or get_secret(
            config.output_settings.recipient_email_env, "Recipient Email"
        )
        subject = f"[Morning Brief] 周报生成失败 | {datetime.now(ZoneInfo('Asia/Shanghai')):%Y-%m-%d}"
        return DocumentGenerator(config.output_settings, config).send_via_email(
            subject, failure_message(error), recipient, message_kind="failure notice"
        )
    except Exception as notification_error:
        print(f"Failed to send generation failure notice: {type(notification_error).__name__}: {notification_error}")
        return False
