"""Evidence and decisions travel with an event, never just its generated summary."""

import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


def plain(text: str) -> str:
    from bs4 import BeautifulSoup

    return re.sub(r"\s+", " ", BeautifulSoup(text or "", "html.parser").get_text(" ")).strip()


def contains_quote(text: str, quote: str) -> bool:
    return len(plain(quote)) >= 16 and plain(quote).casefold() in plain(text).casefold()


class Evidence(BaseModel):
    source_id: str
    quote: str = Field(min_length=16, max_length=1600)


class Event(BaseModel):
    # Object + action + development date/status; company/model alone is not an event.
    subject: str = Field(min_length=3, max_length=160)
    action: str = Field(min_length=3, max_length=160)
    date: date
    development: Literal[
        "announcement", "independent-verification", "correction", "retraction",
        "implementation", "data-release", "data-revision", "market-move",
        "research-result", "product-release", "policy-announcement", "other",
    ]
    title: str = Field(min_length=3, max_length=300)
    collection: str
    importance: int = Field(ge=1, le=5)
    importance_reason: str = Field(min_length=8, max_length=1000)
    evidence: list[Evidence] = Field(min_length=1, max_length=12)
    status: Literal["reported", "claimed", "independently_verified", "disputed", "retracted"] = "reported"
    facts: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    selected: bool = False
    decision_reason: str = ""
    review_reason: str = ""
    summary: str = ""
    advantage: str = ""
    verified: bool = False
    covered_by: str | None = None
    user_blocked: bool = False
    developments: list[dict] = Field(default_factory=list)

    @property
    def id(self) -> str:
        identity = [self.subject, self.action, self.date.isoformat(), self.development]
        key = "|".join(plain(part).casefold() for part in identity)
        return hashlib.sha256(key.encode()).hexdigest()[:16]


class EditorialAudit:
    def __init__(self, as_of: datetime, root: Path = Path("outputs/editorial")):
        self.as_of = as_of
        self.directory = root / as_of.strftime("%Y-%m-%dT%H%M%SZ")
        self.entries: list[dict] = []
        self.issues: list[str] = []

    def record(self, stage: str, **details) -> None:
        self.entries.append({"stage": stage, **details})

    def hold(self, reason: str) -> None:
        if reason not in self.issues:
            self.issues.append(reason)
        self.record("hold", reason=reason)

    def save(self, events: list[Event], sources: dict) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        data = {
            "as_of": self.as_of.isoformat(), "ready": not self.issues,
            "issues": self.issues, "events": [{"id": e.id, **e.model_dump(mode="json")} for e in events],
            "sources": sources, "decisions": self.entries,
        }
        (self.directory / "audit.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = ["# 周报选取审查", "", f"报告时间：{self.as_of.isoformat()}",
                 f"出刊检查：{'通过' if not self.issues else '待解决，暂停发送'}", ""]
        lines.extend(f"- {issue}" for issue in self.issues)
        for event in events:
            lines.extend(["", f"## {event.title}", f"事件编号：{event.id}",
                          f"栏目：{event.collection}；重要程度：{event.importance}/5；证据状态：{event.status}",
                          f"取舍：{'入选' if event.selected else '未入选'}；{event.decision_reason}",
                          f"复核：{event.review_reason or '常规候选，无额外淘汰复核'}"])
            for evidence in event.evidence:
                source = sources.get(evidence.source_id, {})
                lines.extend([f"- [{source.get('title', evidence.source_id)}]({source.get('url', '')})", f"  > {evidence.quote}"])
        (self.directory / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_published_events(path: Path = Path("history/editorial_events.json")) -> dict:
    if not path.exists():
        return {}
    # Corrupt editorial history must not silently disable repeat/update checking.
    return json.loads(path.read_text(encoding="utf-8"))


def commit_events(events: list[Event], as_of: datetime, path: Path = Path("history/editorial_events.json")) -> None:
    history = load_published_events(path)
    selected_ids = {item.id for item in events if item.selected}
    for event in events:
        if event.selected or event.covered_by in selected_ids:
            history[event.id] = {"published_at": as_of.isoformat(), **event.model_dump(mode="json")}
            if event.selected:
                for development in event.developments:
                    history.setdefault(development["id"], {"published_at":as_of.isoformat(), **development})
    cutoff = as_of.timestamp() - 90 * 86400
    history = {key: value for key, value in history.items()
               if datetime.fromisoformat(value["published_at"]).astimezone(timezone.utc).timestamp() >= cutoff}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)
