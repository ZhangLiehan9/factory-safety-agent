"""Run the portable read-only MCP profile without legacy servers."""
import os,json
import readonly_mcp as m
import business as b
from ontology import extract
def inspect_event(event_id):
    card=b.cards.get(event_id)
    if not card:return {'error':'未匹配事件，请核对编号'}
    return {'event':event_id,'observations':card.get('observations'),'device':card.get('device_id'),'status':card.get('status'),'interval_ms':[card.get('evidence',{}).get(k) for k in ['start_ms','end_ms']],'notice':'模拟关联，须人工复核'}
def verify_order(event_id,order):
    device=b.cards.get(event_id,{}).get('device_id')
    for block in b.read(b.data/'工单记录.md').split('## 工单：')[1:]:
        if device and block.splitlines()[0].strip()==order and '- event_id：'+event_id in block.splitlines() and '- device_id：'+device in block.splitlines():
            return dict(event=event_id,device=device,order=order,window=next((x for x in block.splitlines() if '授权时段' in x),None),missing=['准确事发时刻'],source='工单记录.md')
    return {'error':'缺少匹配的授权工单'}
m.tools.update(inspect_event=(inspect_event,['event_id'],'按编号提取事件卡观察与原片区间'),verify_order=(verify_order,['event_id','order'],'按事件和设备核对模拟工单，保留缺项'),propose_edges=(extract,['text'],'抽取单行模拟检修条款候选，不发布'))
if __name__=='__main__':m.ThreadingHTTPServer((os.getenv('MCP_BIND','127.0.0.1'),18126),m.Handler).serve_forever()
