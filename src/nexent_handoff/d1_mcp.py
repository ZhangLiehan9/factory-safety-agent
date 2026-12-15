from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os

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
                      'serverInfo': {'name': 'workshop-safety-d1', 'version': '1.0.0'}}
        elif method == 'tools/list':
            result = {'tools': [{'name': 'd1_ping', 'description': 'Return the D1 test marker.',
                       'inputSchema': {'type': 'object', 'properties': {'case_id': {'type': 'string'}},
                                       'required': ['case_id']}}]}
        elif method == 'tools/call' and params.get('name') == 'd1_ping' and isinstance(params.get('arguments', {}).get('case_id'), str):
            value = {'case_id': params['arguments']['case_id'], 'status': 'ok', 'marker': 'D1-MCP-OK'}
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

HTTPServer((os.environ['D1_BIND'], 18081), MCP).serve_forever()

