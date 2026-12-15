import cv2,business as b,json
w=cv2.VideoWriter('../../回放演示.mp4',cv2.VideoWriter_fourcc(*'mp4v'),20,(960,540))
for row in json.loads(b.read(b.root/'regression.json'))['history']:
 v=cv2.VideoCapture(str(b.video(row['asset'])))
 v.set(0,row['start']*1000)
 i=0
 while True:
  ok,f=v.read()
  if not ok or v.get(0)>1000*row['end']:break
  f=cv2.resize(f,(960,540))
  cv2.rectangle(f,(0,494),(960,540),(24,32,45),-1)
  cv2.putText(f,"%s   %s    %.2fs   |   Simulated record"%(row['id'],row['asset'],v.get(0)/1000),(24,525),0,.78,(255,255,255),2)
  while i/20+row['start']<=v.get(0)/1000:
   w.write(f);i+=1
 v.release()
 print(row['id'],i)
w.release()
assert cv2.VideoCapture('../../回放演示.mp4').read()[0]
