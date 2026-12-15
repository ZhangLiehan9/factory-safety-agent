import cv2 as c,numpy as np,business as b,json,time,hashlib
def feature(path):
 v=c.VideoCapture(str(path))
 frames=[]
 n=int(v.get(7))
 for i in range(n):
  if not v.grab():break
  if i%max(1,n//32)==0:
   ok,f=v.retrieve()
   if ok: frames.append(c.resize(c.cvtColor(f,c.COLOR_BGR2GRAY),(160,90)))
 v.release()
 assert len(frames)>4
 a=np.array(frames,dtype=float)
 z=(abs(a-np.median(a,axis=0))>30).mean(axis=0)
 x=c.resize(z,(16,9),interpolation=c.INTER_AREA).flatten()
 return x/max(np.linalg.norm(x),1e-8)
train=[f'{g}_tr{i}' for g in (0,4) for i in range(1,21)]
ref=[next((b.media.parent/'train').glob(f'{a[0]}_*/{a}.mp4')) for a in train]
lock=json.loads(b.read(b.root/'evaluation-lock.json'))
assert not {b.digest(p) for p in ref}&{x['sha256'] for x in lock}
X=np.stack([feature(p) for p in ref])
rows=[]
for s in lock:
 p=b.video(s['asset'])
 assert b.digest(p)==s['sha256']
 t=time.perf_counter()
 sim=X@feature(p)
 pred=bool(sim[:20].mean()>sim[20:].mean())
 rows.append(dict(hash=s['sha256'],prediction=pred,similarity=sim.tolist(),ms=(time.perf_counter()-t)*1000))
for s,r in zip(lock,rows):
 r.update(asset=s['asset'],truth=s['expected']=='通道异常候选')
counts={k:sum(r['truth']==a and r['prediction']==p for r in rows) for k,a,p in [('tp',1,1),('fp',0,1),('fn',1,0),('tn',0,0)]}
print(counts)
b.write(b.root/'balanced.json',dict(training=dict(zip(train,map(b.digest,ref))),rows=rows,counts=counts))

