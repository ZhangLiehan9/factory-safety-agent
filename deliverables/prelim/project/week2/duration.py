import json,sys,os,hashlib
from pathlib import Path
def longest(frames):
 runs=[];last={}
 for t,people in frames:
  now={}
  for i,x,y in people:
   if x<1260-.24*y+10 or y<200 or y>1072 or x>=1400+350*y/1080-10:continue
   start=last[i][0] if i in last and 0<t-last[i][1]<=.35 else t
   now[i]=(start,t)
   runs.append((round(t-start,5),i,start,t))
  last=now
 return max(runs,default=(0,None,None,None))
def test():
 for n,hit in [(25,False),(26,False),(27,True)]:
  seq=[(k/5,[(1,1500,900)]) for k in range(n)]
  assert (longest(seq)[0]>5)==hit
 for p in [[],[(2,1500,900)],[(1,1800,900)]]:
  q=seq.copy();q[12]=(2.4,p)
  assert longest(q)[0]<=5
 assert longest(seq[:10]+seq[11:])[0]<=5
if __name__=='__main__':
 test()
 import cv2,torch
 from ultralytics import YOLO
 torch.set_num_threads(3)
 model=YOLO('/data2/xsq/ObjectDection/YOLO-ultralytics/YOLO11/yolo11n.pt')
 rows=[]
 for asset in ['4_te5','0_te21','0_te23','4_te6']:
  p=next(Path(os.environ['SAFE_VIDEO_ROOT']).glob('*/'+asset+'.mp4'))
  v=cv2.VideoCapture(str(p));fps=v.get(5);step=max(1,round(fps/5))
  tracks={};uid=0;frames=[]
  for k in range(int(v.get(7))):
   if not v.grab():break
   if k%step:continue
   ok,f=v.retrieve()
   if not ok:break
   h,w=f.shape[:2]
   if not frames:cv2.imwrite(asset+'.jpg',cv2.resize(f,(384,216)))
   boxes=model.predict(f,classes=[0],device='cpu',imgsz=640,conf=.3,verbose=False)[0].boxes.xyxy.tolist()
   cur={}
   for l,top,r,bot in boxes:
    if r>=w-2:continue
    x,y=round((l+r)*960/w,1),round(bot*1080/h,1)
    ids=[i for i,(a,b) in tracks.items() if (a-x)**2+(b-y)**2<90**2]
    if len(ids)==1 and ids[0] not in cur:i=ids[0]
    else:uid+=1;i=uid
    cur[i]=(x,y)
   tracks=cur
   frames.append((k/fps,[(i,*pt) for i,pt in cur.items()]))
  v.release()
  assert frames and (w,h)==(1920,1080)
  best=longest(frames)
  rows.append(dict(asset=asset,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),fps=fps,step=step,best=best,candidate=best[0]>5,frames=frames))
  print(asset,best,flush=True)
  Path('duration.json').write_text(json.dumps(rows))


def evidence(video):
 try:
  path=Path(__file__).with_name("duration.json")
  row=next(x for x in json.loads(path.read_text()) if x["asset"]==video.stem)
  if hashlib.sha256(video.read_bytes()).hexdigest()!=row["sha256"]:return "视频哈希不匹配，请重新取证。"
  seconds,track,a,z=longest(row["frames"])
  if seconds>5:return f"原片轨迹{track}在{a:.2f}至{z:.2f}秒疑似持续越界{seconds:.2f}秒，超过模拟规程5秒阈值，需核对脚点及边界。"
  return "未观测到持续超过5秒的越界轨迹，仍需人工确认。"
 except (OSError,ValueError,KeyError,StopIteration,TypeError):
  return "缺少可验证轨迹，请补充连续画面。"
