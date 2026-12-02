#!/usr/bin/env python3
"""NovelScore X integration tests against the existing ULF ledger."""
from pathlib import Path
import tempfile
import ledger
import novel_score_x


def make_committed_project(td):
    root = Path(td) / 'novel'; root.mkdir()
    (root/'draft').mkdir()
    (root/'chapters'/'vol01').mkdir(parents=True)
    state = {
        'world_model': {'schema':'ulf-world-v1', 'tracked_dimensions':['spatial','knowledge','memory','relationships','causality'], 'tracked_characters':['hero','companion'], 'strict_spatial':True},
        'characters': {'hero': {'location':{'place_id':'home','certainty':'known'}, 'knowledge':{}, 'memory':{}, 'has_key':True}, 'companion': {'location':{'place_id':'street','certainty':'known'}, 'knowledge':{}, 'memory':{}}},
        'items': {'key': {'holder':'hero'}},
        'locations': {'home': {'name':'家','zones':[],'connections':{'street':True}}, 'street': {'name':'街口','zones':[],'connections':{'home':True}}},
        'relationships':{}, 'debts':{}, 'tasks':{}, 'plot_threads':{}, 'timeline':{'world_clock':{'tick':0}}, 'world_facts':{}
    }
    ledger.init_project(root, baseline_state=state)
    draft=root/'draft'/'ch0001.md'; card=root/'draft'/'ch0001.card.md'
    draft.write_text('# 第一章\n主角从家中走到街口，把钥匙交给了同伴。\n',encoding='utf-8')
    card.write_text('# 单章卡\n',encoding='utf-8')
    events={'schema':'ulf-events-v2','chapter':1,'no_change_reason':'','view_change_reason':'','checked_dimensions':['spatial','knowledge','memory','relationships','causality'],'events':[
      {'id':'ch0001-e001','op':'set','kind':'movement','path':'/characters/hero/location','before':{'place_id':'home','certainty':'known'},'after':{'place_id':'street','certainty':'known'},'reason':'主角移动到街口','causality':{'mode':'autonomous','caused_by':[],'explanation':'主角主动离开家中前往街口，行动有明确起因。'},'evidence':{'source':'draft/ch0001.md','anchor':'主角从家中走到街口'}},
      {'id':'ch0001-e002','op':'set','kind':'inventory','path':'/items/key/holder','before':'hero','after':'companion','reason':'钥匙持有人变化','causality':{'mode':'triggered','caused_by':['ch0001-e001'],'explanation':'两人会面后，主角将钥匙交给同伴。'},'evidence':{'source':'draft/ch0001.md','anchor':'把钥匙交给了同伴'}}]}
    ledger.write_json(root/'ledger'/'ulf'/'changes'/'ch0001.json',events)
    ledger.preflight(root,1,draft,card)
    (root/'chapters'/'vol01'/'ch0001.md').write_bytes(draft.read_bytes())
    ledger.finalize(root,1)
    return root


def run():
    empty = novel_score_x._event_diagnostics([], "")
    assert novel_score_x._score(empty)["score"] is None
    assert empty["not_applicable"]
    print('PASS｜零状态事件章标记不适用，不误给满分')
    with tempfile.TemporaryDirectory() as td:
        root=make_committed_project(td)
        report=novel_score_x.build_report(root)
        assert report['mode']=='READ_ONLY_DIAGNOSTIC'
        assert report['summary']['chapters_scored']==1
        assert report['summary']['events_scored']==2
        m=report['chapters'][0]['metrics']
        assert m['anchor_rate']==1.0
        assert m['causal_documentation_rate']==1.0
        assert report['chapters'][0]['structural_evidence_index']['score'] > 80
        assert len(report['unmeasured']) >= 5
        before=ledger.load_and_replay(root)['root']
        novel_score_x.build_report(root)
        after=ledger.load_and_replay(root)['root']
        assert before==after, 'scoring must not mutate ULF'
        published=root/'chapters'/'vol01'/'ch0001.md'
        published.write_text(published.read_text(encoding='utf-8') + '静默改动。\n',encoding='utf-8')
        try:
            novel_score_x.build_report(root)
        except ledger.LedgerError:
            pass
        else:
            raise AssertionError('tampered ULF-bound chapter must block scoring')
    print('PASS｜NovelScore X读取真实ULF提交链并生成结构证据报告')
    print('PASS｜精确锚句、因果说明、状态变化和事件类型可复核')
    print('PASS｜评分前后ULF全局指纹不变（只读）')
    print('PASS｜已提交正文哈希被改动时，原ULF重放先行阻断评分')
    print('PASS｜报告明确列出不可由账本证明的文学质量维度')


if __name__=='__main__': run()
