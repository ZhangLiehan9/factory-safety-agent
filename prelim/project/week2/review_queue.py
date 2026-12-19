"""Offline ontology review. Input JSON array of {text, version?, id?}."""
import re
import json
import sys
from pathlib import Path
from ontology import extract


def build(rows):
    groups, exceptions = {}, []
    for index, row in enumerate(rows, 1):
        result = extract(row["text"])
        source = dict(id=row.get("id", index), sha256=result["sha256"])
        version = row.get("version") or "未标版"
        blocked = dict(result["flags"])
        lines = row["text"].splitlines()
        subjects = {}
        denied = set()
        by_line = {}
        for edge in result["edges"]:
            by_line.setdefault(edge["line"], []).append(edge)
        for n, sentence in enumerate(lines, 1):
            hits = re.findall(r"(AREA-[A-Z])\s*(检修|维护|巡检)", sentence)
            if len(re.findall(r"AREA-[A-Z]", sentence)) > 1:
                blocked[n] = "多区域，需拆分"
            elif hits:
                area, job = hits[0]
                subjects[n] = (area, "检修" if job == "维护" else job)
                if re.search("无需|不必|免于|取消|不用|不需要|禁止|不得|不再|不应|可不|免检", sentence):
                    denied.add(subjects[n])
                    blocked[n] = "否定"
                elif re.search("是否|例如|示例|比如|[?？]", sentence):
                    blocked[n] = "疑问或示例"
        for line, quote in enumerate(row["text"].splitlines(), 1):
            if not quote.strip():
                continue
            edges = by_line.get(line, [])
            if line not in blocked and subjects.get(line) in denied:
                blocked[line] = "同一输入内存在相反要求，暂缓采纳"
            ref = dict(source, version=version, line=line, quote=quote)
            if line in blocked or not edges:
                exceptions.append(dict(ref, reason=blocked.get(line, "未匹配")))
                continue
            for edge in edges:
                key = (version, *edge["triple"])
                groups.setdefault(key, []).append(ref)
    tasks = [dict(version=k[0], triple=k[1:], evidence=v)
             for k, v in sorted(groups.items())]
    return dict(state="待人工审核", tasks=tasks, exceptions=exceptions)


if __name__ == "__main__":
    rows = json.loads(Path(sys.argv[1]).read_text("utf-8-sig"))
    print(json.dumps(build(rows), ensure_ascii=False, indent=2))
