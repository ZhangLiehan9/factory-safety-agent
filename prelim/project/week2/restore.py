import sqlite3,json,platform,hashlib,sys
from pathlib import Path
import business as b,readonly_mcp as m
db=sqlite3.connect('knowledge.sqlite')
with db:
 db.execute('create table if not exists docs(name text primary key,body text,sha text)')
 for p in sorted(b.data.glob('*.md')):
  db.execute('insert or replace into docs values(?,?,?)',(p.name,b.read(p),b.digest(p)))
 db.execute("delete from docs where name not in (%s)"%(','.join('?' for p in b.data.glob('*.md'))),[p.name for p in b.data.glob('*.md')])
def search(q):
 return [x[0] for x in db.execute('select name from docs where instr(body,?)>0 order by name',(q,))]
assert search('作业许可有效期')==['SOP_v3.0.md']
assert '整改记录.md' in search('EVT-H01')
assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
h=m.trace_history('EVT-0_te21-001')
assert [i['id'] for i in h['items']]==['EVT-H01','EVT-H04','EVT-H03']
rules=[m.check_rule(x,'AREA-A','检修') for x in ['2025-06-10','2026-03-10','2026-04-10']]
assert [x['version'] for x in rules]==[1,2,3]
b.write(b.root/'restore.json',dict(os=platform.system(),python=sys.version,documents=dict(db.execute('select name,sha from docs')),hits={q:search(q) for q in ['作业许可有效期','EVT-H01','WO-20260310-01']},history=h,rules=rules))
print('PASS',len(search('')),[(x['asset'],x['server_copy']) for x in h['items']])
