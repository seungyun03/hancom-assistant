"""One frozen, previously unused scenario in each real original form."""
import _bootstrap
import hashlib,json,time,threading,argparse
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
import pythoncom,win32com.client
from app_core import ROOT,MODEL,Engine,reserve_copy,save_json
from hwp_assistant import App,insert,snapshot
from live_validation import field_issues
from qa_all_forms_e2e import table_positions
from qa_original_blank_completion import locate_blank,focus_test_window
from qa_unseen_cases import CASES,STRUCTURED

OUT=ROOT/'user_data/qa_unseen_v1'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def compact(text):return ''.join(text.split())

def main():
    global OUT,CASES,STRUCTURED
    parser=argparse.ArgumentParser();parser.add_argument('--set',choices=['v1','v2','regression','regression_v2'],default='v1');args=parser.parse_args()
    case_file=ROOT/'scripts/qa_unseen_cases.py'
    if args.set in ('v2','regression_v2'):
        from qa_unseen_cases_v2 import CASES as fresh,STRUCTURED as typed
        CASES,STRUCTURED=fresh,typed;case_file=ROOT/'scripts/qa_unseen_cases_v2.py'
        if args.set=='regression_v2':CASES=[CASES[2]]
    if args.set=='regression':CASES=[CASES[i] for i in (1,3,5,9,10)];STRUCTURED=[]
    OUT=ROOT/('user_data/qa_unseen_'+args.set)
    OUT.mkdir(exist_ok=True)
    if (OUT/'results.json').exists():raise RuntimeError('첫 실행 결과를 덮어쓸 수 없습니다. 수정 검증은 별도 회귀 보고서와 새 평가 세트로 실행하세요.')
    engine=Engine();catalog={x['id']:x for x in engine.catalog}
    data_paths=list((ROOT/'data/library/completion').glob('*.json'))
    data_paths += [case_file]
    hashes={str(p):digest(p) for p in data_paths}
    indexed_text='\n'.join(compact(x['text']) for x in engine.corpus)
    indexed_text+='\n'+'\n'.join(compact(p.read_text(encoding='utf-8')) for p in data_paths if p.suffix=='.json')
    overlaps=[x[0] for x in CASES if compact(x[5]) in indexed_text]
    assert not overlaps,overlaps
    save_json(OUT/'protocol.json',{'cases':len(CASES)+len(STRUCTURED),'dataset_hashes':hashes,'exact_prefix_overlap':overlaps,
      'criteria_not_sent_to_model':True,'no_expected_suffix':'Assess context, negation, invented facts, preserved input and UI behaviour; no literal answer matching.',
      'independence_limit':'Exact-match exclusion is not proof against all semantic overlap. These cases become regression cases after their first run.'})
    rows=[];pythoncom.CoInitialize();h=None;app=None;root=tk.Tk();root.withdraw()
    with patch('app_core.Profile.load',return_value={}),patch('hwp_assistant.Keys'),patch.object(root,'after',return_value='qa'):app=App(root)
    root.withdraw();root.update();w=app.workspace;w.pending=None;w.created={};w.live_validator.store=None
    w.live_validator.semantic=None;w.live_validator.relevance=None;w.live_validator.flow=None;w.field_draft_busy=True;app.keys.revision=0
    def pump():
        app.last_document_check=time.monotonic();app.last_validation=time.monotonic()
        with patch.object(root,'after',return_value='qa'):app.tick()
        root.update();pythoncom.PumpWaitingMessages();time.sleep(.02)
    def save():
        save_json(OUT/'results.json',{'cases':rows,'total':len(rows),'recommendation_available':sum(bool(x.get('choices')) for x in rows),
          'mechanical_passed':sum(x.get('mechanical_passed',False) for x in rows),'semantic_review_complete':False,
          'dataset_unchanged':all(digest(Path(p))==sha for p,sha in hashes.items())})
    try:
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule');h.XHwpWindows.Active_XHwpWindow.Visible=True;app.hwp=h
        for case in CASES+STRUCTURED:
            identifier,table,r,c,label,value,criterion=case;structured=case in STRUCTURED;item=catalog[identifier]
            row={'id':identifier,'name':item['name'],'field':label,'input':value,'structured':structured,'criterion':criterion,'mechanical_passed':False};rows.append(row)
            source=ROOT/item['path'];source_hash=digest(source);path=reserve_copy(source,OUT,identifier)
            try:
                assert h.Open(str(path),'HWPX','');w.created[str(path.resolve())]=item;w.live_validator.set_source(source)
                if table is None:pos=locate_blank(h,label)[1]
                else:pos=table_positions(h)[table][(r,c)]
                h.SetPos(*pos);h.Run('MoveListEnd');initial=snapshot(h)
                row['original_cell_text']=initial[2] if initial else ''
                if initial and initial[2].strip():insert(h,'\r\n')
                if structured:
                    insert(h,criterion);h.Run('MoveParaEnd');bad=snapshot(h)
                    issues=w.live_validator.check(h,item['name'],label=label)
                    assert issues,'invalid structured input was accepted'
                    h.SelectText(bad[1][1],0,bad[1][1],bad[1][2]);insert(h,value);h.Run('MoveParaEnd')
                    assert not w.live_validator.check(h,item['name'],label=label),'corrected value still invalid'
                    row['invalid_detected']=True;row['correction_cleared']=True
                else:
                    insert(h,value);h.Run('MoveParaEnd');root.update();focus_test_window(int(h.XHwpWindows.Active_XHwpWindow.WindowHandle))
                    snap=snapshot(h);app.reset();rev=app.keys.revision;app.last=snap;app.previous_location=None;app.requested=(snap,rev);app.busy=True
                    ctx=w.context(include_document=True);ctx['field']=label
                    worker=threading.Thread(target=app.generate,args=(snap,rev,'live',MODEL,ctx),daemon=True);worker.start()
                    deadline=time.monotonic()+90
                    while time.monotonic()<deadline:
                        pump()
                        if not worker.is_alive() and not app.busy:break
                    assert not worker.is_alive(),'model timeout'
                    assert snapshot(h)==snap,'typed text changed before choice'
                    choices=list(app.choices.items);row['choices']=[x['insert'] for x in choices];row['previews']=[x['preview'] for x in choices]
                    row['dropdown_visible']=app.ghost.visible
                    assert len(choices)<=4
                    if choices:
                        assert app.ghost.visible
                        app.events.put(('choose',(app.choices.token,0)));pump();after=snapshot(h)[2]
                        assert after==snap[2]+choices[0]['insert'];h.Run('Undo');h.Run('MoveParaEnd');assert snapshot(h)[2]==snap[2]
                        row['accepted_and_undo']=True
                        # Save the selected candidate through the same UI handler.
                        app.events.put(('choices',(snapshot(h),app.keys.revision,choices)));pump()
                        app.events.put(('choose',(app.choices.token,0)));pump()
                    else:row['quality_issue']='추천 없음 또는 포커스 전환으로 후보가 표시되지 않음'
                    app.reset()
                before=h.GetTextFile('TEXT','');assert h.SaveAs(str(path),'HWPX','');h.Clear(1);assert h.Open(str(path),'HWPX','')
                assert before==h.GetTextFile('TEXT','');assert source_hash==digest(source)
                row['mechanical_passed']=True;row['output']=str(path)
            except Exception as exc:row['error']=repr(exc)
            finally:h.Clear(1)
            save();print(json.dumps(row,ensure_ascii=False),flush=True)
    finally:
        save();app.hwp=None;app.close()
        if h:h.Clear(1);h.Quit()
        pythoncom.CoUninitialize()

if __name__=='__main__':main()
