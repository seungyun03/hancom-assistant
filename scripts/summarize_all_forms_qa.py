"""Build a reviewable local artifact from measured QA results."""
import _bootstrap
import json,html,collections
from pathlib import Path
from app_core import ROOT,save_json

def main():
    folder=ROOT/'user_data/qa_all_forms'
    report=json.loads((folder/'final_report.json').read_text(encoding='utf-8'))
    checks={x['id']:x for x in json.loads((folder/'final_checks.json').read_text(encoding='utf-8'))}
    rows=report['cases'];counts=collections.Counter(c['mode'] for r in rows for c in r['cells'])
    summary={'forms':len(rows),'passed':sum(r['passed'] for r in rows),'table_cells_mapped':sum(r['mapped_cells'] for r in rows),
      'cell_actions':dict(counts),'completion_flows':sum(bool(r.get('completion',{}).get('passed')) for r in rows),
      'saved_and_reopened':sum(r.get('save_reopen',False) for r in rows),'originals_unchanged':all(r.get('original_unchanged') for r in rows),
      'final_check_issues':sum(len(c['issues']) for c in checks.values()),'scan_text_unchanged':all(c['text_unchanged'] for c in checks.values()),
      'scope':'Synthetic scenario data; real Tk handlers and Hancom COM; isolated profile and file association; no submission or physical keyboard/IME coverage; original instructions and agency-only fields preserved. Whole-document model semantic review disabled for deterministic format checks.'}
    save_json(folder/'summary.json',summary)
    body=[]
    for r in rows:
        output=Path(r['output']).relative_to(folder).as_posix();check=checks[r['id']]
        actions=collections.Counter(c['mode'] for c in r['cells']);writes=sum(actions[k] for k in ('fill','append','replace','image'))
        body.append('<tr>'+''.join(f'<td>{x}</td>' for x in [html.escape(r['name']),str(writes),'통과' if r['passed'] else '확인 필요',str(len(check['issues'])),
           f'<a href="{html.escape(output)}">HWPX</a> · <a href="pdf/{r["id"]}.pdf">PDF</a>'])+'</tr>')
    document='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>전체 서식 QA</title>
<style>body{font:16px "Malgun Gothic",sans-serif;margin:40px;color:#183b56;background:#f4faff}main{max-width:1200px;margin:auto;background:white;padding:28px}table{border-collapse:collapse;width:100%}td,th{padding:12px;border-bottom:1px solid #d5e7f2;text-align:left}a{color:#1268a0}p{line-height:1.7}</style><main><h1>전체 서식 QA</h1>'''
    document+=f'<p>서식 {len(rows)}개 · 표 셀 {summary["table_cells_mapped"]:,}개 위치 확인 · 저장·재열기 {summary["saved_and_reopened"]}개</p>'
    document+='<p>가상 회사·제품 정보로 실행한 작성 흐름 검사입니다. 원본 안내·예시·기관 전용란과 실제 증빙·서명은 유지했습니다. 모든 입력란의 의미 적합성이나 실제 제출 요건을 전수 인증한 결과는 아닙니다. 입력은 한글 COM으로 수행했고 물리 키보드의 IME 조합은 별도 검증 대상입니다.</p>'
    document+='<p>수정: 전체 검사 중 자동 교정으로 본문이 바뀌는 문제, 모델의 굵게 표시 기호로 추천이 사라지는 문제, 안내 문장·생년월일·서명 표시의 오탐.</p>'
    document+='<table><tr><th>서식</th><th>작성·사진 동작</th><th>흐름</th><th>최종 형식 오류</th><th>결과물</th></tr>'+''.join(body)+'</table>'
    document+='<p><a href="final_report.json">흐름·칸별 기록</a> · <a href="final_checks.json">재검사 기록</a> · <a href="summary.json">집계</a></p></main></html>'
    document=document.replace('</main>','<h2>독립 입력 평가</h2><p>추천용 원문·증강 표현을 정답으로 재사용하지 않고, 별도로 작성한 새 입력 27개를 실제 서식에 적용했습니다. 기능 통과를 추천 품질 통과로 집계하지 않습니다. 문맥 오류와 후보 없음은 여전히 개선 대상입니다.</p><p><a href="../qa_unseen_v1/results.json">첫 평가 21개</a> · <a href="../qa_unseen_v1/qualitative_review.json">품질 문제 기록</a> · <a href="../qa_unseen_v2/results.json">추가 신규 평가 6개</a> · <a href="../qa_unseen_regression_v2/results.json">알려진 실패 사례 수정 검사</a></p></main>')
    (folder/'index.html').write_text(document,encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
