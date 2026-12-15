import business as b,cv2,json,time,platform,zipfile,importlib.metadata as md
from time import perf_counter as clock
z=zipfile.ZipFile('../../Agent.zip')
assert z.testzip()==None
agent=json.loads(z.read('agent.json'))
print(agent['mcp_info'])
samples=json.loads(b.read(b.root/'evaluation-lock.json'))
rows=[]
dev={b.digest(b.video(x)) for x in {'0_te21','0_te22','0_te23','0_te29','4_te5'}|{r['asset'] for r in b.records()}}
for s in samples:
 p=b.video(s['asset'])
 h=b.digest(p)
 assert h==s['sha256'] and h not in dev
 t=clock()
 v=cv2.VideoCapture(str(p))
 ms=500*v.get(7)/v.get(5)
 v.set(0,ms)
 ok,img=v.read()
 actual=v.get(0)
 rows.append(dict(asset=s['asset'],target_ms=ms,actual_ms=actual,error_ms=abs(actual-ms),elapsed_ms=1000*(clock()-t),decoded=ok))
 v.release()
assert len(set(s['sha256'] for s in samples))==12 and all(r['decoded'] for r in rows)
t=clock()
result=b.compare(b.read(b.data/'SOP_v3.0.md'))
elapsed=1000*(clock()-t)
assert result['concept']=='作业许可' and len(result['changes'])==1
b.write(b.root/'measurements.json',dict(rows=rows,diff=result,compare_ms=elapsed,python=platform.python_version()))
print(max(r['error_ms'] for r in rows),sum(r['elapsed_ms'] for r in rows)/12,elapsed)
import server
(b.root/'requirements.txt').write_text(''.join(x+'=='+md.version(x)+'\n' for x in ['fastapi','uvicorn','opencv-python','numpy','httpx','mcp','pydantic','starlette']))
