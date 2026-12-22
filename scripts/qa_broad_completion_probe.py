"""Model/retrieval smoke sample from the independent scenario matrix, before GUI replay."""
import _bootstrap
import json,time
from app_core import Engine,ROOT,save_json,MODEL
from completion_bank import CompletionBank
from qa_completion_cases import cases

def main():
 bank=CompletionBank(Engine());rows=[]
 matrix=cases()
 # Diverse starts, within-word fragments and grammatical boundaries, all three fields.
 sample=[matrix[i] for i in (0,4,12,17,18,19,40,49,57,80,91,99,200,213,219,340,349,357,500,513,519,680,687,697,800,813,819,980,990,999)]
 for case in sample:
  start=time.monotonic();items=bank.search(case['prefix'],case['field'],'연구개발계획서')
  row=dict(case,choices=[x['insert'] for x in items],seconds=round(time.monotonic()-start,2),
           prefix_preserved=all(x['preview']==case['prefix']+x['insert'] for x in items))
  rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
  save_json(ROOT/'user_data'/('qa_broad_'+MODEL.replace(':','_').replace('/','_')+'.json'),rows)
if __name__=='__main__':main()
