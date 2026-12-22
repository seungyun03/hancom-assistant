"""Summarize completed QA evidence without including private profile values."""
import _bootstrap
import datetime,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def main():
    def read(name):return json.loads((ROOT/name).read_text(encoding='utf-8'))
    suite=read('user_data/qa_suite.json')
    forms=read('user_data/qa_all_forms.json')
    manual=read('user_data/qa_manual_scan.json')
    acceptance=read('user_data/qa_acceptance.json')
    preservation=read('data/original_preservation_report.json')
    search=read('user_data/qa_search_model.json')
    model=read('user_data/writing_model_verification.json')
    semantic=read('user_data/qa_semantic.json')
    semantic_hancom=read('user_data/qa_semantic_hancom.json')
    assert all(r['passed'] for r in semantic) and all(semantic_hancom[k] for k in ('red','corrected','caret_preserved'))
    assert len(suite)>=20 and all(r['passed'] for r in suite)
    assert len(acceptance)==6 and all(r['passed'] for r in acceptance)
    assert len(forms)==len(manual)==len(preservation)==21
    assert all(all(c['passed'] for c in r['checks']) and r['source_unchanged'] and r['save'] and r['reopen'] for r in forms)
    assert all(not r['issues'] and r['caret_preserved'] for r in manual)
    assert all(r['unchanged_original'] and r['layout_preserved'] for r in preservation)
    assert all(r['passed'] for r in search)
    lines=[
        '한글 도우미 QA 결과',
        '보고서 생성: '+datetime.datetime.now().isoformat(timespec='seconds'),
        '프로젝트: '+str(ROOT),
        '',
        '검증 결과',
        f'- 회귀 테스트: {len(suite)}개 모듈 / {sum(r.get("tests",0) for r in suite)}개 테스트 통과. 내부 반복 사례는 별도입니다.',
        f'- 현재 앱에 등록된 공개 서식 {len(forms)}개 전부 실제 한글 COM에서 검사했습니다.',
        f'- 원본 표 {sum(r["cells"] for r in forms):,}개 셀을 분석하고, 인식된 항목 위치 {sum(len(r["checks"]) for r in forms)}곳에서 잘못된 값 입력 → 빨간색 → 정상값 수정 → 색 복원 → 커서 보존을 검사했습니다.',
        '- 위 항목 시험은 원본 항목명 셀에 시험 문단을 추가하는 방식입니다. 모든 실제 빈칸 위치를 직접 클릭한 시험은 아닙니다.',
        '- 별도 구성한 표에서 11개 항목 표현 × 3개 배치(동일 칸/왼쪽 제목/상단 제목) = 33개 조합을 실제 한글에서 검사했습니다.',
        '- 21개 서식 저장·재열기 성공. 원본 파일 해시 불변 및 텍스트 수정 전후 XML 서식 구조 보존 확인.',
        '- 21개 원본 전체 검사에서 원래 안내문·예시를 오류로 표시한 사례 0건. 커서 위치 보존.',
        f'- 자연어 검색 {len(search)}개 시나리오: 최대 10개, 점수순 정렬, 예상 서식 추천 통과.',
        f'- 로컬 모델 응답 {len(model)}개 시나리오 기록: 문장 이어쓰기/문단 초안/정보 부족 시 자리표시자. 이는 문장 품질 전체를 보증하는 평가가 아닙니다.',
        f'- 로컬 LLM 의미 검사: 관련/무관 문장 {len(semantic)}개 시나리오 통과. 실제 한글에서 의미 오류 빨간색 표시 및 정상 문장 수정 후 복원 확인.',
        '- EXE 자체 검사 및 숨겨진 UI 생성 통과. 실제 키보드 입력 주입이나 사용자 창 전환은 하지 않았습니다.',
        '',
        '공통 로직 수정',
        '- 항목 이름을 공통 자료형으로 해석하여 이름·연락처·이메일·번호·금액·날짜·수량·제품명 등 같은 유형에 같은 규칙을 적용합니다.',
        '- 옆 칸/열 제목과 별도 줄의 자리 수 안내를 인식합니다. 다른 답변 칸의 항목명이 잘못 전파되지 않도록 표 좌표를 확인합니다.',
        '- 원본 안내문은 같은 원본 표 위치와 비교하여 검사에서 구별합니다. 문서 전체 텍스트 허용목록으로 제외하지 않습니다.',
        '- 오류를 고치면 원래 색을 복원하고, 오류 설명 박스를 표시합니다.',
        '- 개인정보는 식별 가능한 빈 값 칸에만 채우며 기존 값과 이미지를 덮어쓰지 않습니다.',
        '- LLM은 서술형 항목에만 사용합니다. 이름·번호·금액 등을 임의 생성하지 않습니다.',
        '- 서식명·항목명·입력 문장으로 관련성을 비동기 검사합니다. 모델 실패는 정상 판정으로 캐시하지 않으며 상태줄에 표시합니다.',
        '- 전체 검사를 나눠 처리하며 입력/커서 이동 시 중단합니다. 검색 확인창이 검사를 멈추는 문제를 수정했습니다.',
        '',
        '검증하지 못했거나 보장하지 않는 범위',
        '- 수집 파일 전체가 앱 서식은 아닙니다. 이번 실제 한글 전수 검사는 등록된 21개 서식 대상입니다.',
        '- 모든 가능한 입력과 모든 미래 서식을 완전 검증한 것은 아닙니다. 미인식 항목, 복합 입력란, 모호한 표 구조는 검사 범위에서 빠질 수 있습니다.',
        '- 제품명이 숫자로만 되어 있는 경우 등은 확인 경고입니다. 실제 제품 존재 여부, 등록번호 진위, 업무상 사실관계는 검증하지 않습니다.',
        '- 내용 취지 일치/문장 품질 전체를 자동 보증하지 않습니다. 자료가 없는 사실은 자리표시자로 남깁니다.',
        '- 실제 물리 키 입력, 모든 한글 버전·IME·모니터 DPI·확대율·새 PC의 화면 동작은 이번 자동 시험에 포함되지 않습니다.',
        '- 전체 검사는 문서 크기에 따라 수십 초 걸릴 수 있습니다. 실시간 검사는 현재/직전에 편집한 문단 중심입니다.',
        '',
        '서식별 결과 (인식된 항목 위치 시험 수)',
    ]
    lines += [f'- {r["name"]} [{r["id"]}]: {len(r["checks"])}곳 통과' for r in forms]
    lines += ['', '재검증 순서 (한글 COM 시험은 동시에 실행하지 마세요.)',
              'python qa_suite.py', 'python qa_final_checks.py', 'python qa_search_model.py', 'python qa_report.py',
              'python verify_semantic_validation.py (실제 로컬 모델 + 숨겨진 한글 시험; 다른 한글 시험과 동시에 실행하지 마세요.)',
              '', '상세 근거: user_data/qa_suite.json, qa_all_forms.json, qa_manual_scan.json, qa_acceptance.json,',
              'qa_search_model.json, writing_model_verification.json 및 data/original_preservation_report.json',
              '', '실행: 현재 도우미만 종료한 뒤 start_assistant.cmd를 실행하면 현재 폴더의 수정 코드를 불러옵니다.',
              '한글 문서를 강제로 닫거나 자동 저장하지 않습니다.']
    (ROOT/'docs/QA_REPORT.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('QA_REPORT.txt created')

if __name__=='__main__':main()
