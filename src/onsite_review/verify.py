import httpx,json
from pathlib import Path
from serve import app
from fastapi.testclient import TestClient
c=TestClient(app,base_url="http://127.0.0.1:18087").__enter__()
d=dict(event="EVT-0_te21-001",text="为什么报警",start=1,at=2,end=3,mode="text",source="replay",ms=4000)
def turn(**kw):
    return c.post("/turn",json=d|kw).raise_for_status().json()
a=turn()
assert abs(a["original_ms"]-4000)<=100 and c.get("/frame/"+a["sid"]).content.startswith(b"\xff\xd8")
b=turn(sid=a["sid"],text="工单编号是 WO-20260310-01")
assert b["turn"]==2 and "event_time" in b["missing"] and "confirmed_crossing" in b["missing"]
def rpc(method,params):
    r=c.post("/mcp",headers={"Accept":"application/json, text/event-stream"},json=dict(jsonrpc="2.0",id=1,method=method,params=params))
    return r.raise_for_status().json()["result"]
name=rpc("tools/list",{})["tools"][0]["name"]
r=rpc("tools/call",dict(name=name,arguments={"session_id":a["sid"]}))
assert json.loads(r["content"][0]["text"])==b
assert "order_check" in turn(text="WO-101")["missing"]
assert "target" in turn(text="旁边那台")["missing"]
g=turn(event="EVT-0_te23-001",text="")
assert {"speech","clear_frame","authorization_work_order"}<=set(g["missing"])
assert c.post("/turn",json=d|dict(sid=a["sid"],event=g["event"])).status_code==409
assert c.post("/turn",json=d|dict(at=7)).status_code==422
Path(__file__).resolve().with_name("验收.json").write_text(json.dumps(dict(first=a,second=b,mcp=name,gap=g),ensure_ascii=False,indent=2),"utf8")
print("PASS",name,a["original_ms"])
