import business as b,json,time
s=b.read(b.data/'SOP_v3.0.md')
cases=[('原文',s,True),('区域冲突',s.replace('AREA-A','AREA-B'),False),('阈值冲突',s.replace('5 秒','3 秒'),False),('遗漏许可',s.replace('作业许可有效期及',''),False),('缺第4条',s.split('## 第 4 条')[0],False),('旧版',b.read(b.data/'SOP_v2.0.md'),False)]
rows=[]
for label,doc,gold in cases:
 t=time.perf_counter()
 diff=b.compare(doc)
 raw='4' in b.parse(doc)
 checked='error' not in diff
 rows.append(dict(label=label,gold=gold,raw=raw,checked=checked,ms=(time.perf_counter()-t)*1000,diff=diff))
assert all(r['gold']==r['checked'] for r in rows)
assert [i['id'] for i in b.history('EVT-0_te21-001')['items']]==['EVT-H01','EVT-H04','EVT-H03']
b.write(b.root/'checks.json',rows)
print([(r['label'],r['raw']) for r in rows])
