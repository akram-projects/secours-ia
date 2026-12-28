import json, httpx, pytest
from app.classifier import parse, RemoteClassifier
from app.config import Settings
from app.protocol import load_protocol, payload, point_id, QdrantRepository, COLLECTION

@pytest.mark.parametrize('raw,stage',[('{"label":"yes"}','intake'),('{"label":"bleeding"}','answer'),('{"label":"unknown","instruction":"bad"}','answer'),('{"label":"free text"}','answer'),('not json','intake')])
def test_invalid_model_output(raw,stage):
    with pytest.raises(ValueError): parse(raw,stage)

def groq_settings():
    return Settings(classifier='groq', allow_cloud=True, groq_key='test-key')

@pytest.mark.asyncio
@pytest.mark.parametrize('stage,expected,label',[('intake',['bleeding','cardiac_arrest','choking','unsupported','non_emergency','unknown'],'bleeding'),('answer',['yes','no','unknown','changed'],'changed')])
async def test_groq_http_contract(stage,expected,label):
    def handler(req):
        assert str(req.url)=='https://api.groq.com/openai/v1/chat/completions'
        assert req.headers['authorization']=='Bearer test-key'
        assert 'test-key' not in str(req.url) and b'test-key' not in req.content
        d=json.loads(req.content); assert d['model']=='openai/gpt-oss-20b' and d['stream'] is False
        schema=d['response_format']['json_schema']; assert schema['strict'] is True
        assert schema['schema']=={'type':'object','properties':{'label':{'type':'string','enum':expected}},'required':['label'],'additionalProperties':False}
        assert set(json.loads(d['messages'][1]['content']))=={'stage','question','user_text'}
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'label':label})}}]})
    assert await RemoteClassifier(groq_settings(),httpx.MockTransport(handler)).classify('fictif',stage,'question')==label

@pytest.mark.asyncio
@pytest.mark.parametrize('code',[401,403,429,500,503,302])
async def test_groq_http_errors(code):
    def handler(req): return httpx.Response(code,headers={'location':'https://example.com'},json={'error':'not shown to user'})
    with pytest.raises(httpx.HTTPStatusError):
        await RemoteClassifier(groq_settings(),httpx.MockTransport(handler)).classify('fictif','intake')

@pytest.mark.asyncio
@pytest.mark.parametrize('choice',[{}, {'finish_reason':'length','message':{'content':'{"label":"bleeding"}'}}, {'finish_reason':'stop','message':{'refusal':'refused','content':'{"label":"bleeding"}'}}, {'finish_reason':'stop','message':{'content':'{"label":"yes"}'}}, {'finish_reason':'stop','message':{'content':'{"label":"bleeding","extra":true}'}}, {'finish_reason':'stop','message':{'content':None}}])
async def test_groq_bad_response(choice):
    with pytest.raises((ValueError,KeyError,TypeError)):
        await RemoteClassifier(groq_settings(),httpx.MockTransport(lambda _:httpx.Response(200,json={'choices':[choice]}))).classify('fictif','intake')

@pytest.mark.asyncio
async def test_groq_timeout():
    def handler(req): raise httpx.ReadTimeout('test',request=req)
    with pytest.raises(httpx.ReadTimeout): await RemoteClassifier(groq_settings(),httpx.MockTransport(handler)).classify('fictif','intake')

@pytest.mark.parametrize('s',[Settings(mode='production'),Settings(classifier='groq'),Settings(classifier='groq',allow_cloud=True),Settings(classifier='groq',groq_key='test-key'),Settings(classifier='groq',allow_cloud=True,groq_key='replace-with-key'),Settings(graph='fake')])
def test_fail_configuration(s):
    with pytest.raises(ValueError): s.validate()

def test_secrets_not_in_repr():
    assert 'test-key' not in repr(groq_settings())

@pytest.mark.asyncio
async def test_qdrant_exact_lookup():
    p=load_protocol();pid=point_id(p,'pressure'); data=payload(p,'pressure')
    def handler(req):
        assert req.method=='GET'; assert req.url.path==f'/collections/{COLLECTION}/points/{pid}'; assert req.headers['api-key']=='readonly'
        return httpx.Response(200,json={'result':{'id':pid,'payload':data}})
    assert await QdrantRepository(p,'http://qdrant','readonly',httpx.MockTransport(handler)).get('pressure')==data

@pytest.mark.asyncio
@pytest.mark.parametrize('variant',['id','version','text','missing','http'])
async def test_qdrant_reject_mismatch(variant):
    p=load_protocol();pid=point_id(p,'pressure'); d=payload(p,'pressure')
    if variant=='version': d['version']='other'
    if variant=='text': d['text']='wrong'
    if variant=='missing': d.pop('approval')
    def handler(req): return httpx.Response(404 if variant=='http' else 200,json={'result':{'id':'other' if variant=='id' else pid,'payload':d}})
    with pytest.raises((ValueError,httpx.HTTPStatusError)):
        await QdrantRepository(p,'http://qdrant',transport=httpx.MockTransport(handler)).get('pressure')

def test_unique_ids_and_scope():
    p=load_protocol(); assert len({point_id(p,k) for k in p.nodes})==len(p.nodes); assert p.approval=='draft_simulation_only'