import asyncio, httpx, pytest
from app.main import create_app
from app.config import Settings

class Delayed:
    def __init__(self): self.started=asyncio.Event();self.release=asyncio.Event()
    async def classify(self,*args):
        self.started.set();await self.release.wait();return 'bleeding'

@pytest.mark.asyncio
async def test_slow_classifier_does_not_block_other_session_or_pause():
    d=Delayed()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(Settings(),classifier=d)),base_url='http://test') as c:
        s=(await c.post('/api/sessions')).json(); path=f"/api/sessions/{s['session_id']}"
        request=asyncio.create_task(c.post(path+'/turn',json={'revision':0,'action':'message','text':'Fictif'}))
        try:
            await asyncio.wait_for(d.started.wait(),2)
            assert (await asyncio.wait_for(c.post('/api/sessions'),2)).status_code==201
            pause=await asyncio.wait_for(c.post(path+'/turn',json={'revision':0,'action':'pause'}),2)
            assert pause.status_code==200 and pause.json()['paused']
        finally: d.release.set()
        assert (await request).status_code==409
        current=(await c.get(path)).json(); assert current['paused'] and current['record'] is None
