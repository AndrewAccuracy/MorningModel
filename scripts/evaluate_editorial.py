"""Evaluate an editorial audit against an independently prepared event checklist.

Never derive the gold checklist from the selected articles. Empty gold sets have
undefined recall, not 100% recall. This script never sends mail or writes history.
"""

import argparse
import json
import re
from pathlib import Path

if __package__:
    from .audit_storage import read_audit
else:
    from audit_storage import read_audit


def evaluate(audit: dict, gold: dict) -> dict:
    rows = []
    events = audit.get("events", [])
    for expected in gold.get("events", []):
        matches = [event for event in events if re.search(expected["event_pattern"],
            " ".join(str(event.get(k,"")) for k in ["subject","action","development","title"]), re.IGNORECASE)]
        chosen = [event for event in matches if event.get("selected")]
        rendered = [event for event in chosen if event.get("summary") and re.search(
            expected.get("summary_pattern", expected["event_pattern"]),event["summary"],re.IGNORECASE)]
        correct_status = [event for event in rendered if not expected.get("allowed_statuses") or event.get("status") in expected["allowed_statuses"]]
        rows.append({"id":expected["id"],"found":bool(matches),"selected":bool(chosen),
            "rendered":bool(rendered),"correct_status":bool(correct_status),
            "duplicate_entries":max(0,len(chosen)-1),"important":expected.get("important",True)})
    important = [row for row in rows if row["important"]]
    denominator = len(important)
    return {"gold_provenance":gold.get("provenance", "unspecified; do not claim independent recall"),
        "important_events":denominator,
        "discovery_recall":sum(row["found"] for row in important)/denominator if denominator else None,
        "publication_recall":sum(row["correct_status"] for row in important)/denominator if denominator else None,
        "missing_at_discovery":[row["id"] for row in important if not row["found"]],
        "lost_in_selection":[row["id"] for row in important if row["found"] and not row["selected"]],
        "lost_in_writing":[row["id"] for row in important if row["selected"] and not row["rendered"]],
        "incorrect_status":[row["id"] for row in important if row["rendered"] and not row["correct_status"]],
        "events":rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit",type=Path,required=True)
    parser.add_argument("--gold",type=Path,required=True)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    result = evaluate(json.loads(read_audit(args.audit)),json.loads(args.gold.read_text()))
    output = json.dumps(result,ensure_ascii=False,indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(output,encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
