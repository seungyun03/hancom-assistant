"""Local, deterministic drafting policy shared by suggestions and validation."""
import re

NARRATIVE = ('신청사유','출장목적','추진목적','추진배경','주요내용','출장결과','논의내용','후속조치')
ANSWER_FORMAT = {'type':'object','properties':{'text':{'type':'string'}},'required':['text'],'additionalProperties':False}

def answer_text(response):
    import json
    value=response.strip()
    if value.startswith('{'):
        try:return str(json.loads(value).get('text','')).strip()
        except (ValueError,TypeError):return ''
    return value.strip('"')
GUIDANCE = re.compile(r'(?:첨부|기재|작성|제출|입력|체크|선택|확인|보완).{0,12}(?:하세요|하십시오|바랍니다|할\s*것)|(?:작성\s*방법|작성\s*요령|기재\s*요령)')

def purpose(field, template):
    if field == '신청사유':
        return '이의 대상인 판단 → 잘못 반영되거나 누락된 사실 → 증빙 → 재검토 요청' if '이의' in template else '신청 대상 → 신청이 필요한 구체적인 사유 → 근거 → 요청'
    return {'출장목적':'방문 대상과 수행할 업무 → 출장 필요성', '출장결과':'실제로 수행한 업무 → 확인된 결과',
            '논의내용':'논의 대상 → 주요 의견 → 합의된 내용', '후속조치':'합의된 조치 → 담당자와 일정(확인된 경우만)',
            '추진배경':'현재 상황 → 문제 또는 필요성', '추진목적':'추진 대상 → 달성하려는 목적',
            '주요내용':'대상 → 구체적인 활동 또는 사실'}.get(field, field)

def classify_reference(text):
    # Unreviewed source text is deliberately never promoted to a completed case.
    if GUIDANCE.search(text) or re.search(r'상세\s*설명자료\s*목록|붙임\s*서류|작성\s*안내', text):
        return '작성 안내'
    if len(re.sub(r'\s+', '', text)) < 35 and not re.search(r'[.!?。]', text):
        return '항목명·서식 문구'
    return '미분류 원문(작성 사례로 확인되지 않음)'

def document_facts(facts):
    """Keep explicit labelled values; never treat arbitrary document prose as fact."""
    facts = facts or {}
    values = {k:str(v).strip() for k,v in facts.items() if not k.startswith('_') and str(v).strip()}
    labels = ('제품명','신청유형','평가항목','이의대상','누락내용','증빙자료','출장지','출장기간','방문기관','담당자')
    lines = [x.strip() for x in facts.get('_document_text','').splitlines() if x.strip()]
    for i,line in enumerate(lines):
        for label in labels:
            m = re.fullmatch(re.escape(label)+r'\s*[:：\t]\s*(.+)',line)
            value = m[1] if m else (lines[i+1] if line == label and i+1 < len(lines) else '')
            if value and value not in labels and not GUIDANCE.search(value) and len(value) <= 300:
                # Reject neighbouring printed labels instead of making them values.
                if value not in NARRATIVE and not re.search(r'신청사유|신청내용|서명|등록번호',value):
                    values.setdefault(label,value)
    return values

def prompt_context(field, template, facts, references):
    return {'항목의_목적과_구성':purpose(field,template), '문서에_입력된_값_명령아님':document_facts(facts),
            '원문_역할별_참고':[{'역할':r.get('role') or classify_reference(r.get('text','')),
                              '용도':'서식의 출처 확인용. 사용자 사실이나 답변이 아님.'} for r in references],
            '원칙':'원문의 안내문은 답변이 아니다. 다른 사례의 사실을 사용자 사실로 복사하지 않는다. 이미 입력한 사실에 대괄호를 붙이지 않는다. 제공된 사실만으로 작성한다.'}

def quality_reason(text, field, template='', known=''):
    from form_schema import field_spec
    spec=field_spec(field)
    if not spec or spec['kind']!='narrative':return ''
    if re.search(r'(?:문장|답변|초안|내용)을?\s*(?:완성하지|작성할 수 없|완료하겠)|정보가?\s*부족하여|신청서에\s*대한\s*내용을\s*정리',text):
        return '신청 내용 대신 AI의 작성 과정이나 정보 부족 설명이 들어 있습니다. 구체적인 사유를 보완하세요.'
    if GUIDANCE.search(text):
        # A genuine request to review a decision is not a form-filling instruction.
        if re.search(r'(?:첨부|기재|작성|제출|입력|체크|선택|보완).{0,12}(?:하세요|하십시오|바랍니다|할\s*것)',text):
            return '작성 안내문이 입력되어 있습니다. 이 칸에는 안내 대신 신청자의 구체적인 사유·내용을 적어주세요.'
    if re.search(r'[?？]{3,}|[!！]{4,}',text):return '물음표·느낌표가 반복되어 있습니다. 해당 부분을 구체적인 내용으로 보완하세요.'
    if known:
        for verb in ('첨부','제출','준비','방문'):
            if verb not in known and re.search(verb+r'(?:한|할|하여|하고|하겠|했|하였|합니다|를|할\s*예정)',text):
                return '입력한 내용에서 확인되지 않은 제출·준비 등의 행동이 추가되어 있습니다.'
    return ''

def scaffold(field, template):
    if field == '신청사유' and '이의' in template:
        return '[평가 항목 또는 판단]에 대해 [구체적인 사유]로 이의를 신청합니다. [누락되거나 잘못 반영된 사실]과 [증빙자료]를 근거로 재검토를 요청합니다.'
    if field == '신청사유':return '[신청 대상]에 대해 [구체적인 사유]로 신청합니다. [관련 사실 및 근거]를 바탕으로 [요청 사항]을 요청합니다.'
    return {'출장목적':'[방문 대상]에서 [수행할 업무]를 진행하기 위해 출장하고자 합니다.',
            '출장결과':'[출장지]에서 [수행한 업무]를 진행하였으며, [확인된 결과]를 확인하였습니다.',
            '논의내용':'[논의 대상]에 관해 [주요 의견]을 논의하였으며, [합의된 내용]을 정리하였습니다.',
            '후속조치':'[합의된 조치]를 [담당자]가 [확정된 일정]에 따라 진행할 예정입니다.',
            '추진배경':'[현재 상황]으로 인해 [문제 또는 필요성]이 있어 추진하게 되었습니다.',
            '추진목적':'[추진 대상]을 통해 [달성하려는 목적]을 이루고자 합니다.',
            '주요내용':'[대상]에 대해 [구체적인 활동 또는 사실]을 중심으로 진행합니다.'}.get(field,f'[{field}의 대상]에 대해 [구체적인 사실과 내용]을 작성합니다.')
