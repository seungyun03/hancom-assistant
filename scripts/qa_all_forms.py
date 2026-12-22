"""All-catalog hidden Hancom QA with per-field typing, correction and caret checks."""
import _bootstrap
import json,tempfile,time,hashlib,zipfile,re
from pathlib import Path
from collections import Counter
import pythoncom,win32com.client
from app_core import ROOT,Engine,reserve_copy
from form_inventory import inventory
from form_schema import field_spec,validate_value,compact
from live_validation import LiveValidator,cell_label
from hwp_assistant import insert
from test_form_schema import CASES
from hwp_search import find_next

def main():
    pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject');report=[]
    try:
        h.XHwpWindows.Active_XHwpWindow.Visible=False
        assert h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            for item in Engine().catalog:
                start=time.monotonic();source=ROOT/item['path'];digest=hashlib.sha256(source.read_bytes()).hexdigest()
                cells=inventory(source);headings={c['label']:c['spec'] for c in cells if c['spec']}
                row={'id':item['id'],'name':item['name'],'cells':len(cells),'typed_headings':len(headings),'types':dict(Counter(s['kind'] for s in headings.values())),'checks':[]}
                target=reserve_copy(source,temp,item['id']);assert h.Open(str(target),'HWPX','')
                validator=LiveValidator();validator.set_source(source)
                work=[]
                for label,spec in headings.items():
                    h.Run('MoveDocBegin');a=h.CreateAction('RepeatFind');p=a.CreateSet();a.GetDefault(p)
                    p.SetItem('FindString',label);p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
                    visited=set();lists=set()
                    for _ in range(1000):
                        if not find_next(h,a,p):break
                        h.Run('MoveParaEnd');at=tuple(h.GetPos())
                        if at in visited:break
                        visited.add(at)
                        h.InitScan(0,0x11,0,0,0,2147483647)
                        try:first=h.GetText()[1].strip()
                        finally:h.ReleaseScan()
                        if at[0] and at[0] not in lists and compact(first).rstrip(':：')==compact(label).rstrip(':：'):
                            lists.add(at[0]);h.SetPos(at[0],0,0);h.Run('MoveParaEnd');work.append((label,spec,tuple(h.GetPos())))
                        h.SetPos(*at)
                    if not lists:row['checks'].append({'label':label,'kind':spec['kind'],'passed':False,'error':'No exact heading found'})
                for label,spec,origin in work:
                    check={'label':label,'kind':spec['kind'],'list':origin[0]}
                    try:
                        good,bad=CASES[spec['kind']]
                        if spec['length']:good='1'*spec['length']
                        assert not validate_value(good,spec)[0],'valid rejected'
                        assert validate_value(bad,spec)[0],'invalid accepted'
                        h.SetPos(*origin)
                        # Append into the actual label cell, leaving its original contents intact.
                        canonical=lambda s:re.sub(r'\(\d{1,2}자리\)$','',compact(s).rstrip(':：'))
                        assert canonical(cell_label(h))==canonical(label),('label recognition',cell_label(h))
                        assert insert(h,'\r\n'+bad);badpos=tuple(h.GetPos())
                        errors=validator.check(h,item['name']);assert errors,'no live error';assert tuple(h.GetPos())==badpos,'caret moved'
                        issue=errors[0];assert h.SelectText(badpos[1],issue['start'],badpos[1],issue['end'])
                        shape=h.CreateAction('CharShape');params=shape.CreateSet();shape.GetDefault(params)
                        assert params.Item('TextColor')==h.RGBColor(255,0,0),'not red'
                        h.SetPos(*badpos);assert h.SelectText(badpos[1],0,badpos[1],badpos[2]);assert insert(h,good)
                        goodpos=tuple(h.GetPos());assert not validator.check(h,item['name']),'correction still flagged'
                        assert h.SelectText(goodpos[1],0,goodpos[1],goodpos[2]);shape.GetDefault(params)
                        assert params.Item('TextColor')!=h.RGBColor(255,0,0),'red not restored'
                        h.SetPos(*goodpos);assert h.SelectText(origin[1],origin[2],goodpos[1],goodpos[2]);h.Run('Delete');h.SetPos(*origin)
                        check['passed']=True
                    except Exception as exc:
                        check.update(passed=False,error=str(exc));h.Clear(1);assert h.Open(str(target),'HWPX','');validator=LiveValidator();validator.set_source(source)
                    row['checks'].append(check)
                row['source_unchanged']=hashlib.sha256(source.read_bytes()).hexdigest()==digest
                row['hidden']=not h.XHwpWindows.Active_XHwpWindow.Visible
                saved=Path(temp)/(item['id']+'_saved.hwpx');row['save']=bool(h.SaveAs(str(saved),'HWPX',''))
                h.Clear(1);row['reopen']=bool(h.Open(str(saved),'HWPX',''));h.Clear(1)
                row['seconds']=round(time.monotonic()-start,2);report.append(row)
                (ROOT/'user_data/qa_all_forms.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
                print(len(report),len(row['checks']),sum(not c['passed'] for c in row['checks']),flush=True)
    finally:h.Clear(1);h.Quit();pythoncom.CoUninitialize()
    return 0 if all(all(c['passed'] for c in r['checks']) and r['source_unchanged'] and r['save'] and r['reopen'] for r in report) else 1
if __name__=='__main__':raise SystemExit(main())
