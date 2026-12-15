"""候选关系抽取与证据检查。无自动写库或发布。"""
import re,json,time,hashlib
from pathlib import Path
def extract(text,checked=True):
    edges=[]; flags=[]
    for n,line in enumerate(text.splitlines(),1):
        m=re.search(r'(AREA-[A-Z])\s*(检修|维护|巡检)',line)
        if not m:continue
        area,task=m.groups()
        cols=[v for v in ['检修工单','作业许可有效期','许可覆盖区域'] if v in line]
        if checked:
            if re.search('无需|免于|不必|取消',line):flags.append([n,'否定']);continue
            if not re.search('核对|核验|检查',line): flags.append([n,'无明确动作']);continue
            if len(cols)<3:flags.append([n,'不完整'])
            task={'维护':'检修'}.get(task,task)
        edges.extend(dict(triple=[area+'/'+task,'须核对',v],line=n,quote=line) for v in cols)
    return dict(edges=edges,flags=flags,sha256=hashlib.sha256(text.encode()).hexdigest(),state='待人工审核')
def run():
    cases=[]
    for area in ['AREA-A','AREA-B','AREA-C']:
        for task in ['检修','维护']:
            for verb,fields,expected in [('须核对','检修工单、作业许可有效期及许可覆盖区域',3),('应核验','检修工单、作业许可有效期',2),('须检查','检修工单',1),('无需核对','检修工单、作业许可有效期及许可覆盖区域',0),('仅举例','检修工单',0),('必须查验','检修工单',1)]:
                s=area+' '+task+verb+fields+'。'
                gold=[[area+'/检修','须核对',x] for x in ['检修工单','作业许可有效期','许可覆盖区域'][:expected]]
                cases.append(dict(text=s,gold=gold))
    for mode in ['raw','checked']:
        tp=fp=fn=0
        for c in cases:
            start=time.perf_counter()
            c[mode]=extract(c['text'],mode=='checked')
            c[mode]['ms']=1000*(time.perf_counter()-start)
            p={tuple(e['triple']) for e in c[mode]['edges']};g=set(map(tuple,c['gold']))
            tp+=len(p&g);fp+=len(p-g);fn+=len(g-p)
        print(mode,tp,fp,fn,2*tp/(2*tp+fp+fn))
    Path('ontology-results.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':run()
