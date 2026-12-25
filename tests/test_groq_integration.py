import httpx, pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.classifier import RemoteClassifier
from app.main import create_app

S=Settings(classifier='groq',groq_key='fake-secret',allow_cloud=True)

def setup(handler):
    return TestClient(create_app(S,classifier=RemoteClassifier(S,httpx.MockTransport(handler))))

def turn(c,s,action,text=''):
    r=c.post(f"/api/sessions/{s['session_id']}/turn",json={'revision':s['revision'],'action':action,'text':text})
    assert r.status_code==200, r.text
    return {'session_id':s['session_id'],**r.json()}

@pytest.mark.parametrize('code',[401,429,503])
def test_remote_error_no_instruction(code):
    with setup(lambda req:httpx.Response(code,json={'error':'fake-secret'})) as c:
        s=c.post('/api/sessions').json(); s=turn(c,s,'message','Incident fictif')
        assert s['node']=='intake' and s['record'] is None and 'indisponible' in s['notice']
        assert 'fake-secret' not in str(s) and 'fake-secret' not in c.get('/api/health').text
        assert turn(c,s,'pause')['paused']

def test_buttons_bypass_provider_and_confirmation():
    labels=iter(['bleeding','yes']); calls=[]
    def handler(req):
        calls.append(req)
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':'{"label":"'+next(labels)+'"}'}}]})
    with setup(handler) as c:
        s=c.post('/api/sessions').json(); s=turn(c,s,'message','Incident fictif'); assert s['node']=='scene'
        s=turn(c,s,'message','Oui'); assert s['pending']=='yes' and s['record']['node_id']=='scene'
        s=turn(c,s,'confirm'); assert s['node']=='adult'
        s=turn(c,s,'yes'); assert s['node']=='breathing'
        assert len(calls)==2
        assert turn(c,s,'pause')['record'] is None
