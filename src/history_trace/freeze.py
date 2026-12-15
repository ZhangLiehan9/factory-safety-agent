from business import *
import cv2, numpy as np,wave
samples=[]
for group in [0,4]:
    for i in range(10,16):
        asset=f'{group}_te{i}'
        path=video(asset)
        if not path:continue
        samples.append(dict(asset=asset,sha256=digest(path),group=asset,expected='通道异常候选' if group==0 else '安全通道',label='目录类别，不代表时长核验结论'))
assert len(samples)==len(set(s['sha256'] for s in samples))==12
assert not set(s['sha256'] for s in samples)&{digest(video(x)) for x in ['0_te21','0_te22','0_te23','0_te29','4_te5']}
target=root/'evaluation-lock.json'
if target.exists():assert json.loads(read(target))==samples
else:write(target,samples)
state.mkdir(exist_ok=True)
cap=cv2.VideoCapture(str(video('0_te21')))
cap.set(0,4000)
ok,img=cap.read()
assert ok
img[:,img.shape[1]//4:3*img.shape[1]//4]=0
(state/'occlusion.jpg').write_bytes(cv2.imencode('.jpg',img)[1].tobytes())
src=root.parent/'onsite_acceptance/evidence/speech.wav'
with wave.open(str(src)) as f:
    assert f.getsampwidth()==2
    raw=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(float)
    noisy=raw+np.random.default_rng(7).normal(0,raw.std()/2,len(raw))
    with wave.open(str(state/'noise.wav'),'wb') as out:
        out.setparams(f.getparams())
        out.writeframes(noisy.clip(-32768,32767).astype('<i2').tobytes())
