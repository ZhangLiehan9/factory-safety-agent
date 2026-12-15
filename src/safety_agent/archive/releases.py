"""SOP 版本审核与发布状态。

发布状态是可审计的记录列表：审核人、理由、决定与候选文档的 sha256 一并保存。
当前支持的最小增量流程：v2.0 基础上新增第 4 条「模拟检修许可核验」（v3.0）。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from .. import config

CLAUSE_RE = re.compile(r"^## 第 (\d+) 条.*\n+([^\n]+)", re.M)
DECISIONS = ("接受", "修改退回", "拒绝")
CANDIDATE_VERSION = "v3.0"
BASE_VERSION = "v2.0"


def parse(document):
    """从 markdown 文本解析 {条款号: 正文}；条款缺失或重复即报错。"""
    pairs = CLAUSE_RE.findall(document)
    if not pairs or len(dict(pairs)) != len(pairs):
        raise ValueError("条款缺失或编号重复")
    return dict(pairs)


class Releases:
    def __init__(self, archive, state_dir=None):
        self.archive = archive
        self.state_dir = Path(state_dir) if state_dir else config.STATE_DIR
        self._lock = Lock()

    @property
    def state_file(self):
        return self.state_dir / "audit.json"

    def audit(self):
        if self.state_file.is_file():
            return json.loads(self.state_file.read_text(encoding="utf-8"))
        if self.state_dir.resolve() == config.STATE_DIR.resolve():
            return self.archive.release_seed()
        return []

    def _append(self, record):
        records = self.audit() + [record]
        self.state_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_file)
        return records

    def candidate_document(self):
        path = config.ARCHIVES_DIR / "SOP_v3.0.md"
        return path.read_text(encoding="utf-8-sig")

    def compare(self, document):
        text = document.lstrip("\ufeff").replace("\r\n", "\n")
        old = self.archive.sop_clauses(BASE_VERSION)
        new = parse(text)
        changes = [
            {
                "clause": key,
                "before": old.get(key),
                "after": new.get(key),
                "change": "新增" if key not in old else "撤销" if key not in new else "修改",
            }
            for key in sorted(old.keys() | new.keys())
            if old.get(key) != new.get(key)
        ]
        candidate = new.get("4", "")
        v3_document = self.candidate_document()
        if (changes != [{"clause": "4", "before": None, "after": candidate, "change": "新增"}]
                or candidate != parse(v3_document).get("4", "")
                or text.strip() != v3_document.strip()):
            return {"changes": changes, "error": "仅支持已实现的模拟 v3 条款，其他改动需人工核对"}
        return {
            "changes": changes,
            "concept": "作业许可",
            "relation": ["作业许可", "覆盖", "区域"],
            "condition": "AREA-A 检修须补查许可、时效及区域",
            "source": "SOP_v3.0.md §4",
            "effective": "2026-04-01",
            "sha256": hashlib.sha256(text.strip().encode()).hexdigest(),
        }

    def candidate_sha256(self):
        return hashlib.sha256(self.candidate_document().strip().encode()).hexdigest()

    def published(self):
        digest = self.candidate_sha256()
        return any(row.get("decision") == "接受" and row.get("sha256") == digest
                   for row in self.audit())

    def review(self, document, decision, actor, reason):
        with self._lock:
            result = self.compare(document)
            if ("error" in result or not str(actor).strip()
                    or not str(reason).strip() or decision not in DECISIONS):
                raise ValueError("需有效候选、审核人、理由及决定")
            if self.published():
                raise ValueError("版本已发布，禁止重复生效")
            row = dict(**result, decision=decision, actor=actor, reason=reason,
                       time=datetime.now(timezone.utc).isoformat(), document=document)
            self._append(row)
            return row
