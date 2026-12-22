"""Fast grammatical phrase continuations while the writer is still opening a clause."""
import re
from completion_bank import fragment_span
from form_schema import field_spec

def phrase_choices(prefix,field='',template='',position=None,limit=4):
    spec=field_spec(field)
    if spec and spec['kind']!='narrative':return []
    start,fragment=fragment_span(prefix)
    if not fragment or len(fragment)>35:return []
    context=' '.join((prefix,field,template,str(position or {})))
    product='제품' in context
    noun='제품' if product else ('과제' if '연구개발' in context or '개발' in field else '사업' if '사업' in context else '내용')
    if '이의' in context:
        endings=['에 대한 평가 결과에 대해','의 평가 내용과 관련하여','에 대한 검토 의견을','과 관련된 자료를']
    elif '효과' in field:
        endings=['의 기대효과를','의 활용 효과를','의 적용 효과를','과 관련된 기대효과를']
    elif '목표' in field:
        endings=['의 개발 목표를','의 개발 방향을','의 활용 목표를','과 관련된 개발 내용을']
    elif '방법' in field:
        endings=['의 개발 방법을','의 개발 절차를','의 검증 방법을','과 관련된 개발 과정을']
    elif re.search('사유|필요성|목적',field):
        endings=['의 필요성을','의 도입 목적을','의 활용 방안을','과 관련된 사항을']
    else:
        endings=['의 특징을','의 성능을','의 활용 방안을','과 관련된 내용을']
    particle='과' if (ord(noun[-1])-0xac00)%28 else '와'
    endings=[particle+e[1:] if e.startswith('과 ') else e for e in endings]
    subjects=['저는 이 ','저희는 이 ','저희 회사는 이 ','당사는 이 ','이 ','본 ','해당 ']
    full=[s+noun+end for s in subjects for end in endings]
    # Preserve a space the user already entered rather than producing "제품 의".
    full += [s+noun+' 관련 '+tail for s in subjects for tail in ('내용을','자료를','특징을','의견을')]
    full += ['저는 '+noun+'의 '+tail for tail in ('특징을','성능을','활용 방안을','관련 내용을')]
    result=[];seen=set()
    for sentence in full:
        if not sentence.startswith(fragment) or len(sentence)<=len(fragment):continue
        suffix=sentence[len(fragment):]
        if not suffix.strip() or suffix in seen:continue
        seen.add(suffix)
        result.append({'mode':'append','remove':'','insert':suffix,'preview':prefix+suffix,
                       'text':suffix,'kind':'phrase','source':'grammatical-phrase', 'complete_sentence':False})
        if len(result)>=min(4,limit):break
    return result
