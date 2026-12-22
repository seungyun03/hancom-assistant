"""Independent prose scenarios; target completions are never passed to the application."""
PARAGRAPHS={
 '개발 목표':[
 '현장 작업자의 반복 업무를 줄이기 위해 작업 절차를 개선하고자 합니다.',
 '지역 주민의 불편을 줄이기 위해 서비스 접근성을 높이고자 합니다.',
 '본 과제는 기존 처리 과정에서 발생하는 지연 원인을 확인하고자 합니다.',
 '사용자가 필요한 정보를 쉽게 찾을 수 있도록 화면 구성을 개선하고자 합니다.',
 '이 사업은 지역별 서비스 격차를 줄이는 것을 목표로 합니다.',
 '당사는 제품 사용 과정에서 확인된 불편 사항을 개선하고자 합니다.',
 '이번 연구는 기존 방법의 적용 범위와 한계를 확인하는 데 목적이 있습니다.',
 '개발 목표는 이용자의 의견을 반영하여 구체화하고자 합니다.',
 '연구팀은 현장에서 필요한 기능을 확인하고 우선순위를 정하고자 합니다.',
 '기존 시스템과 연계할 수 있도록 연동 방식을 검토하고자 합니다.',
 '장비 관리에 필요한 정보를 한곳에서 확인할 수 있도록 구성하고자 합니다.',
 '취약 계층이 서비스를 이용할 때 겪는 어려움을 줄이고자 합니다.',
 '자료를 검토하고자 관련 내용을 확인하고 있습니다.',
 '환경 부담을 줄이기 위한 적용 방안을 검토하고자 합니다.',
 '현재 사용 중인 방법과 비교하여 개선이 필요한 사항을 확인하고자 합니다.',
 '현장 의견을 반영한 개발 방향을 수립하고자 합니다.',
 '사용 목적에 적합한 기능을 중심으로 개발 범위를 정하고자 합니다.',
 ],
 '개발 방법':[
 '먼저 현장 의견을 수집한 뒤 공통적으로 제기된 문제를 분류합니다.',
 '관련 자료를 검토하고 적용 가능한 방법을 비교하고자 합니다.',
 '시제품을 제작하기 전에 요구 사항을 확인하고자 합니다.',
 '조사 결과를 바탕으로 필요한 개선 사항을 정리하고자 합니다.',
 '사용자 의견을 확인한 후 검토할 항목을 선정하고자 합니다.',
 '수집한 자료는 항목별로 나누어 검토합니다.',
 '개발 과정에서는 기존 시스템과의 연계 가능성을 검토합니다.',
 '동일한 조건에서 결과를 비교할 수 있도록 확인 절차를 정합니다.',
 '변경 전후의 차이를 확인하기 위해 비교 항목을 정하고자 합니다.',
 '현재 절차를 분석한 다음 중복되는 작업을 확인하고자 합니다.',
 '관계자의 의견을 바탕으로 적용 범위를 정하고자 합니다.',
 '현장에서 확보한 자료를 활용하여 검토를 진행하고자 합니다.',
 '필요한 경우 추가 의견을 확인하여 내용을 보완하고자 합니다.',
 '적용 조건이 달라지는 경우에는 해당 조건을 구분하여 검토합니다.',
 '기존 방식과 새로운 방식의 차이를 확인하고자 합니다.',
 '검토 과정에서 확인된 사항을 기록하여 관리하고자 합니다.',
 '문제가 발생한 구간을 확인하고 원인을 검토하고자 합니다.',
 ],
 '기대효과':[
 '반복 작업을 줄이면 담당자가 주요 업무에 집중하는 데 도움이 될 수 있습니다.',
 '서비스 접근성을 높여 이용 과정의 불편을 줄이고자 합니다.',
 '정보를 한곳에서 확인하면 자료를 찾는 과정의 혼선을 줄일 수 있습니다.',
 '사용자 의견을 반영하여 실제 이용 환경에 맞는 개선을 추진하고자 합니다.',
 '업무 절차를 명확히 하여 담당자 간 의사소통을 돕고자 합니다.',
 '지역 특성을 고려하여 서비스 제공 방안을 검토하고자 합니다.',
 '다양한 사용 환경을 고려하여 활용 가능성을 높이고자 합니다.',
 '관리 기준을 명확히 하여 업무 처리의 일관성을 높이고자 합니다.',
 '필요한 정보를 쉽게 확인할 수 있도록 제공 방식을 개선하고자 합니다.',
 '현장 적용 과정에서 확인된 의견은 후속 개선에 활용하고자 합니다.',
 '이용자의 의견을 지속적으로 확인하여 개선 방향을 검토하고자 합니다.',
 '기존 자료를 활용하여 중복된 조사 업무를 줄이고자 합니다.',
 '공통적인 요구 사항을 반영하여 활용 범위를 검토하고자 합니다.',
 '불필요한 이동을 줄여 이용 편의를 높이고자 합니다.',
 '사업 결과를 관련 업무에 활용할 수 있도록 정리하고자 합니다.',
 '추가 검토가 필요한 사항은 별도로 구분하여 관리하고자 합니다.',
 ]}

def cases():
    """50 distinct situations x 20 distinct character/word pause positions = 1000."""
    rows=[]
    for field,paragraphs in PARAGRAPHS.items():
        for paragraph in paragraphs:
            # Spread partial-word pauses over the entire paragraph, not just its
            # opening characters. Keep boundaries and the completed sentence too.
            stops=set([1,len(paragraph)])
            boundaries=[i for i in range(1,len(paragraph)) if paragraph[i-1].isspace()]
            stops.update(boundaries[:10])
            inside=[i for i in range(2,len(paragraph)) if not paragraph[i-1].isspace() and not paragraph[i].isspace()]
            needed=20-len(stops)
            stops.update(inside[round(j*(len(inside)-1)/max(1,needed-1))] for j in range(needed))
            for i in range(1,len(paragraph)):
                if len(stops)>=20:break
                stops.add(i)
            stops=sorted(stops)
            for stop in stops:
                prefix=paragraph[:stop]
                rows.append({'id':len(rows)+1,'field':field,'prefix':prefix,
                             'category':'finished' if stop==len(paragraph) else 'word_boundary' if prefix[-1].isspace() else 'inside_word',
                             'scenario_text':paragraph})
    assert len(rows)==1000
    return rows
