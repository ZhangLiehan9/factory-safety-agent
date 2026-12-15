from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os
import business as b

def trace_history(event_id):
    result=b.history(event_id)
    for row in result['items']:
        row['local_playback']='http://127.0.0.1:18089/clip/{}#t={},{}'.format(row['asset'],row['start'],row['end'])
        row['server_copy']=row.pop('available')
    return result

def check_rule(day,area,job):
    result=b.rule(day,area,job)
    result['v3_published']=b.published()
    result['notice']='模拟 SOP，上传不等于发布。v3 第4条仅适用于 AREA-A 检修。'
    return result

tools={'trace_history':(trace_history,['event_id'],'按事件ID查询模拟历史整改记录、设备、视频区间、反例与本机回放链接'),
       'check_rule':(check_rule,['day','area','job'],'按模拟事发日 YYYY-MM-DD、区域及作业查询已发布 SOP 与许可补证项')}

def dispatch(request):
    method=request['method']
    if method=='initialize':
        return dict(protocolVersion=request['params']['protocolVersion'],capabilities={'tools':{}},serverInfo={'name':'workshop-history-w2','version':'1.0'})
    if method=='ping':return {}
    if method=='tools/list':
        return dict(tools=[dict(name=name,description=desc,inputSchema=dict(type='object',properties={k:dict(type='string') for k in keys},required=keys,additionalProperties=False)) for name,(_,keys,desc) in tools.items()])
    if method!='tools/call':raise LookupError()
    p=request['params']
    fn,keys,_=tools[p['name']]
    args=p['arguments']
    if set(args)!=set(keys) or not all(isinstance(x,str) and len(x)<160 for x in args.values()):raise ValueError()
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
    ThreadingHTTPServer((os.getenv('MCP_BIND','127.0.0.1'),18091),Handler).serve_forever()
