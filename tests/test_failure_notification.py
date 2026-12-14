from types import SimpleNamespace
from unittest.mock import MagicMock

from better_morning.delivery import failure_notification


def test_failure_message_includes_editorial_issues(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    report = tmp_path / "outputs/editorial/latest/report.md"
    report.parent.mkdir(parents=True)
    report.write_text("# 审核报告\n- DeepSeek 余额不足\n- 没有事件档案\n", encoding="utf-8")

    message = failure_notification.failure_message(
        RuntimeError("Editorial publication held. See outputs/editorial/latest/report.md")
    )

    assert "本期晨报生成失败" in message
    assert "自动定时运行已暂停" in message
    assert "DeepSeek 余额不足" in message
    assert "没有事件档案" in message


def test_failure_notification_uses_configured_recipients(monkeypatch):
    output = SimpleNamespace(output_type="email", recipient_email_env="RECIPIENT",
                             failure_recipient_email=None)
    config = SimpleNamespace(output_settings=output)
    send = MagicMock(return_value=True)
    monkeypatch.setattr(failure_notification, "load_global_config", lambda: config)
    monkeypatch.setattr(failure_notification, "get_secret", lambda env, label: "reader@example.com")
    monkeypatch.setattr(
        failure_notification,
        "DocumentGenerator",
        lambda settings, global_config: SimpleNamespace(send_via_email=send),
    )

    assert failure_notification.notify_generation_failure(RuntimeError("generation stopped"))
    subject, body, recipient = send.call_args.args
    assert "周报生成失败" in subject
    assert "generation stopped" in body
    assert recipient == "reader@example.com"


def test_failure_notification_uses_dedicated_recipient(monkeypatch):
    output = SimpleNamespace(output_type="email", recipient_email_env="RECIPIENT",
                             failure_recipient_email="alerts@example.org")
    config = SimpleNamespace(output_settings=output)
    send = MagicMock(return_value=True)
    monkeypatch.setattr(failure_notification, "load_global_config", lambda: config)
    secret = MagicMock(side_effect=AssertionError("normal recipient must not be read"))
    monkeypatch.setattr(failure_notification, "get_secret", secret)
    monkeypatch.setattr(
        failure_notification, "DocumentGenerator",
        lambda settings, global_config: SimpleNamespace(send_via_email=send),
    )

    assert failure_notification.notify_generation_failure(RuntimeError("generation stopped"))
    assert send.call_args.args[2] == "alerts@example.org"
    secret.assert_not_called()
