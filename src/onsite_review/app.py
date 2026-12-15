import base64, json, os, re, time, sys, uuid
from pathlib import Path
import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "onsite_acceptance"))
from walkway import applicable_rule

# 原片位置：默认取仓库 datasets 下的 test 目录，可用 D6_SAFE_TEST 覆盖。
DEFAULT_TEST = (ROOT.parent.parent / "datasets"
                / "Video Dataset for Safe and Unsafe Behaviours"
                / "Safe and Unsafe Behaviours Dataset" / "test")
SAFE_TEST = Path(os.environ.get("D6_SAFE_TEST", str(DEFAULT_TEST)))
cards = json.loads((ROOT/"cards.json").read_text("utf8"))
video = SAFE_TEST / "0_safe_walkway_violation" / "0_te21.mp4"
main = "EVT-0_te21-001"
gap = "EVT-0_te23-001"
sessions = {}
out = ROOT/"runs"
app = FastAPI()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1","testserver"])

@app.get("/")
def index():
    return FileResponse(ROOT/"index.html")

def frame(data):
    if data.get("image"):
        raw = base64.b64decode(data["image"], validate=True)
        img = cv2.imdecode(np.frombuffer(raw,np.uint8),1)
        return img, "camera", None
    if data.get("source") != "replay" or data["event"] != main:
        return None,"missing",None
    cap = cv2.VideoCapture(str(video))
    try:
        ms = int(data["ms"])
        if not 1000 <= ms <= 8500:
            raise HTTPException(422,"原片时间超出事件区间")
        cap.set(cv2.CAP_PROP_POS_MSEC,ms)
        ok,img = cap.read()
        actual = cap.get(cv2.CAP_PROP_POS_MSEC)
        for _ in range(60):
            if not ok or actual >= ms-20:
                break
            ok,img = cap.read()
            actual = cap.get(cv2.CAP_PROP_POS_MSEC)
        if not ok or abs(actual-ms)>100:
            return None,"missing",None
        return img,"replay",actual
    finally:
        cap.release()

def judgeable(img):
    """画面是否具备可判读条件。返回 (ok, reason)。

    阈值与 src/eval/boundary_cases.py 同源：亮度、对比度、遮挡比例、高频噪声。
    这里只用纯 CV 统计量，不做安全结论。
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    luma = float(gray.mean())
    if cv2.Laplacian(img, cv2.CV_64F).var() < 10:
        return False, "画面过于模糊或不可用"
    if luma < 45:
        return False, "画面过暗（欠曝）"
    if luma > 205:
        return False, "画面过曝"
    small = cv2.resize(gray, (320, 180))
    lap = cv2.Laplacian(small, cv2.CV_32F, ksize=3)
    blurred = cv2.blur(np.abs(lap), (21, 21))
    if float((blurred < 1.5).mean()) > 0.30:
        return False, "画面被大面积遮挡"
    grad = cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3) ** 2 + \
        cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3) ** 2
    flat = grad < np.percentile(grad, 40)
    if flat.any() and float(np.abs(lap)[flat].mean()) > 42.99:
        return False, "画面高频噪声过强"
    return True, None


def assess(data, previous):
    event = data["event"]
    card = cards[event]
    text = data["text"].strip()
    img,source,ms = frame(data)
    missing = list(card["pending"])
    notes = []
    if img is None:
        notes.append("画面不可用，请补拍。")
        missing.append("clear_frame")
    else:
        ok, reason = judgeable(img)
        if not ok:
            notes.append("{}，请补拍。".format(reason))
            missing.append("clear_frame")
    if source=="camera":
        notes.append("摄像头画面与事件的对应关系须人工确认。")
        missing.append("verify_camera_target")
    if not text:
        notes.append("没有听清，请重复。")
        missing.append("speech")
    norm = re.sub(r"[\s\-，。]","",text.upper()).translate(str.maketrans("零一二三四五六七八九〇","01234567890"))
    aliases = {"DEVＡ01":"DEV-A01","DEVA01":"DEV-A01","A01设备":"DEV-A01","A01号机":"DEV-A01"}
    if ("那台" in text or "旁边" in text or "另" in text or
        any(x not in aliases for x in re.findall(r"DEV[A-Z]\d+|[A-Z]\d+设备|[A-Z]\d+号机",norm))
        or (event!=main and any(x in norm for x in aliases))):
        missing.append("target")
        notes.append("请确认设备和机位，未切换事件。")
    ids = re.findall(r"(?:WO|工单(?:编号)?(?:是|为)?)(\d+)",norm)
    order = card.get("work_order_id")
    if ids or "工单" in text:
        if not ids or not order or set(ids)!={order.replace("-","")[2:]} or "target" in missing:
            missing.append("order_check")
            notes.append("工单未能与当前事件匹配，请核对完整编号。")
        else:
            notes.append("编号与模拟工单一致，授权窗口为3月10日8至10时。缺少准确事发时刻，不能确认授权有效。")
            missing.append("event_time")
    elif previous and "order_check" in previous["missing"]:
        missing.append("order_check")
    if event==main:
        notes.append("原片显示人员沿绿色通道行走。模拟规程要求确认越界超过5秒，请复核连续画面。")
    else:
        notes.append("尚缺本事件授权工单，请提供可核验记录。")
    return img,dict(source=source,original_ms=ms,missing=missing,reply="".join(notes)+"待人工复核。",
                    card=card,rule=applicable_rule("2026-03-10"),simulation_date="2026-03-10")

def save(record):
    out.mkdir(exist_ok=True)
    with (out/"audit.jsonl").open("a",encoding="utf8") as f:
        print(json.dumps(record,ensure_ascii=False),file=f)

@app.post("/turn")
def turn(data:dict):
    start=time.perf_counter()
    sid=data.get("sid") or uuid.uuid4().hex
    prev=sessions.get(sid)
    if data.get("event") not in (main,gap) or (data.get("sid") and (not prev or prev["event"]!=data["event"])):
        raise HTTPException(409,"事件或会话无效，请新建会话")
    if not data["start"]<=data["at"]<=data["end"]:
        raise HTTPException(422,"关键帧不在采集窗口内")
    img,result=assess(data,prev)
    n=prev["turn"]+1 if prev else 1
    record={k:data[k] for k in ("event","text","start","at","end","mode")}
    record.update(result,sid=sid,turn=n)
    if img is not None:
        out.mkdir(exist_ok=True)
        path=out/f"{sid}-{n}.jpg"
        path.write_bytes(cv2.imencode(".jpg",img)[1].tobytes())
        record["frame"]=path.name
    record["processing_ms"]=round((time.perf_counter()-start)*1000,2)
    save(record)
    sessions[sid]=record
    return record

@app.get("/frame/{sid}")
def latest(sid:str):
    name=sessions.get(sid,{}).get("frame")
    if not name:
        raise HTTPException(404)
    return FileResponse(out/name)

@app.post("/timing")
def timing(data:dict):
    if data.get("sid") not in sessions:
        raise HTTPException(404)
    save({"timing":data})
    return {"ok":True}
