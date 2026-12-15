from server import app,b,main
from fastapi.testclient import TestClient
import tempfile,cv2,json
from unittest.mock import patch
with tempfile.TemporaryDirectory(dir=b.root) as tmp,TestClient(app,base_url="http://127.0.0.1:18089") as c:
    b.state=b.Path(tmp)
    def post(url,**d):
        return c.post(url,json=d).raise_for_status().json()
    d=dict(event=main,start=1,at=2,end=3,mode="text",source="replay",ms=4000)
    log=[]
    for q in ["巡检","为什么报警","工单编号是WO-20260310-01","以前怎么整改"]:
        r=post("/ask",text=q,**d)
        d["sid"]=r["sid"]
        log.append([r["route"],r["reply"]])
    assert [x[0] for x in log]==["巡检","现场研判","现场研判","历史溯源"]
    items=r["history"]["items"]
    assert [i["id"] for i in items]==["EVT-H01","EVT-H04","EVT-H03"]
    for i in items:
        assert c.get("/clip/"+i["asset"],headers={"Range":"bytes=0-99"}).status_code==206
        v=cv2.VideoCapture(str(b.video(i["asset"])))
        for t in (i["start"],i["end"]-.1):
            v.set(0,1000*t)
            assert v.read()[0] and abs(v.get(0)-1000*t)<300
        v.release()
    with patch.object(b,"records",side_effect=OSError):
        assert "error" in post("/ask",text="历史",**d)["history"]
    assert "authorization_work_order" in post("/ask",**(d|dict(event="EVT-0_te23-001",sid="",text="巡检")))["missing"]
    doc=c.get("/sop/3").text
    assert post("/review",document=doc)["concept"]=="作业许可"
    rev=dict(document=doc,actor="模拟回归",reason="仅临时目录")
    post("/review",**rev,decision="拒绝")
    assert not b.published()
    post("/review",**rev,decision="接受")
    reg=c.get("/versions").json()["regression"]
    assert [x["version"] for x in reg]==[1,2,3] and reg[-1]["missing"]
    assert not b.rule("2026-04-10","AREA-B","检修")["check_permit"]
    assert c.post("/review",json=rev|dict(decision="接受")).status_code==409
    rpc=c.post("/mcp",headers={"Accept":"application/json, text/event-stream"},json=dict(jsonrpc="2.0",id=1,method="tools/call",params=dict(name="trace_history",arguments={"event_id":main}))).json()
    assert json.loads(rpc["result"]["content"][0]["text"])["items"]==items
    b.write(b.root/"regression.json",dict(log=log,history=items,versions=reg,review=b.audit(),tests="PASS"))
    print("PASS")
