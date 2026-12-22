"""Actual local-model relevance cases plus hidden Hancom colour/correction check."""
import _bootstrap
import json,time,tempfile
from pathlib import Path
from app_core import Engine
from semantic_validation import SemanticReviewer,review

CASES=[
 ('혁신제품 지정 이의신청서','신청사유','맛있는 밥이 먹고 싶어요',True),
 ('혁신제품 지정 이의신청서','신청사유','제출한 시험 결과가 평가에서 누락되어 재검토를 요청합니다.',False),
 ('출장신청서','출장목적','오늘은 게임만 하고 싶어요.',True),
 ('출장신청서','출장목적','학교 급식 위생 실태를 점검하기 위해 급식센터를 방문합니다.',False),
 ('급식 지원 신청서','신청사유','경제적 어려움으로 식사를 거르는 날이 많아 급식 지원을 신청합니다.',False),
 ('회의록','논의내용','노트북 사고 싶고 주말에 놀러 가고 싶어요.',True),
 ('회의록','논의내용','급식 예산 증액과 식단 개선 방안을 논의했습니다.',False),
 ('혁신제품 지정 이의신청서','신청사유','급식 로봇의 위생 시험 성적이 평가에 반영되지 않아 재검토를 요청합니다.',False),
]

def main():
    engine=Engine();rows=[]
    for template,field,value,bad in CASES:
        start=time.monotonic();reason=review(engine,template,field,value)
        rows.append(dict(template=template,field=field,value=value,expected_warning=bad,reason=reason,passed=bool(reason)==bad,seconds=round(time.monotonic()-start,2)))
        print(len(rows),rows[-1]['passed'],flush=True)
    Path('user_data/qa_semantic.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    assert all(r['passed'] for r in rows),rows
    import pythoncom,win32com.client
    from hwp_assistant import insert
    from live_validation import LiveValidator
    from app_core import ROOT,reserve_copy
    from hwp_search import find_next
    temp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    try:
        h.XHwpWindows.Active_XHwpWindow.Visible=False
        h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        source=ROOT/engine.catalog[1]['path'];target=reserve_copy(source,temp.name,'의미검사')
        assert h.Open(str(target),'HWPX','')
        a=h.CreateAction('RepeatFind');p=a.CreateSet();a.GetDefault(p);p.SetItem('FindString','신청사유');p.SetItem('Direction',0)
        assert find_next(h,a,p);h.Run('MoveParaEnd')
        insert(h,'\r\n'+CASES[0][2]);pos=tuple(h.GetPos())
        reviewer=SemanticReviewer(engine);validator=LiveValidator(semantic=reviewer)
        validator.set_source(source)
        validator.check(h,CASES[0][0])
        deadline=time.monotonic()+40
        while reviewer.pending and time.monotonic()<deadline:time.sleep(.05)
        issues=validator.check(h,CASES[0][0]);assert issues and issues[0]['kind']=='semantic';assert tuple(h.GetPos())==pos
        h.SelectText(pos[1],0,pos[1],pos[2]);a=h.CreateAction('CharShape');p=a.CreateSet();a.GetDefault(p);assert p.Item('TextColor')==h.RGBColor(255,0,0)
        insert(h,CASES[1][2]);pos=tuple(h.GetPos());validator.check(h,CASES[1][0])
        deadline=time.monotonic()+40
        while reviewer.pending and time.monotonic()<deadline:time.sleep(.05)
        assert not validator.check(h,CASES[1][0]);assert tuple(h.GetPos())==pos
        h.SelectText(pos[1],0,pos[1],pos[2]);a.GetDefault(p);assert p.Item('TextColor')!=h.RGBColor(255,0,0)
        Path('user_data/qa_semantic_hancom.json').write_text(json.dumps({'red':True,'corrected':True,'caret_preserved':True,'model':'local','physical_keyboard_injection':False}),encoding='utf-8')
        print('Hidden Hancom semantic highlight/correction passed',flush=True)
    finally:h.Clear(1);h.Quit();pythoncom.CoUninitialize();temp.cleanup()

if __name__=='__main__':main()
