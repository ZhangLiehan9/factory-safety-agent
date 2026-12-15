from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os

AREA='AREA-D2-DEMO'
DEVICE='DEV-D2-DEMO'
EVENT='walkway_violation'
CASES={'D2-OLD-001':('2026-11-20','WO-D2-OLD'), 'D2-NEW-001':('2026-11-24','WO-D2-NEW'), 'D2-MISSING-001':('2026-11-25','WO-D2-MISSING')}
FIELDS={'get_event_evidence':['event_id'], 'lookup_applicable_rule':['event_type','area_id','occurred_at'], 'get_work_order':['device_id','area_id','occurred_at'], 'get_permit':['work_order_id','area_id','occurred_at']}
def definitions():
    return [{'name':name,'description':name+' (simulated D2 evidence)', 'inputSchema':{'type':'object','properties':{key:{'type':'string'} for key in keys},'required':keys}} for name,keys in FIELDS.items()]
def stamp(day):
    return day+'T10:00:00+08:00'
def lookup(name,args):
    facts, evidence = {}, []
    date=args.get('occurred_at')
    if name=='get_event_evidence' and args.get('event_id') in CASES:
        day,_=CASES[args['event_id']]
        facts=dict(event_id=args['event_id'],event_type=EVENT,area_id=AREA,device_id=DEVICE,occurred_at=stamp(day),observation='绿背心人员沿黄色标线一侧的设备通道行走，右侧绿色通道为空。',classification='candidate')
        evidence=[dict(asset_id='VID-SAFE-0_te23',start_ms=500,end_ms=7000,source='B/M1 samples.csv')]
    elif args.get('area_id')==AREA and date in [stamp(day) for day,_ in CASES.values()]:
        work=next(wo for day,wo in CASES.values() if stamp(day)==date)
        if name=='lookup_applicable_rule' and args.get('event_type')==EVENT:
            new=date[:10]>='2026-11-24'
            clause='SOP-D2-V2-01' if new else 'SOP-D2-V1-01'
            facts=dict(rule_version='v2' if new else 'v1',clause_id=clause, required_evidence=['work_order','permit'] if new else ['work_order'])
            evidence=[dict(asset_id='SIM-SOP-D2',clause_id=clause)]
        elif name=='get_work_order' and args.get('device_id')==DEVICE:
            facts=dict(work_order_id=work,state='valid',area_id=AREA,device_id=DEVICE)
            evidence=[dict(asset_id='SIM-WORK-ORDERS',record_id=work)]
        elif name=='get_permit' and work=='WO-D2-NEW' and args.get('work_order_id')==work:
            facts=dict(permit_id='PERMIT-D2-NEW',state='valid',area_id=AREA)
            evidence=[dict(asset_id='SIM-PERMITS',record_id='PERMIT-D2-NEW')]
    return dict(status='ok' if facts else 'not_found',facts=facts,evidence=evidence,is_simulated=True)

class MCP(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_error(405)
    def do_POST(self):
        if self.path != '/mcp':
            self.send_error(404)
            return
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        method = request.get('method')
        params = request.get('params', {})
        if 'id' not in request:
            self.send_response(202)
            self.end_headers()
            return
        response = {'jsonrpc': '2.0', 'id': request['id']}
        if method == 'initialize':
            result = {'protocolVersion': params.get('protocolVersion', '2025-03-26'),
                      'capabilities': {'tools': {}},
                      'serverInfo': {'name': 'workshop-safety-d2', 'version': '1.0.0'}}
        elif method == 'tools/list':
            result = {'tools': definitions()}
        elif method == 'tools/call' and params.get('name') in FIELDS:
            value = lookup(params['name'],params.get('arguments',{}))
            result = {'content': [{'type': 'text', 'text': json.dumps(value)}]}
        elif method == 'ping':
            result = {}
        else:
            result = None
            response['error'] = {'code': -32601, 'message': 'Unknown method or invalid tool call'}
        if result is not None:
            response['result'] = result
        body = json.dumps(response).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

HTTPServer((os.environ['D1_BIND'], 18082), MCP).serve_forever()

