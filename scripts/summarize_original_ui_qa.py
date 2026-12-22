"""Keep baseline and focused reruns distinct while summarizing latest UI outcomes."""
import _bootstrap
import json
from app_core import ROOT,save_json

def main():
    names=['qa_original_ui_1000.json','qa_original_ui_retest.json','qa_original_ui_final_retest.json']
    reports=[json.loads((ROOT/'user_data'/name).read_text(encoding='utf-8')) for name in names]
    latest={};history=[]
    for name,report in zip(names,reports):
        history.append({'file':name,'total':report['total'],'passed':report['passed'],'failed':report['failed'],'skipped_no_candidate':report['skipped_no_candidate']})
        for case in report['cases']:latest[(case['case_id'],case['mode'])]=case
    summary={'base_target':1000,'unique_ui_flows':len(latest),'passed':sum(x.get('passed',False) for x in latest.values()),
      'failed':sum(not x.get('passed',False) and not x.get('skipped',False) for x in latest.values()),
      'skipped_no_candidate':sum(x.get('skipped',False) for x in latest.values()),
      'original_hash_unchanged':all(x['original_hash_unchanged'] for x in reports),
      'history':history,'meaning':'100 distinct prefixes from 50 prose situations x 10 UI flows in three actual blank fields of one original HWPX',
      'not_covered':['1000 independently judged prose completions','all forms and fields','physical Korean IME composition'],
      'semantic_quality_certified':False}
    save_json(ROOT/'user_data/qa_original_ui_summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
