import sys,os,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'day6'))
import serve as d6
from app import turn
import business as b
from fastapi import FastAPI,HTTPException
from fastapi.responses import FileResponse,HTMLResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

app=FastAPI(lifespan=d6.lifespan)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1','testserver'])
main='EVT-0_te21-001'

@d6.mcp.tool()
def trace_history(event_id:str)->dict:
    """Retrieve simulated device, video intervals and linked corrective actions."""
    return b.history(event_id)

@d6.mcp.tool()
def check_rule(day:str,area:str,job:str)->dict:
    """Select published simulated SOP for YYYY-MM-DD, area and job."""
    return b.rule(day,area,job)

@app.get('/')
def home():
    s=b.read(b.root.parent/'day6/index.html')
    s=s.replace("'/turn'","'/ask'").replace('D6','第二周').replace('现场研判 · 安全通道','安全通道 · 巡检与溯源')
    return HTMLResponse(s.replace('<section>',b.read(b.root/'panel.html')+'<section>').replace('let a=document','render(r);let a=document'))

@app.post('/ask')
def ask(d:dict):
    q=d.get('text','')
    sid=d.get('sid')
    event=d.get('event')
    history=any(t in q for t in ['以前','历史','整改','类似','上次'])
    if sid and (sid not in d6.sessions or d6.sessions[sid]['event']!=event):
        raise HTTPException(409,'对象变更，请重新选择')
    if event not in (main,'EVT-0_te23-001'):raise HTTPException(404,'无事件')
    if history:
        if not sid:raise HTTPException(409,'请先提交当前事件')
        item=d6.sessions[sid]
        h=trace_history(event)
        reply=h.get('error') or '模拟关联。'+'。'.join(x['id']+' '+x['kind']+' '+x['action'] for x in h['items'])
        result=dict(item,turn=item['turn']+1,text=q,reply=reply,history=h,route='历史溯源')
        result.update({k:d[k] for k in ['start','end','at','mode']})
        result.update(source='history',original_ms=None)
        result.pop('frame',None)
        d6.sessions[sid]=result
    else:
        result=turn(d)
        result['route']='巡检' if '巡检' in q or not sid else '现场研判'
    d6.save(dict(route=result['route'],event=event,sid=result['sid'],question=q,reply=result['reply']))
    return result

@app.get('/case/{event}')
def inspect_event(event:str):
    return b.cards.get(event,{'status':'not_found'})

@app.get('/clip/{asset}')
def clip(asset:str):
    path=b.video(asset)
    if not path:raise HTTPException(404,'缺失原片')
    return FileResponse(path,media_type='video/mp4')

@app.get('/sop/{v}')
def document(v:int):
    if v not in (1,2,3):raise HTTPException(404)
    return FileResponse(b.data/f'SOP_v{v}.0.md',media_type='text/plain;charset=utf-8')

@app.get('/versions')
def versions():
    return dict(audit=b.audit(),regression=[b.rule(day,'AREA-A','检修') for day in ('2025-06-10','2026-03-10','2026-04-10')])

@app.post('/review')
def review(d:dict):
    if not d.get('decision'):return b.compare(d['document'])
    try:return b.review(d['document'],d['decision'],d['actor'],d['reason'])
    except ValueError as e:raise HTTPException(409,str(e))

app.mount('/',d6.app)
if __name__=='__main__':uvicorn.run(app,host='127.0.0.1',port=18089)
