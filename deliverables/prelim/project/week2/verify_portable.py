import portable as p,json,threading,urllib.request as u
s=p.m.ThreadingHTTPServer(('127.0.0.1',0),p.m.Handler)
threading.Thread(target=s.serve_forever,daemon=True).start()
log=[]
def rpc(method,**args):
    req=dict(id=len(log)+1,method=method,params=args,jsonrpc='2.0')
    with u.urlopen(u.Request('http://127.0.0.1:%d/mcp'%s.server_port,json.dumps(req).encode(),{'Content-Type':'application/json'}),timeout=10) as r:res=json.load(r)
    log.append(dict(request=req,response=res))
    return res['result']
def call(name,**kw):return json.loads(rpc('tools/call',name=name,arguments=kw)['content'][0]['text'])
rpc('initialize',protocolVersion='2025-03-26')
assert len(rpc('tools/list')['tools'])==5
e='EVT-0_te21-001'
assert call('inspect_event',event_id=e)['device']=='DEV-A01'
assert call('verify_order',event_id=e,order='WO-20260310-01')['missing']
assert 'error' in call('verify_order',event_id='EVT-0_te23-001',order='WO-20260310-01')
assert [x['id'] for x in call('trace_history',event_id=e)['items']]==['EVT-H01','EVT-H04','EVT-H03']
assert not call('trace_history',event_id='EVT-0_te999-001')['items']
assert [call('check_rule',day=d,area='AREA-A',job='检修')['version'] for d in ['2025-06-10','2026-03-10','2026-04-10']]==[1,2,3]
assert len(call('propose_edges',text='AREA-A 检修须核对检修工单、作业许可有效期及许可覆盖区域。')['edges'])==3
p.b.write(p.b.root/'portable-log.json',log)
s.shutdown()
print('PASS',len(log))
