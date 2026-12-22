"""Disposable, synthetic end-to-end QA of every registered original form.

Uses the actual create button, editor COM input, profile action, inspection,
save and reopen. Never submits a document or modifies an original/profile.
"""
import _bootstrap
import argparse,hashlib,json,time,re,zipfile,difflib,threading
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
import pythoncom,win32com.client,win32gui
from PIL import Image,ImageDraw,ImageGrab
from app_core import ROOT,save_json
from hwp_assistant import App,insert,snapshot
from form_inventory import inventory
from form_schema import field_spec
from template_baseline import coordinates,first_text
from hwpx_preserve import inspect_document
from xml.etree import ElementTree as ET

OUT=ROOT/'user_data/qa_all_forms'
PROFILE={'이름':'김검증','회사명':'가상검증기업','대표자':'김검증','부서':'연구개발팀','직위':'연구원',
 '전화번호':'02-0000-0000','전자우편':'qa@example.invalid','주소':'서울특별시 검증로 100',
 '사업자등록번호':'000-00-00000','법인등록번호':'000000-0000000','저장폴더':str(OUT/'documents')}
HEADERS={'종류','유효기간','만료기간','관련법령','제품사진','생산설비사진','생산설비소개','시험항목','품질기준','목표기준','달성실적','검사기준','비고','단위','구분','세부사양','기능','용도','명칭','인증','제조여부'}

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def completion_flow(app,h,label,text,item):
    from qa_original_blank_completion import focus_test_window
    from app_core import MODEL
    h.Run('MoveParaEnd');insert(h,'\r\n');prefix=text[:max(3,len(text)//2)]
    insert(h,prefix);h.Run('MoveParaEnd')
    app.root.withdraw();app.root.update();focus_test_window(int(h.XHwpWindows.Active_XHwpWindow.WindowHandle));snap=snapshot(h)
    app.reset();app.last=snap;app.previous_location=None
    revision=app.keys.revision
    app.workspace.field_draft_busy=True;app.busy=True;app.requested=(snap,revision)
    ctx=app.workspace.context(include_document=True);ctx['field']=label
    delivery=[];put=app.events.put
    def traced_put(event):
        if event[0]=='choices':delivery.append({'count':len(event[1][2]),'foreground':win32gui.GetForegroundWindow(),'target':snap[0]})
        put(event)
    app.events.put=traced_put
    thread=threading.Thread(target=app.generate,args=(snap,revision,'live',MODEL,ctx),daemon=True);thread.start()
    def pump():
        app.last_document_check=time.monotonic();app.last_validation=time.monotonic()
        with patch.object(app.root,'after',return_value='qa'):app.tick()
        app.root.update();pythoncom.PumpWaitingMessages();time.sleep(.02)
    deadline=time.monotonic()+60
    while time.monotonic()<deadline:
        pump()
        if not thread.is_alive() and not app.busy:break
    choices=list(app.choices.items)
    result={'field':label,'prefix':prefix,'choices':[x['insert'] for x in choices],'delivery':delivery,'passed':False}
    try:
        assert choices and app.ghost.visible,'dropdown did not appear: '+app.status.get()
        assert 1<=len(choices)<=4
        app.events.put(('choose',(app.choices.token,0)));pump()
        assert snapshot(h)[2]==prefix+choices[0]['insert'],'completion changed typed prefix'
        h.Run('Undo');h.Run('MoveParaEnd');assert snapshot(h)[2]==prefix,'undo did not restore prefix'
        result['passed']=True
    except Exception as exc:
        result['error']=repr(exc);result['current_snapshot']=repr(snapshot(h));result['requested_snapshot']=repr(snap)
        result['label']=app.label.cget('text');result['revision']=app.keys.revision
    finally:
        app.reset();h.SetPos(snap[1][0],snap[1][1],0);h.Run('MoveSelParaEnd');insert(h,text)
        app.events.put=put;app.workspace.field_draft_busy=False;app.root.deiconify()
    return result

def table_positions(h):
    tables=[];ctrl=h.HeadCtrl
    while ctrl is not None:
        if ctrl.CtrlID=='tbl':
            h.SetPosBySet(ctrl.GetAnchorPos(0));h.FindCtrl();h.Run('ShapeObjTableSelCell')
            cells={};seen=set();pending=[tuple(h.GetPos())]
            while pending:
                pos=pending.pop()
                if not pos[0] or pos[0] in seen:continue
                h.SetPos(*pos);coord=coordinates(h)
                if coord is None:continue
                seen.add(pos[0]);cells[coord]=pos
                for action in ('TableRightCell','TableLowerCell','TableLeftCell','TableUpperCell'):
                    h.SetPos(*pos);h.Run(action);other=tuple(h.GetPos())
                    if other[0] and other[0] not in seen:pending.append(other)
            tables.append(cells)
        ctrl=ctrl.Next
    return tables

def nearby(cell,cells):
    same=[x for x in cells if (x['section'],x['table'])==(cell['section'],cell['table'])]
    left=[x for x in same if x['text'].strip() and x['row']==cell['row'] and x['col']+x['cols']<=cell['col']]
    above=[x for x in same if x['text'].strip() and x['col']<=cell['col']<x['col']+x['cols'] and x['row']<cell['row']]
    labels=[]
    if left:
        candidate=max(left,key=lambda x:x['col'])['text']
        if not re.search(r'기입|기재|작성|^\d+$',candidate) and len(candidate)<60:labels.append(candidate)
    if labels and (field_spec(re.sub(r'\s+','',labels[0])) or re.sub(r'\s+','',labels[0]) in HEADERS):return labels[0]
    headers=[x for x in above if field_spec(re.sub(r'\s+','',x['text'])) or re.sub(r'\s+','',x['text']) in HEADERS]
    if headers:return max(headers,key=lambda x:x['row'])['text']
    if labels:return labels[0]
    if above:labels.append(max(above,key=lambda x:x['row'])['text'])
    return ' / '.join(labels)[:200]

def sample(label,index):
    compact=re.sub(r'\s+','',label)
    if '사진' in compact or '이미지' in compact:return '', 'image'
    if compact in ('목표기준','달성실적','검사기준','품질기준'):return '측정오차 1℃ 이내','short'
    if compact=='기능':return '온도와 습도를 측정하고 이상 상태를 알린다.','narrative'
    if compact=='용도':return '공공시설 환경 점검','short'
    if compact=='명칭':return '검증용 환경감시 장치','product'
    spec=field_spec(re.sub(r'\s+','',label.split(' / ')[0])) or next((field_spec(x) for x in label.split(' / ') if field_spec(x)),None)
    kind=spec['kind'] if spec else ''
    values={'person':'김검증','organization':'가상검증기업','email':'qa@example.invalid','phone':'02-0000-0000',
      'business_id':'000-00-00000','corporate_id':'000000-0000000','address':PROFILE['주소'],'date':'2026-12-17',
      'amount':'1000000','ratio':'10','integer':'2','choice':'해당 없음','product':'검증용 환경감시 장치'}
    if kind=='identifier':return '1'*(spec.get('length') or (10 if '10자리' in compact else 8)),kind
    if kind in values:return values[kind],kind
    if '모델' in compact:return 'QA-100','product'
    if '사진' in compact or '이미지' in compact:return '', 'image'
    if '년도' in compact:return '2026년','date'
    if '일자' in compact or '기간' in compact:return '2026.12.17 ~ 2027.12.16','period'
    if '번호' in compact:return '1'*(10 if '10자리' in compact else 8),'identifier'
    if '수량' in compact or '규모' in compact:return '2','integer'
    if '재질' in compact:return '알루미늄','short'
    if '단위' in compact:return '개','short'
    if '금액' in compact or '단가' in compact or '비용' in compact:return '1000000','amount'
    if '규격' in compact or '치수' in compact:return '100 × 100 × 50 mm','short'
    if '목표' in compact:return '공공시설의 환경 상태를 측정하고 이상 발생 시 담당자에게 알리는 시제품을 개발한다.','narrative'
    if '방법' in compact:return '요구사항을 정리하고 센서 시제품을 제작한 뒤 시험 환경에서 측정값과 알림 동작을 확인한다.','narrative'
    if '사유' in compact:return '제출한 시험 자료가 평가에 반영되었는지 확인하고 해당 근거를 바탕으로 결과를 재검토해 주시기 바랍니다.','narrative'
    if '효과' in compact:return '시설 담당자가 상태 변화를 신속하게 파악하고 점검 업무를 체계적으로 수행할 수 있을 것으로 기대한다.','narrative'
    if '기능' in compact or '소개' in compact or '개요' in compact:return '센서로 시설의 온도와 습도를 측정하고 관리 화면에서 측정 기록과 이상 알림을 확인하는 검증용 장치이다.','narrative'
    if '활용' in compact:return '공공시설의 환경 점검과 유지관리 업무에 활용한다.','narrative'
    if '문제' in compact:return '수작업 점검에서는 상태 변화를 즉시 확인하기 어려워 측정 기록과 알림을 함께 제공할 필요가 있다.','narrative'
    if kind=='narrative':return '검증용 환경감시 장치의 측정 기록과 알림 동작을 확인하고 결과를 정리한다.','narrative'
    return '해당 없음(가상 검증)', 'short'

def plan_cell(cell,cells):
    text=cell['text'].strip();label=nearby(cell,cells)
    same=[x for x in cells if (x['section'],x['table'])==(cell['section'],cell['table'])]
    if any(re.sub(r'\s+','',x['text'])=='작성방법' for x in same if x['row']==0):return 'skip','작성 요령 표',None
    width=max(x['col']+x['cols'] for x in same)
    if '담당자가 직접 작성' in text or '공란으로' in text:return 'skip','기관 작성란',None
    if re.search(r'사진\s*기입',text):return 'image','제품 사진',('', 'image')
    if text in ('개요','제품의 기술혁신성','제품의 시장성','사회적 필요성'):return 'skip','구역 제목',None
    if text.startswith('□') and text.count('□')>=2:
        if '■' in text:return 'skip','기존 선택값',None
        return 'replace',label,(text.replace('□','■',1),'choice')
    if not text:
        if cell['cols']==width and cell.get('height',0)<1800 and not any(x['row']==cell['row'] and x['text'].strip() for x in same):
            return 'skip','구분용 공백행',None
        value,kind=sample(label,cell['row']);return 'image' if kind=='image' else 'fill',label,(value,kind)
    if re.fullmatch(r'년\s*월\s*일',text):return 'replace','작성일',('2026년 12월 17일','date')
    if text and cell['cols']==width and len(text)<35 and cell.get('height',0)<2000:return 'skip','구역 제목',None
    if text.startswith('※') and label and cell['col']>0:return 'append',label,sample(label,cell['row'])
    if cell['col']==0 and len(text)>100 and '※' in text and re.match(r'\d+\.',text):
        title=text.splitlines()[0]
        return 'append',title,('검증용 장치의 센서 측정과 알림 기능을 설명하고, 시제품 시험으로 적용 가능성을 확인한다.','narrative')
    # Leave headings, instructions and existing examples intact. Add a test answer
    # only to explicit input guidance or a label sharing its own input cell.
    direct=field_spec(text)
    right=next((x for x in same if x['row']==cell['row'] and x['col']==cell['col']+cell['cols']),None)
    below=any(x['row']>cell['row'] and x['col']==cell['col'] for x in same)
    if cell['rows']>1 and cell['col']==0:return 'skip','묶음 항목 제목',None
    if direct and (right is None or field_spec(right['text'])) and cell['row']>0 and not (cell['row']==0 and below):
        return 'append',text,sample(text,cell['row'])
    if (re.search(r'기입|기재|작성|000|00대|▸',text) and len(text)<650 and label
        and not re.search(r'작성\s*(요령|방법)|참고|유의사항',text)
        and cell['col']>0 and not re.search(r'^(항목|하위 항목|서식 명)',label)):
        value,kind=sample(label,cell['row']);return 'append',label,(value,kind)
    return 'skip','원본 제목·안내·기존 내용',None

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--ids',default='');parser.add_argument('--map-only',action='store_true');parser.add_argument('--report',default='report.json');parser.add_argument('--completion',action='store_true');args=parser.parse_args()
    OUT.mkdir(exist_ok=True);(OUT/'documents').mkdir(exist_ok=True);(OUT/'screenshots').mkdir(exist_ok=True)
    image=Image.new('RGB',(420,180),'#e4f3ff');ImageDraw.Draw(image).text((35,70),'QA TEST DEVICE - NOT REAL',fill='#183b56');image.save(OUT/'test_device.png')
    pythoncom.CoInitialize();h=None;app=None;rows=[]
    root=tk.Tk()
    # Isolate private settings, registry and OS file association. Real UI/event
    # handlers and document edits run unchanged against this dedicated editor.
    with patch('app_core.Profile.load',return_value=dict(PROFILE)),patch('hwp_assistant.Keys'),patch.object(root,'after',return_value='qa'):
        app=App(root)
    w=app.workspace;w.pending=None;w.text_plans={};w.created={};w.live_validator.store=None
    w.live_validator.semantic=None;w.live_validator.relevance=None;w.live_validator.flow=None
    app.keys.revision=0
    try:
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule');h.XHwpWindows.Active_XHwpWindow.Visible=not args.map_only;app.hwp=h
        items=[x for x in w.engine.catalog if not args.ids or x['id'] in args.ids.split(',')]
        for item in items:
            row={'id':item['id'],'name':item['name'],'passed':False,'cells':[]};rows.append(row)
            source=ROOT/item['path'];before=digest(source)
            try:
                cells=inventory(source)
                with zipfile.ZipFile(source) as z:
                    hp='{http://www.hancom.co.kr/hwpml/2011/paragraph}'
                    for section in dict.fromkeys(c['section'] for c in cells):
                        for ti,table in enumerate(ET.fromstring(z.read(section)).iter(hp+'tbl')):
                            for tc in table.findall('./'+hp+'tr/'+hp+'tc'):
                                addr=tc.find(hp+'cellAddr');size=tc.find(hp+'cellSz')
                                target=next(c for c in cells if c['section']==section and c['table']==ti and c['row']==int(addr.get('rowAddr')) and c['col']==int(addr.get('colAddr')))
                                target['height']=int(size.get('height','0')) if size is not None else 0
                if args.map_only:assert h.Open(str(source),'HWPX','')
                else:
                    w.query.set(item['name']);deadline=time.monotonic()+45
                    while w.results_version!=w.search_version and time.monotonic()<deadline:
                        root.update()
                        with patch.object(root,'after',return_value='qa'):w.poll()
                        time.sleep(.02)
                    selected=next(i for i,(_,found) in enumerate(w.results) if found['id']==item['id'])
                    w.list.selection_clear(0,'end');w.list.selection_set(selected)
                    row['search_selected']=item['id']
                    w.create_button.invoke();deadline=time.monotonic()+30
                    def open_copy(path):assert h.Open(str(path),'HWPX','')
                    while w.creating and time.monotonic()<deadline:
                        root.update()
                        with patch('workspace_ui.os.startfile',side_effect=open_copy),patch('workspace_ui.save_json'),patch.object(root,'after',return_value='qa'):w.poll()
                        time.sleep(.02)
                    assert not w.creating and h.Path and Path(h.Path).parent==OUT/'documents',app.status.get()
                    w.apply_profile_active();row['profile_status']=app.status.get()
                    profile_text=h.GetTextFile('TEXT','');w.apply_profile_active()
                    assert h.GetTextFile('TEXT','')==profile_text,'profile reapply duplicated data'
                    row['profile_idempotent']=True
                positions=table_positions(h);keys=list(dict.fromkeys((c['section'],c['table']) for c in cells))
                assert len(keys)==len(positions),f'table mapping {len(keys)} != {len(positions)}'
                mapping=dict(zip(keys,positions))
                for c in cells:
                    pos=mapping[(c['section'],c['table'])].get((c['row'],c['col']))
                    assert pos is not None,f'missing cell {c}'
                    if args.map_only:continue
                    mode,label,value=plan_cell(c,cells)
                    record={'table':c['table'],'row':c['row'],'col':c['col'],'mode':mode,'label':label};row['cells'].append(record)
                    if mode=='skip':continue
                    h.SetPos(*pos);h.Run('MoveListEnd');current=h.GetPos();s=snapshot(h)
                    if mode=='append':
                        parts=[]
                        for para in range(current[1]+1):
                            h.InitScan(0,0x11,para,0,para,2147483647)
                            try:parts.append(h.GetText()[1])
                            finally:h.ReleaseScan()
                        if re.sub(r'\s+','',''.join(parts))!=re.sub(r'\s+','',c['text']):
                            record['mode']='profile_or_existing';continue
                    if mode=='fill' and s and s[2].strip():record['mode']='profile_or_existing';continue
                    if mode=='image':
                        assert h.InsertPicture(str(OUT/'test_device.png'),True,1,False,False,0,35,15);continue
                    text,kind=value;record['value']=text;record['kind']=kind
                    if args.completion and kind=='narrative' and 'completion' not in row:
                        row['completion']=completion_flow(app,h,label,text,item)
                        continue
                    if mode=='replace':
                        h.SetPos(pos[0],0,0);h.Run('MoveSelListEnd')
                    if mode=='append':text='\r\n'+text
                    insert(h,text);h.Run('MoveParaEnd')
                    if '\n' in text.strip():
                        end=tuple(h.GetPos());parts=[]
                        for para in range(end[1]+1):
                            h.InitScan(0,0x11,para,0,para,2147483647)
                            try:parts.append(h.GetText()[1])
                            finally:h.ReleaseScan()
                        actual=''.join(parts)
                        assert re.sub(r'\s+','',text) in re.sub(r'\s+','',actual),f'multiline read-back failed {record}'
                    else:assert text.strip() in (snapshot(h) or ('','',''))[2],f'input read-back failed {record}'
                row['tables']=len(positions);row['mapped_cells']=len(cells)
                if not args.map_only:
                    path=Path(h.Path);row['output']=str(path)
                    before_check=h.GetTextFile('TEXT','');w.check_document(auto=False)
                    after_check=h.GetTextFile('TEXT','')
                    if after_check!=before_check:
                        row['check_diff']='\n'.join(difflib.unified_diff(before_check.splitlines(),after_check.splitlines(),n=2))
                        raise AssertionError('check changed text: '+row['check_diff'][:1500])
                    row['issues']=w.current_issues
                    assert h.SaveAs(str(path),'HWPX',''), 'save failed'
                    saved=inventory(path)
                    shape=lambda cs:[(c['row'],c['col'],c['rows'],c['cols']) for c in cs]
                    assert shape(cells)==shape(saved),'table geometry changed'
                    h.Clear(1);assert h.Open(str(path),'HWPX',''),'reopen failed'
                    assert h.GetTextFile('TEXT','')==before_check,'saved content differs'
                    row['save_reopen']=True
                    h.Run('MoveDocBegin');root.update()
                    hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
                    win32gui.BringWindowToTop(hwnd)
                    for _ in range(15):root.update();pythoncom.PumpWaitingMessages();time.sleep(.04)
                    ImageGrab.grab(win32gui.GetWindowRect(hwnd)).save(OUT/'screenshots'/f"{item['id']}.png")
                row['original_unchanged']=digest(source)==before;assert row['original_unchanged']
                if row.get('completion'):assert row['completion']['passed'],row['completion'].get('error')
                row['passed']=True
            except Exception as exc:row['error']=repr(exc)
            finally:h.Clear(1)
            save_json(OUT/('mapping.json' if args.map_only else args.report),{'total':len(rows),'passed':sum(r['passed'] for r in rows),'synthetic_data':True,'cases':rows})
            print(json.dumps({k:v for k,v in row.items() if k not in ('cells','issues')},ensure_ascii=False),flush=True)
    finally:
        if app:app.hwp=None;app.close()
        if h:h.Clear(1);h.Quit()
        pythoncom.CoUninitialize()

if __name__=='__main__':main()
