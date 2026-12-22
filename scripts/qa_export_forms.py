"""Export the completed disposable QA documents for visual review."""
import _bootstrap
import json,time
from pathlib import Path
import pythoncom,win32com.client,pymupdf
from PIL import Image,ImageDraw,ImageFont
from app_core import ROOT,save_json

def main():
    directory=ROOT/'user_data/qa_all_forms';report=json.loads((directory/'final_report.json').read_text(encoding='utf-8'))
    pdfdir=directory/'pdf';pdfdir.mkdir(exist_ok=True);cards=[];results=[]
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',15)
    pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    try:
        h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule');h.XHwpWindows.Active_XHwpWindow.Visible=False
        for index,row in enumerate(report['cases']):
            if not row.get('save_reopen'):continue
            assert h.Open(row['output'],'HWPX','')
            target=pdfdir/(row['id']+'.pdf');assert h.SaveAs(str(target),'PDF','')
            h.Clear(1)
            with pymupdf.open(target) as document:
                # First and last pages expose page overflow and end-of-form omissions.
                card=Image.new('RGB',(640,500),'white');draw=ImageDraw.Draw(card)
                draw.text((8,5),row['name'][:40],font=font,fill='black')
                for slot,page in enumerate(sorted({0,len(document)-1})):
                    pix=document[page].get_pixmap(matrix=pymupdf.Matrix(.6,.6),alpha=False)
                    im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples);im.thumbnail((310,445))
                    card.paste(im,(slot*320,32));draw.text((slot*320+5,477),f'{page+1}/{len(document)}',font=font,fill='black')
                cards.append(card);results.append({'id':row['id'],'pages':len(document),'pdf':str(target)})
                print(row['id'],len(document),'pages',flush=True)
        for start in range(0,len(cards),6):
            chunk=cards[start:start+6];sheet=Image.new('RGB',(1280,500*((len(chunk)+1)//2)),'#eeeeee')
            for i,card in enumerate(chunk):sheet.paste(card,((i%2)*640,(i//2)*500))
            sheet.save(directory/f'overview_{start//6+1}.png')
        save_json(directory/'visual_report.json',results)
    finally:h.Clear(1);h.Quit();pythoncom.CoUninitialize()

if __name__=='__main__':main()
