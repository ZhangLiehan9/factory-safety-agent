"""Expose verified Day 4 session observations and C's simulated walkway SOP via MCP."""
import argparse
import importlib.util
import json
from pathlib import Path

from walkway import applicable_rule


def execute(name, args):
    if name == "get_session_observation_d4":
        root = Path(__file__).resolve().parent
        for folder in ("evidence", "evidence-indego", "evidence-noaudio", "evidence-novideo"):
            evidence_path = root / folder / "results.json"
            if not evidence_path.is_file():
                continue
            session = json.loads(evidence_path.read_text(encoding="utf-8")).get("session", {})
            if session.get("session_id") == args["session_id"]:
                if session.get("status") == "review_required":
                    return {"status": "review_required", "facts": session, "evidence": []}
                return {"status": "ok", "facts": session,
                        "evidence": [{"position": str(evidence_path.parent.name + "/" + session["frame"]),
                                      "frame_seconds": session["frame_actual_seconds"]}]}
    elif name == "lookup_walkway_rule_d4" and args["area_id"] == "AREA-A":
        rule = applicable_rule(args["occurred_on"])
        if rule:
            return {"status": "ok",
                    "facts": {**rule, "simulated": True,
                              "trigger": "confirmed_crossing" if rule["version"] == "v1.0"
                              else "confirmed_crossing_longer_than_5_seconds"},
                    "evidence": [{"asset_id": "SOP-" + rule["version"],
                                  "position": rule["clause"]}]}
    return {"status": "not_found", "facts": {}, "evidence": []}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18086)
    args = parser.parse_args()
    transport = Path(__file__).resolve().with_name("transport.py")
    spec = importlib.util.spec_from_file_location("inspection_transport", transport)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.TOOLS = {
        "get_session_observation_d4": (("session_id",), "Return archived aligned audio and frame for a Day 4 session."),
        "lookup_walkway_rule_d4": (("area_id", "occurred_on"), "Select C's simulated Area A walkway SOP on a YYYY-MM-DD business date."),
    }
    module.execute = execute
    with module.ThreadingHTTPServer((args.bind, args.port), module.Handler) as server:
        server.serve_forever()
