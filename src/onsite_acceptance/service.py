"""Expose verified Day 4 session observations and C's simulated walkway SOP via MCP."""
import argparse
import importlib.util
import json
from pathlib import Path

from walkway import applicable_rule

ARCHIVE_FOLDERS = ("evidence", "evidence-indego", "evidence-noaudio", "evidence-novideo")


def session_files(root):
    """Yield every archived session file, including the on-site acceptance run."""
    for folder in ARCHIVE_FOLDERS:
        evidence_path = root / folder / "results.json"
        if evidence_path.is_file():
            yield folder, evidence_path
    acceptance = root / "evidence-acceptance"
    if acceptance.is_dir():
        for evidence_path in sorted(acceptance.glob("*.json")):
            if evidence_path.name in ("results.json", "transcripts.json"):
                continue
            yield "evidence-acceptance", evidence_path


def load_session(root, session_id):
    for folder, evidence_path in session_files(root):
        session = json.loads(evidence_path.read_text(encoding="utf-8")).get("session", {})
        if session.get("session_id") == session_id:
            return folder, session
    return None, None


def execute(name, args):
    root = Path(__file__).resolve().parent
    if name == "get_session_observation_d4":
        folder, session = load_session(root, args["session_id"])
        if session is None:
            return {"status": "not_found", "facts": {}, "evidence": []}
        if session.get("status") == "review_required":
            return {"status": "review_required", "facts": session, "evidence": []}
        return {"status": "ok", "facts": session,
                "evidence": [{"position": f"{folder}/{session['frame']}",
                              "frame_seconds": session["frame_actual_seconds"]}]}
    if name == "resolve_referent_d4":
        folder, session = load_session(root, args["session_id"])
        if session is None:
            return {"status": "not_found", "facts": {}, "evidence": []}
        if session.get("status") == "review_required":
            return {"status": "review_required", "facts": session, "evidence": []}
        referent = session["referent"]
        return {"status": "ok",
                "facts": {"session_id": session["session_id"],
                          "device_id": referent["device_id"],
                          "method": referent["method"],
                          "votes": referent["votes"],
                          "frame_seconds": session["frame_actual_seconds"],
                          "cover_state": session.get("cover_state")},
                "evidence": [{"position": f"{folder}/{session['frame']}",
                              "frame_seconds": session["frame_actual_seconds"],
                              "basis": "label OCR inside the gesture-hold window"}]}
    if name == "lookup_walkway_rule_d4" and args["area_id"] == "AREA-A":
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
        "resolve_referent_d4": (("session_id",), "Return the panel/device resolved from the session keyframe via label OCR evidence."),
        "lookup_walkway_rule_d4": (("area_id", "occurred_on"), "Select C's simulated Area A walkway SOP on a YYYY-MM-DD business date."),
    }
    module.execute = execute
    with module.ThreadingHTTPServer((args.bind, args.port), module.Handler) as server:
        server.serve_forever()
