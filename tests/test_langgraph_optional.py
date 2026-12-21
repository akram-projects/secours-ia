import pytest
from app.protocol import load_protocol, JsonRepository
from app.classifier import FixtureClassifier
from app.workflow import Workflow, Session

@pytest.mark.asyncio
async def test_real_langgraph_matches_python():
    pytest.importorskip('langgraph.graph',reason='LangGraph package not installed')
    p=load_protocol(); a=Workflow(p,FixtureClassifier(),JsonRepository(p),'python'); b=Workflow(p,FixtureClassifier(),JsonRepository(p),'langgraph'); sa=sb=Session()
    actions=[('message','Un adulte saigne abondamment du bras'),('message','oui'),('confirm','')]+[('yes','')]*4+[('next',''),('pause',''),('resume','')]
    for action,text in actions:
        sa,ra=await a.run(sa,action,text); sb,rb=await b.run(sb,action,text); assert (sa,ra)==(sb,rb)
