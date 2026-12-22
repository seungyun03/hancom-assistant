"""Shared field typing: labels describe types, not template-specific exceptions."""
import datetime,re,unicodedata

def compact(text):return re.sub(r'\s+','',unicodedata.normalize('NFKC',text)).lower()

# Ordered rules: specific identifiers precede generic numeric and name fields.
TYPE_PATTERNS = (
 ('email',r'.*(?:전자우편(?:주소)?|이메일(?:주소)?|e-?mail)$'),
 ('phone',r'.*(?:전화(?:번호)?|휴대폰(?:번호)?|연락처|팩스(?:번호)?|fax|tel)$'),
  ('business_id',r'사업자(?:\(법인\))?(?:등록)?번호'),
  ('corporate_id',r'법인(?:등록)?번호'),
 ('identifier',r'.*(?:식별번호|분류번호|계좌번호|등록번호|우편번호)$'),
 ('choice',r'.*(?:여부|유형)$'),
 ('mixed_name',r'이름\(회사명\)'),
 ('person',r'.*(?:성명|성함)$|(?:이름|대표|대표자|담당자|신청인|신청자|작성자|연구책임자)'),
 ('organization',r'.*(?:회사명|기업명|기관명|기관\(업\)명|기관\(기업\)명|소속기관|소속부서|부서명|부서|직위|직급)$'),
 ('product',r'.*(?:제품명|모델명|품명|상품명|장비명|사업명|과제명|기술명)$'),
 ('address',r'.*(?:주소|소재지|사업장소재지)$'),
 ('date',r'.*(?:작성일|신청일|시작일|종료일|입사일|설립일|계약일|생년월일|납품일|등록일|제출일|회의일|일자)$'),
 ('amount',r'.*(?:금액|신청액|도입액|지원액|총액|단가|예산|한도|비용|출연금|매출액|연구개발비)$'),
 ('ratio',r'.*(?:비율|부담률|산정률|점유율)$'),
 ('integer',r'.*(?:인원|인원수|수량|종업원수|직원수|고용인원|개수)$'),
 ('narrative',r'.*(?:사유|목적|목표|방법|특징|특성|배경|내용|개요|효과|문제|결과|후속조치|필요성|활용분야|활용계획|추진계획)$'),
)

def instruction_label(raw):
    # Instructions may mention a field name, but must not type the whole cell as
    # that field (e.g. "한셀에 모든 물품분류번호 기입" is not an identifier label).
    return bool(raw.startswith(('※','▪','▶','▸','‧','「','* ')) or re.match(r'^[-•]\s+.{16,}',raw) or
                re.search(r'한\s*셀에|기입|기재|작성\s*(?:요령|방법|하|할|함)|필수적',raw))

def field_spec(label):
    raw=label.strip();key=compact(raw).rstrip(':：')
    key=re.sub(r'[*†‡]+$','',key)
    if instruction_label(raw):return None
    if not key or len(key)>40 or re.search(r'[.!?。,，\n]',raw):return None
    if re.search(r'(?:의|이|가|에서|으로)\s+',raw):return None
    length=re.search(r'\((\d{1,2})자리\)',key)
    unit=re.search(r'\((원|천원|백만원|만원|명|개|%)\)$',key)
    base=re.sub(r'\((?:\d{1,2}자리|원|천원|백만원|만원|명|개|%)\)$','',key)
    for kind,pattern in TYPE_PATTERNS:
        if re.fullmatch(pattern,base):
            return {'label':raw,'kind':kind,'length':int(length[1]) if length else None,'unit':unit[1] if unit else None}
    return None

def label_from_text(text):
    first=text.strip().splitlines()[0] if text.strip() else ''
    direct=field_spec(first)
    if direct:return first.rstrip(':：').strip()
    # Same-paragraph labels require an explicit separator; do not match ordinary prose.
    for part in re.split(r'[:：]|\s{2,}',first,maxsplit=1)[:1]:
        if field_spec(part):return part.strip()
    return ''

def prefix_label(text):
    """A printed label with the value typed right after it in the same line
    ("주소kumohUniv", "이름(회사명)kumohTech", "주소 서울시 …"). The next character must not be
    Hangul, so a word that merely starts with a label ("주소지") is not split."""
    first=text.strip().splitlines()[0] if text.strip() else ''
    if instruction_label(first):return ''
    if ',' in first and len(re.findall(r'성명|번호|주소|직위|소속|연락처|이메일',first))>1:return ''
    for size in range(min(len(first),24),1,-1):
        head=first[:size].strip();rest=first[size:]
        if not rest or re.match('[가-힣]',rest):continue
        spec=field_spec(head)
        if spec and spec['kind'] in ('amount','integer','ratio','identifier','business_id','corporate_id','phone','date') and re.match(r'[가-힣]',rest.lstrip()):continue
        if spec and spec['kind']!='narrative':return head.rstrip(':：').strip()
    return ''

def validate_value(value,spec):
    """Return (reason, severity), with review warnings for ambiguous real-world names."""
    value=value.strip();kind=spec['kind'];label=spec['label']
    if not value:return '', ''
    if kind=='choice' and re.fullmatch(r'[□■☑✓○●OXox\s]+',value):return '', ''
    if re.fullmatch(r'[\W_]+',value) or re.fullmatch(r'[ㄱ-ㅎㅏ-ㅣ\s]+',value):
        return f'{label}에 기호 또는 자모만 입력되어 있습니다. 실제 값을 입력하세요.','error'
    if kind=='person':
        if re.search(r'\d',value) or not re.fullmatch(r"[^\W\d_]+(?:[ ·ㆍ.'’\-][^\W\d_]+)*",value,re.UNICODE):
            return '성명에는 사람의 이름을 입력하세요. 숫자나 불필요한 기호가 섞여 있습니다.','error'
    elif kind=='email':
        if not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}",value) or '..' in value or value.split('@')[0].startswith('.') or value.split('@')[0].endswith('.'):
            return '전자우편 주소는 사용자@도메인 형식으로 입력하세요.','error'
    elif kind=='phone':
        if not re.fullmatch(r'\+?[0-9 ()-]+',value) or not 8<=len(re.sub(r'\D','',value))<=15 or value.count('(')!=value.count(')'):
            return '전화·팩스 번호에는 숫자와 올바른 구분 기호를 입력하세요.','error'
    elif kind in ('business_id','corporate_id','identifier'):
        digits=re.sub(r'[\s-]','',value)
        lengths=(10,13) if '법인' in label and kind=='business_id' else ((10,) if kind=='business_id' else (13,) if kind=='corporate_id' else (spec['length'],) if spec['length'] else ())
        if not re.fullmatch(r'[0-9]+',digits) or (lengths and len(digits) not in lengths):
            expected=' 또는 '.join(map(str,lengths))+'자리 ' if lengths else ''
            return f'{label}에는 {expected}숫자를 입력하세요.','error'
        if kind in ('business_id','corporate_id'):
            patterns=([r'\d{3}-\d{2}-\d{5}',r'\d{10}'] if kind=='business_id' else
                      [r'\d{6}-\d{7}',r'\d{13}'])
            if kind=='business_id' and '법인' in label:patterns+= [r'\d{6}-\d{7}',r'\d{13}']
            if not any(re.fullmatch(pattern,value) for pattern in patterns):
                return ('사업자등록번호는 000-00-00000, 법인등록번호는 000000-0000000 형식으로 입력하세요.'
                        if '법인' in label and kind=='business_id' else
                        '사업자등록번호는 000-00-00000 형식으로 입력하세요.' if kind=='business_id' else
                        '법인등록번호는 000000-0000000 형식으로 입력하세요.'),'error'
    elif kind in ('amount','integer','ratio'):
        from app_core import money
        try:
            if kind=='amount':number=money(value)
            else:
                number=float(re.sub(r'\s*(?:명|개|%)$','',value).replace(',',''))
            if number<0 or number!=number or number==float('inf'):raise ValueError()
            if kind=='integer' and number!=int(number):raise ValueError()
            if kind=='ratio' and number>100:raise ValueError()
        except (ValueError,OverflowError):
            return ('0~100 범위의 비율을 입력하세요.' if kind=='ratio' else '0 이상의 정수를 입력하세요.' if kind=='integer' else '금액을 숫자와 지원하는 화폐 단위로 입력하세요.'),'error'
    elif kind=='date':
        match=re.fullmatch(r'(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*일?\.?',value)
        try:
            if not match:raise ValueError()
            datetime.date(*map(int,match.groups()))
        except ValueError:return '존재하는 날짜를 연도·월·일 형식으로 입력하세요.','error'
    elif kind=='address':
        if not re.search(r'[^\W\d_]',value):return '주소에는 지역명과 상세 위치를 입력하세요.','error'
        if re.search('[가-힣]',value) and not re.search(r'[가-힣0-9]+(?:시|도|군|구|읍|면|동|리|로|길)(?=\s|\d|$)',value):
            return '지역명·도로명·지번 형식을 찾지 못했습니다. 주소인지 확인하세요.','warning'
        if not re.search(r'\d',value):return '상세 주소가 빠졌는지 확인하세요. 도로명·건물번호 또는 지번을 보완하세요.','warning'
    elif kind in ('mixed_name','organization','product'):
        if value.isdecimal():return f'{label}에 숫자만 입력되어 있습니다. 실제 명칭이나 모델번호인지 확인하세요.','warning'
    elif kind=='narrative':
        if re.fullmatch(r'[\d\s,.원만원억천]+',value):return '사유·내용을 설명하는 항목입니다. 숫자만 입력하지 마세요.','error'
        if value in ('그냥','몰라','모름','테스트'):return '대상과 구체적인 사유·내용을 보완하세요.','warning'
    return '', ''
