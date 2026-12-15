import json, re, os, hashlib
from pathlib import Path
from datetime import date,datetime,timezone
from threading import Lock
from concurrent.futures import ThreadPoolExecutor

root=Path(__file__).resolve().parent
data=root/'fixtures'
media=Path(os.getenv('SAFE_VIDEO_ROOT','D:/ICT_dataset1/Video Dataset for Safe and Unsafe Behaviours/test'))
state=root/'local'
mutex=Lock()
def read(path):
    return path.read_text('utf-8-sig')
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,obj):
    path.parent.mkdir(exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),'utf8')
    tmp.replace(path)

cards=json.loads(read(data/'events.json'))
def records():
    rows=[]
    for block in read(data/'整改记录.md').split('## 历史事件ID：')[1:]:
        fields=dict(re.findall(r'^- (.*?)：(.*)$',block,re.M))
        asset=fields['关联历史视频片段'].split('.')[0]
        start,end=map(float,fields['片段起止时间(秒)'].split('（')[0].split('-'))
        rows.append(dict(id=block.splitlines()[0],device=fields['device_id'],asset=asset,
                         action=fields['整改措施'],start=start,end=end,source='整改记录.md',
                         kind='安全反例' if asset.startswith('4_') else '同类通道样例'))
    return rows

def video(asset):
    if not re.fullmatch('[04]_te[0-9]+',asset):return None
    return next(media.glob(f'{asset[0]}_*/{asset}.mp4'),None)

def history(event):
    device=cards.get(event,{}).get('device_id')
    if event=='EVT-0_te23-001':device='DEV-A02'
    if not device:return {'error':'缺少设备映射，请复核','items':[]}
    try:
        rows=records()
        with ThreadPoolExecutor(3) as pool:
            graph=pool.submit(lambda:{r['id'] for r in rows if r['device']==device})
            text=pool.submit(lambda:{r['id']:r['action'] for r in rows if r['action']})
            clips=pool.submit(lambda:{r['asset']:bool(video(r['asset'])) for r in rows})
            items=[]
            for r in rows:
                if r['id'] in graph.result() and r['id'] in text.result():
                    items.append(dict(**r,path=[event,device,r['id'],r['action']],
                        available=clips.result()[r['asset']],date='2025-06-10',
                        clause='SOP_v1.0.md §1',simulated=True))
        return dict(items=sorted(items,key=lambda x:x['asset']),notice='模拟关联。H01 与主案共用原片，H04 为新增模拟记录。')
    except (OSError,KeyError,ValueError):
        return dict(error='整改工具不可用，保留原事件并转人工复核',items=[])

def parse(s):
    pairs=re.findall(r'^## 第 (\d+) 条.*\n+([^\n]+)',s,re.M)
    if not pairs or len(dict(pairs))!=len(pairs):raise ValueError('条款缺失或编号重复')
    return dict(pairs)

def compare(s):
    s=s.lstrip("\ufeff").replace("\r\n","\n")
    old=parse(read(data/'SOP_v2.0.md'))
    new=parse(s)
    changes=[dict(clause=k,before=old.get(k),after=new.get(k),
                  change='新增' if k not in old else '撤销' if k not in new else '修改')
             for k in sorted(old.keys()|new.keys()) if old.get(k)!=new.get(k)]
    candidate=new.get('4','')
    if changes!=[dict(clause='4',before=None,after=candidate,change='新增')] or candidate!=parse(read(data/'SOP_v3.0.md'))['4'] or s.strip()!=read(data/'SOP_v3.0.md').strip():
        return dict(changes=changes,error='仅支持已实现的模拟 v3 条款，其他改动需人工核对')
    return dict(changes=changes,concept='作业许可',relation=['作业许可','覆盖','区域'],
                condition='AREA-A 检修须核对检修工单、作业许可有效期及许可覆盖区域',source='SOP_v3.0.md §4',
                effective='2026-04-01',sha256=hashlib.sha256(s.strip().encode()).hexdigest())

def audit():
    f=state/'audit.json'
    if not f.exists() and state == root/'local':
        f=root/'release-v3.json'
    return json.loads(read(f)) if f.exists() else []
def published():
    return any(r['decision']=='接受' and r['sha256']==compare(read(data/'SOP_v3.0.md'))['sha256'] for r in audit())

def review(s,decision,actor,reason):
    with mutex:
        result=compare(s)
        if 'error' in result or not actor.strip() or not reason.strip() or decision not in ['接受','修改退回','拒绝']:
            raise ValueError('需有效候选、审核人、理由及决定')
        if published():raise ValueError('版本已发布，禁止重复生效')
        row=dict(**result,decision=decision,actor=actor,reason=reason,time=datetime.now(timezone.utc).isoformat(),document=s)
        write(state/'audit.json',audit()+[row])
        return row

def rule(day,area,job,permit=None):
    date.fromisoformat(day)
    if day<'2025-01-01':return dict(error='无适用版本')
    version=1 if day<'2026-01-01' else 3 if day>='2026-04-01' and published() else 2
    needed=version==3 and area=='AREA-A' and job=='检修'
    ok=bool(permit and permit.get('area')==area and permit.get('valid') and permit.get('start','9999')<=day<=permit.get('end',''))
    return dict(version=version,day=day,area=area,job=job,check_permit=needed,
                missing=['作业许可及覆盖范围'] if needed and not ok else [],source=f'SOP_v{version}.0.md')

