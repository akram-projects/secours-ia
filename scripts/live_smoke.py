"""Run AFTER Docker/model provisioning. Uses fictitious text only; never calls emergency services."""
import argparse, httpx
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8000');p.add_argument('--classifier',default='groq');p.add_argument('--graph',default='langgraph');p.add_argument('--repository',default='qdrant');a=p.parse_args()
with httpx.Client(base_url=a.url,timeout=30,trust_env=False) as c:
    def json(method,path,**kwargs):
        r=c.request(method,path,**kwargs);r.raise_for_status();return r.json()
    health=json('GET','/api/health');assert (health['classifier'],health['graph'],health['repository'])==(a.classifier,a.graph,a.repository),health
    s=json('POST','/api/sessions');token=s['session_id']
    try:
        def turn(action,text=''):
            global s
            s=json('POST',f'/api/sessions/{token}/turn',json={'action':action,'text':text,'revision':s['revision']});assert not s['error'],s;return s
        assert turn('message','Un adulte saigne abondamment du bras')['node']=='scene',s
        for node in ['adult','breathing','wound','object','pressure']:
            assert turn('yes')['node']==node,s
        assert s['record']['approval']=='draft_simulation_only'
        assert turn('pause')['record'] is None
        assert turn('resume')['node']=='intake'
        print('PASS: live integration path',health)
    finally: c.delete(f'/api/sessions/{token}').raise_for_status()
