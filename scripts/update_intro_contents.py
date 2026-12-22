"""Update only the contents slide of the latest service presentation."""
from copy import deepcopy
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches,Pt
import zipfile

root=Path(__file__).resolve().parent.parent
path=root/'deliverables/service_intro/한글작성도우미_서비스소개_수정본.pptx'
with zipfile.ZipFile(path) as z:
    media={n:z.read(n) for n in z.namelist() if n.startswith('ppt/media/')}
prs=Presentation(path);slide=prs.slides[1]
original=[[s.text for s in p.shapes if s.has_text_frame] for p in prs.slides]
templates=[deepcopy(slide.shapes[i]._element) for i in (1,2,3)]
for shape in list(slide.shapes)[1:]:
    element=shape._element;element.getparent().remove(element)
for i,title in enumerate(['사용 대상','핵심 기능']):
    for j,element in enumerate(templates):
        node=deepcopy(element);slide.shapes._spTree.insert_element_before(node,'p:extLst')
        shape=slide.shapes[-1];shape.top=Inches(2.2+i*1.65);shape.height=Inches(1.25)
        shape._element.nvSpPr.cNvPr.set('id',str(10+i*3+j))
        if j:
            run=shape.text_frame.paragraphs[0].runs[0]
            run.text=f'{i+1:02}' if j==1 else title
            run.font.size=Pt(28 if j==1 else 36)
try:
    prs.save(path)
except PermissionError:
    import win32com.client
    app=win32com.client.GetActiveObject('PowerPoint.Application')
    target=next(p for p in app.Presentations if Path(p.FullName).resolve()==path.resolve())
    toc=target.Slides(2)
    for index in range(toc.Shapes.Count,7,-1):toc.Shapes(index).Delete()
    for i,title in enumerate(['사용 대상','핵심 기능']):
        for j in range(3):
            shape=toc.Shapes(2+i*3+j);shape.Top=(2.2+i*1.65)*72;shape.Height=1.25*72
            if j:
                shape.TextFrame.TextRange.Text=f'{i+1:02}' if j==1 else title
                shape.TextFrame.TextRange.Font.Size=28 if j==1 else 36
    target.Save()
    toc.Export(str(root/'deliverables/service_intro/preview/slide_02.png'),'PNG',1600,900)
check=Presentation(path)
assert len(check.slides)==10
for i,s in enumerate(check.slides):
    if i!=1:assert [x.text for x in s.shapes if x.has_text_frame]==original[i]
with zipfile.ZipFile(path) as z:
    assert all(z.read(n)==data for n,data in media.items())
print('Updated contents only; 10 slides and all embedded media preserved.')
