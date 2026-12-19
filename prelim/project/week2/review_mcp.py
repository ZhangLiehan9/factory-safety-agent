from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os
from review_queue import build
from pathlib import Path

def review_clause(clause):
    demo = clause.strip() == '样例汇总'
    if demo:
        rows=json.loads(Path(__file__).with_name('ontology-results.json').read_text('utf8'))
    else:
        if not clause.strip():return dict(error="请输入条款")
        rows=[dict(text=clause.replace('；','\n').replace(';','\n'))]
    q=build(rows)
    result=dict(state=q['state'],relations=len(q['tasks']),exceptions=len(q['exceptions']),
                evidence=sum(len(t['evidence']) for t in q['tasks']))
    if not demo:
        result['candidates']=[t['triple'] for t in q['tasks']]
        result['flags']=[[x['line'],x['reason']] for x in q['exceptions']]
        result['sources'] = [[e['line'] for e in t['evidence']] for t in q['tasks']]
    result['summary'] = "有效证据 {evidence} 条，候选关系 {relations} 项，例外 {exceptions} 条。待人工审核，未发布。".format(**result)
    return result

tools={'review_clause':(review_clause,['clause'],'复核模拟规程。clause 传原文，多条用分号分隔，或传 样例汇总')}

def dispatch(request):
    method=request['method']
    if method=='initialize':
        return dict(protocolVersion=request['params']['protocolVersion'],capabilities={'tools':{}},serverInfo={'name':'workshop-review1219','version':'1.0'})
    if method=='ping':return {}
    if method=='tools/list':
        return dict(tools=[dict(name=name,description=desc,inputSchema=dict(type='object',properties={k:dict(type='string') for k in keys},required=keys,additionalProperties=False)) for name,(_,keys,desc) in tools.items()])
    if method!='tools/call':raise LookupError()
    p=request['params']
    fn,keys,_=tools[p['name']]
    args=p['arguments']
    if set(args)!=set(keys) or not all(isinstance(x,str) and len(x)<=2048 for x in args.values()):raise ValueError()
    result=fn(**args)
    return dict(content=[dict(type='text',text=json.dumps(result,ensure_ascii=False))],isError='error' in result)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):self.send_error(405)
    def do_POST(self):
        if self.path.rstrip('/')!='/mcp' or self.headers.get('Origin'):return self.send_error(403)
        size=int(self.headers.get('Content-Length',0))
        if not 0<size<=65536:return self.send_error(400)
        try:req=json.loads(self.rfile.read(size))
        except ValueError:return self.send_error(400)
        if not isinstance(req,dict):return self.send_error(400)
        if 'id' not in req:
            self.send_response(202);self.end_headers();return
        reply=dict(jsonrpc='2.0',id=req['id'])
        try:reply['result']=dispatch(req)
        except Exception:reply['error']=dict(code=-32602,message='Invalid tool or parameters')
        body=json.dumps(reply).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__=='__main__':
    ThreadingHTTPServer((os.getenv('MCP_BIND','127.0.0.1'),int(os.getenv('MCP_PORT','18129'))),Handler).serve_forever()
