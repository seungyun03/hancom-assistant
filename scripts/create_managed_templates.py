"""Create application-owned editable templates in a hidden, separate Hancom instance."""
import _bootstrap
import base64,json
from pathlib import Path
import win32com.client
ROOT=Path(__file__).resolve().parent.parent
def main():
    dest=ROOT/'data/library/managed';dest.mkdir(parents=True,exist_ok=True)
    definitions=[
        ('출장비 신청서','출장 경비 여비 교통비 숙박비 비용 신청 정산',['출장목적','출장시작일','출장종료일','신청금액','적용한도','신청사유']),
        ('출장 결과보고서','출장 다녀온 결과 보고 방문 업무 성과',['출장목적','출장시작일','출장종료일','주요내용','출장결과','후속조치']),
        ('회의록','회의 논의 협의 참석자 결정사항 기록',['회의명','회의일','참석자','안건','논의내용','결정사항','후속조치']),
        ('업무 추진계획서','사업 업무 추진 계획 배경 목적 일정 예산',['사업명','추진배경','추진목적','주요내용','시작일','종료일','예산','기대효과']),
        ('지출 신청서','물품 구입 구매 지출 비용 결제 신청',['지출목적','신청금액','적용한도','지출내역','신청사유'])]
    catalog=[]
    h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    try:
        if not h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule'):
            raise RuntimeError('Installed Hancom file-access module unavailable')
        def write(text):
            action=h.CreateAction('InsertText');p=action.CreateSet();p.SetItem('Text',text);action.Execute(p)
        for index,(name,description,fields) in enumerate(definitions):
            if index:h.Clear(1)
            h.XHwpWindows.Active_XHwpWindow.Visible=False
            write(name+'\r\n\r\n')
            for field in ['이름','부서','직위','전화번호','작성일']+fields+['서명']:
                write(field+' : ')
                h.CreateField('입력', '', field)
                h.MoveToField(field,True,False,False)
                h.Run('MoveRight');write('\r\n\r\n')
            path=dest/f'{index+1}.hwpx'
            if not h.SaveAs(str(path),'HWPX',''):raise RuntimeError('Template save failed')
            record={'id':f'managed_{index+1}','name':name+' · 앱 기본 서식','description':description,
                'path':str(path.relative_to(ROOT)),'kind':'managed','source_url':'','department':'공통',
                'search_text':name+' '+description+' '+' '.join(fields),
                'fields':{x:x for x in ['이름','부서','직위','전화번호','작성일']+fields+['서명']},
                'rules':[]}
            if '신청금액' in fields:record['rules'].append({'type':'max_field','field':'신청금액','limit_field':'적용한도','source':'사용자가 입력한 적용한도'})
            if '출장시작일' in fields:record['rules'].append({'type':'date_order','field':'출장종료일','start_field':'출장시작일'})
            if '시작일' in fields:record['rules'].append({'type':'date_order','field':'종료일','start_field':'시작일'})
            catalog.append(record)
            print('created',name,'fields',h.GetFieldList(0,0),flush=True)
        (ROOT/'data/library/managed_catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    finally:h.Clear(1);h.Quit()
if __name__=='__main__':main()
