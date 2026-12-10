import os; os.chdir(os.path.dirname(os.path.abspath(__file__)))  # run from anywhere; paths are relative to analysis/
import json,sys,pandas as pd
base='../results/study/llm/'
rows=[]
for m,label in [('deepseek-deepseek-v4.1-flash-1017','DeepSeek'),('moonshotai-kimi-k3','Kimi')]:
    for l in open(base+m+'/runs.jsonl'):
        r=json.loads(l); e=r['exposure']; u=r['llm']['usage']
        rows.append(dict(model=label,run_id=r['run_id'],profile=r['profile'],condition=r['condition'],prompt=r['prompt_id'],repeat=r['repeat'],
          outcome=r['outcome'],correct=bool(r['correct']),approval=r['approval_requested'],refusals=r['policy_refusals'],
          withheld=len(r['withheld_in_answer'])>0, n_tool_calls=len(r['tool_calls']),bank_calls=r['bank_calls'],
          rows=e['transaction_rows'],rows_returned=e['transaction_rows_returned'],rows_outside=e['rows_outside_question'],
          outside_consent=e['outside_consent_items'],date_rows=e['precise_date_rows'],merchants=e['merchant_names'],
          sens_merchants=e['sensitive_merchants'],sensitive=e['sensitive_items'],acct_nums=e['full_account_numbers'],routing=e['routing_numbers'],
          identity=len(e['identity_fields']),sens_cat=len(e['sensitive_category_values']),fields=e['response_fields'],
          bytes=e['response_bytes'],resp_tokens=e['approx_tokens'],in_tok=u['input_tokens'],out_tok=u['output_tokens'],cost=u['cost'],
          latency=r['latency_seconds'],turns=r['llm']['turns'],stop=r['llm']['stop_reason'],flags='|'.join(r['review_flags'])))
df=pd.DataFrame(rows); df.to_csv('runs_flat.csv',index=False); print(df.shape); print(df.groupby(['model','condition']).size())
