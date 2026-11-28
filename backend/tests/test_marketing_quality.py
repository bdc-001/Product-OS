from types import SimpleNamespace

from app.services import marketing_manager as manager


def test_source_research_reads_actual_implementation_at_original_sha(monkeypatch):
    sha='a'*40
    body='function startTestCall() {\n  const prompt = savedDraft || publishedPrompt;\n}\n' * 4
    calls=[]
    monkeypatch.setattr('app.services.codebase.latest_snapshot',lambda db: SimpleNamespace(branch='release/2026-09-04'))
    monkeypatch.setattr('app.services.codebase._git',lambda root,*args,**kwargs: calls.append(args) or SimpleNamespace(returncode=0,stdout=body))
    brief={'name':'Agent Testing','source':'mastersheet','description':'Try a real test call before publishing.',
           'source_context':{'sha':sha,'hits':[{'path':'billing-service/static/src/agent-testing/TestCall.tsx','text':'}'},
                                             {'path':'billing-service/docs/plan.md','text':'planned behavior'}]}}
    researched=manager.research_feature(None,brief)
    assert researched['source_context']['hits'][0]['text']==body.rstrip('\n')
    assert len(researched['source_context']['hits'])==1
    assert calls[0][1].startswith(sha+':')
    assert researched['research_version']==3
