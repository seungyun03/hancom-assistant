"""Minimal Korean service deck with five embedded, real UI animated GIFs."""
import json,zipfile
from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.util import Inches,Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN,MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.oxml.ns import qn

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'deliverables/service_intro';MEDIA=OUT/'media';EMBED=OUT/'embedded_gifs'
EMBED.mkdir(exist_ok=True)
NAVY='173C56';BLUE='248ACA';SKY='EAF6FF';WHITE='FFFFFF'
FONT='맑은 고딕'

def main():
    prs=Presentation();prs.slide_width=Inches(13.333333);prs.slide_height=Inches(7.5)
    prs.core_properties.title='한글 작성 도우미';prs.core_properties.subject='서비스 소개'
    prs.core_properties.author='Hancom Assistant'
    def slide():
        s=prs.slides.add_slide(prs.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=RGBColor.from_string(WHITE);return s
    def box(s,x,y,w,h,color,rounded=False):
        sh=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h))
        sh.fill.solid();sh.fill.fore_color.rgb=RGBColor.from_string(color);sh.line.fill.background()
        sh._element.spPr.append(OxmlElement('a:effectLst'))
        for effect in sh._element.iter(qn('a:effectRef')):effect.set('idx','0')
        if rounded:sh.adjustments[0]=.12
        return sh
    def text(s,value,x,y,w,h,size=40,bold=True,color=NAVY,center=False):
        sh=s.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=sh.text_frame
        tf.clear();tf.margin_left=0;tf.margin_right=0;tf.margin_top=0;tf.margin_bottom=0;tf.vertical_anchor=MSO_ANCHOR.MIDDLE
        p=tf.paragraphs[0];p.alignment=PP_ALIGN.CENTER if center else PP_ALIGN.LEFT
        r=p.add_run();r.text=value;r.font.name=FONT;r.font.size=Pt(size);r.font.bold=bold;r.font.color.rgb=RGBColor.from_string(color)
        ea=OxmlElement('a:ea');ea.set('typeface',FONT);r._r.get_or_add_rPr().append(ea)
        return sh
    s=slide();box(s,0,0,13.333333,.16,SKY);text(s,'한글 작성 도우미',.6,2.7,12.133333,1.5,62,center=True);box(s,5.75,4.45,1.833333,.075,BLUE)
    titles=['서식 검색','내 정보 자동입력','문맥 자동완성','초안 작성','오류 검사','문장 적합성 평가']
    s=slide();text(s,'목차',.7,.38,11.9,.8,40)
    for i,title in enumerate(['사용 대상','핵심 기능']):
        y=2.2+i*1.65;box(s,1.45,y,10.43,1.25,SKY,True)
        text(s,f'{i+1:02}',1.8,y,.85,1.25,28,color=BLUE);text(s,title,2.9,y,8.3,1.25,36)
    s=slide();box(s,0,0,.16,7.5,SKY);text(s,'프로토타입 사용 대상',.7,.28,11.9,.84,38)
    for i,(label,value) in enumerate([
        ('대상 업무','중소벤처기업부 혁신제품 지정'),
        ('사용자','중소기업의 제품 인증·신청 담당자'),
        ('시나리오','신청 서류 작성 · 평가 결과 이의신청')]):
        y=1.65+i*1.65;box(s,.8,y,11.73,1.35,SKY,True)
        text(s,label,1.15,y,2,1.35,25,color=BLUE)
        text(s,value,3.15,y,9.0,1.35,29)
    s.notes_slide.notes_text_frame.text='보유한 공공기관 혁신제품 지정 서식을 바탕으로 정의한 프로토타입 페르소나입니다. 해당 기관의 공식 도입 또는 운영을 의미하지 않습니다.'
    report=json.loads((OUT/'capture_report.json').read_text(encoding='utf-8'))
    for i,(name,title) in enumerate(zip(['01_search','02_profile','03_completion','04_draft','05_validation','06_sentence'],titles)):
        source=Image.open(MEDIA/(name+'.gif'));frames=[];durations=[]
        poster_path=MEDIA/(name+'_poster.png')
        poster=Image.open(poster_path if poster_path.exists() else MEDIA/(name+'.png')).convert('RGB')
        crops={'01_search':(0,0,1182,640),'02_profile':(0,0,1800,680),
               '03_completion':(130,260,1320,650),'04_draft':(180,650,1210,920),
               '05_validation':(0,45,1800,650),'06_sentence':(170,130,1240,430)}
        crop=crops[name]
        if name=='04_draft':poster=Image.open(MEDIA/(name+'.png')).convert('RGB')
        poster=poster.crop(crop)
        frames.append(poster.quantize(colors=128));durations.append(1400)
        for n in range(source.n_frames):
            if name=='04_draft' and n not in (0,source.n_frames-1):continue
            source.seek(n);frames.append(source.convert('RGB').crop(crop).quantize(colors=128));durations.append(source.info.get('duration',500))
        gif=EMBED/(name+'.gif');frames[0].save(gif,save_all=True,append_images=frames[1:],duration=durations,loop=0,disposal=2,optimize=False)
        s=slide();box(s,0,0,.16,7.5,SKY);text(s,title,.7,.28,11.9,.84,38)
        iw,ih=poster.size;scale=min(12.05/iw,5.94/ih);width=iw*scale;height=ih*scale
        x=(13.333333-width)/2;y=1.23+(5.94-height)/2
        s.shapes.add_picture(str(gif),Inches(x),Inches(y),width=Inches(width),height=Inches(height))
        s.notes_slide.notes_text_frame.text='실제 프로그램과 원본 서식 복사본을 자동 조작해 촬영한 시연입니다. 가상 사용자 정보를 사용했습니다. 모델 응답 대기 구간은 단축했습니다. GIF는 슬라이드 쇼에서 반복 재생됩니다.'
        if name=='04_draft':s.notes_slide.notes_text_frame.text+=' 초안 미리보기 구간은 생략하고 입력 메모와 적용 결과를 보여줍니다.'
    s=slide();text(s,'감사합니다',.6,3.0,12.133333,1.5,66,center=True)
    path=OUT/'한글작성도우미_서비스소개_수정본.pptx';prs.save(path)
    with zipfile.ZipFile(path) as z:
        gifs=[n for n in z.namelist() if n.startswith('ppt/media/') and n.endswith('.gif')]
        assert len(gifs)==6
        import io
        for name in gifs:assert Image.open(io.BytesIO(z.read(name))).n_frames>1
    result={'slides':len(prs.slides),'embedded_animated_gifs':len(gifs),'pptx':str(path),'bytes':path.stat().st_size,
            'visible_text':[[sh.text for sh in s.shapes if sh.has_text_frame and sh.text] for s in prs.slides]}
    (OUT/'deck_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True,indent=2),flush=True)

if __name__=='__main__':main()
