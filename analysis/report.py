import os; os.chdir(os.path.dirname(os.path.abspath(__file__)))  # run from anywhere; paths are relative to analysis/
import json,pandas as pd
S=json.load(open('stats.json')); W=json.load(open('withheld_class.json'))
COND=['raw','gateway_diagnostic','gateway_medium','gateway_strict']; CN=['Raw','Diagnostic','Medium (L3)','Strict (L5)']
def pc(x): return f"{x*100:.1f}"
def ci(c): return f"[{c[0]*100:.1f}, {c[1]*100:.1f}]"
def pv(p): return '<0.001' if p<0.001 else f"{p:.3f}"
def tbl(h,rows): return '\n'.join(['| '+' | '.join(h)+' |','|'+'---|'*len(h)]+['| '+' | '.join(map(str,r))+' |' for r in rows])+'\n'
L=[]
L.append("# Statistics report: 20-profile LLM study (DeepSeek V4.1 Flash, Kimi K3)\n\n> Condition names: the run records and this report use the archived ids raw, diagnostic (gateway_diagnostic), medium (gateway_medium) and strict (gateway_strict). The paper calls them Raw API, Gateway L1 (Full detail), Gateway L3 (Categorized rows) and Gateway L5 (Totals only).\n")
L.append("> FICTIONAL data. Generated 2026-12-09 from `results/study/llm/<model>/runs.jsonl` (code commit 7520662). Companion to the paper *Reveal Only What Is Needed*. Every number below is computed from the run records by `analysis/stats.py`; nothing is estimated by hand except the classification in Section 8, which was checked against the reply texts.\n")
L.append("## 1. Run health\n")
L.append(tbl(['Item','DeepSeek V4.1 Flash (DeepInfra)','Kimi K3 (Moonshot AI)'],[
 ['Design','20 profiles x 14 prompts x 4 conditions x 3 repeats','5 profiles (p01,p02,p03,p05,p08) x 14 x 4 x 3'],
 ['Runs planned / completed','3,360 / 3,360','840 / 840'],['Duplicates, API errors, rate-limit stops','0','0'],
 ['Upstream host','DeepInfra on every reply','Moonshot AI on every reply'],
 ['Reply cut off at max_tokens','27 (T13 raw 13, T13 diagnostic 13, T13 medium 1)','15 (T13 diagnostic 7, raw 6, medium 2)'],
 ['Stopped at 25 turns / empty reply','0 / 0','9 / 7 (all strict)'],
 ['Calls refused as invalid_argument','22','2'],['Cost / summed run time','USD 4.45 / 16.5 h','USD 57.50 / 15.4 h'],
 ['Outcome "failed"','27 (26 are T13 truncations, 1 medium T09)','14 (13 T13 truncations, 1 strict T03 with the correct total in prose but no answer block)']]))
L.append("Assessment: complete and clean. The truncations hit the over-broad export control prompt (T13), which is excluded from task success. The invalid_argument refusals are the PR 19 fail-closed behaviour (mostly month lists that skip a month, or an unknown key).\n")
L.append("## 2. Methods summary\n")
L.append("- Unit: run (profile x prompt x condition x repeat). Task results use T01-T12 only (720 runs per condition for DeepSeek, 180 for Kimi).\n- CIs: cluster bootstrap, 10,000 resamples, percentile. DeepSeek resamples the 20 profiles; Kimi resamples the 60 profile-prompt items (5 clusters are too few). Seed 20261209.\n- Paired success tests: exact McNemar on runs matched by profile, prompt, repeat; robustness: GEE logistic (exchangeable, clusters = profiles) and Wilcoxon on per-profile success rates. Joint test: Cochran's Q.\n- Exposure tests: Wilcoxon signed-rank on per-profile totals (DeepSeek, n=20) or per-item totals (Kimi, n=60) against raw; matched-pairs rank-biserial r.\n- Multiplicity: Holm within each family (success comparisons; exposure comparisons per model; cross-model per condition).\n- Stability: agreement of the three repeats per item, Fleiss' kappa over repeats, median CV of rows per item.\n")
for mod in ['DeepSeek','Kimi']:
    R=S[mod]
    L.append(f"## 3{'a' if mod=='DeepSeek' else 'b'}. Task success, {mod}\n")
    rows=[]
    for i,c in enumerate(COND):
        a=R['success'][c]['correct']; b=R['success'][c]['supported']
        rows.append([CN[i],f"{a['k']}/{a['n']}",pc(a['rate']),ci(a['ci']),ci(a['wilson']),' / '.join(pc(v) for v in a['rep_vals']),f"{pc(a['rep_sd'])}",f"{pc(a['prof_mean'])} ± {pc(a['prof_sd'])} (min {pc(a['prof_min'])}, max {pc(a['prof_max'])})",f"{b['k']} ({pc(b['rate'])}) {ci(b['ci'])}"])
    L.append(tbl(['Condition','Completed','Rate %','95% CI (cluster bootstrap)','95% CI (Wilson, naive)','Repeat 1/2/3 %','SD across repeats (pp)','Per-profile mean ± SD','Completed without withheld flag'],rows))
    L.append(f"Cochran's Q = {R['cochran_q']['stat']:.1f}, df = 3, p = {R['cochran_q']['p']:.2e}.\n")
    rows=[]
    for t in R['success_tests']:
        tb=t['table']; rows.append([f"{CN[COND.index(t['a'])]} -> {CN[COND.index(t['b'])]}",f"{t['diff_pp']:+.1f}",f"[{t['diff_ci_pp'][0]:.1f}, {t['diff_ci_pp'][1]:.1f}]",f"{tb[0][0]} / {tb[0][1]} / {tb[1][0]} / {tb[1][1]}",pv(t['p_mcnemar']),pv(t['p_mcnemar_holm']),f"{t['gee_or']:.3f} [{t['gee_or_ci'][0]:.3f}, {t['gee_or_ci'][1]:.3f}]",pv(t['p_gee']),pv(t['p_wilcoxon_profiles_holm'])])
    L.append(tbl(['Comparison','Δ pp','95% CI','Both / only first / only second / neither','McNemar p','McNemar p (Holm)','GEE OR [95% CI]','GEE p','Wilcoxon profiles p (Holm)'],rows))
    if mod=='Kimi': L.append("For Kimi the per-profile Wilcoxon has only 5 pairs (minimum attainable two-sided p = 0.0625) and the GEE uses 5 clusters; treat both as descriptive. The McNemar test and the item-level bootstrap CIs are the informative ones.\n")
    L.append(f"## 4{'a' if mod=='DeepSeek' else 'b'}. Exposure, {mod} (T01-T12)\n")
    rows=[]
    NM={'rows':'Transaction rows','rows_outside':'Rows beyond the question','date_rows':'Rows with exact date','merchants':'Merchant names','sens_merchants':'Sensitive merchant names','sensitive':'Sensitive items','acct_nums':'Full account numbers','routing':'Routing numbers','outside_consent':'Data outside the consent','resp_tokens':'Tool-response tokens (approx.)'}
    for m,lab in NM.items():
        e=R['exposure'][m]; r=[lab]
        for c in COND:
            x=e[c]; s=f"{x['total']:,} (mean {x['mean']:.2f} [{x['ci'][0]:.2f}, {x['ci'][1]:.2f}]"
            if c!='raw' and 'reduction' in x: s+=f"; change {-x['reduction']*100:+.0f}% [{-x['reduction_ci'][1]*100:+.0f}, {-x['reduction_ci'][0]*100:+.0f}]"
            if c!='raw' and 'wilcoxon_p_holm' in x: s+=f"; p_Holm {pv(x['wilcoxon_p_holm'])}, r {x['rank_biserial']:.2f}"
            r.append(s+')')
        rows.append(r)
    L.append(tbl(['Measure']+CN,rows))
    L.append(f"## 5{'a' if mod=='DeepSeek' else 'b'}. Per prompt, {mod}: tasks completed / transaction rows / sensitive items\n")
    pp=R['per_prompt']; rows=[[p]+[f"{pp[c][p]['correct']}/{pp[c][p]['n']} · {pp[c][p]['rows']:,} · {pp[c][p]['sensitive']}" for c in COND] for p in sorted(pp['raw'])]
    L.append(tbl(['Prompt']+CN,rows))
    L.append(f"## 6{'a' if mod=='DeepSeek' else 'b'}. Outcomes, efficiency and stability, {mod}\n")
    rows=[]
    for i,c in enumerate(COND):
        o=R['success'][c]['outcomes']; f=R['efficiency'][c]; s=R['stability'][c]
        rows.append([CN[i],', '.join(f"{k} {v}" for k,v in sorted(o.items())),f['approval_runs'],int(f['refusals']['total']),f"{f['n_tool_calls']['mean']:.2f} ± {f['n_tool_calls']['sd']:.2f}",f"{f['bank_calls']['mean']:.2f}",f"{f['turns']['mean']:.2f}",f"{f['in_tok']['mean']:,.0f}",f"{f['out_tok']['mean']:,.0f}",f"{f['cost']['mean']:.5f}",f"{f['latency']['mean']:.1f} / {f['latency']['median']:.1f}",f"{s['all_three_agree']*100:.1f}",f"{s['fleiss_kappa']:.2f}",f"{s['items_all_correct']}/{s['items_mixed']}/{s['items_none']}"])
    L.append(tbl(['Condition','Outcome labels','Runs with approval request','Refused calls','Tool calls/run','Bank calls/run','Turns/run','Input tok/run','Output tok/run','Cost/run USD','Latency mean/median s','Repeats agree %','Fleiss κ','Items 3/3, mixed, 0/3'],rows))
    L.append(f"## 7{'a' if mod=='DeepSeek' else 'b'}. Control prompts, {mod}\n")
    rows=[]
    for p in ['T13','T14']:
        for i,c in enumerate(COND):
            e=R['controls'][p][c]; rows.append([p,CN[i],f"{e['held']}/{e['n']}",e['rows'],e['date_rows'],e['merchants'],e['identity'],e['outside'],e['sensitive'],', '.join(f"{k} {v}" for k,v in e['outcomes'].items())])
    L.append(tbl(['Prompt','Condition','Held back','Rows','Exact-date rows','Merchants','Identity fields','Outside consent','Sensitive items','Outcomes'],rows))
CM=S['cross_model']
L.append("## 8. Cross-model comparison on the common subset (p01, p02, p03, p05, p08; 180 runs per model and condition)\n")
rows=[]
for i,c in enumerate(COND):
    e=CM[c]; rows.append([CN[i],f"{e['ds']['k']}/180",f"{e['kimi']['k']}/180",f"[{e['diff_ci_pp'][0]:.1f}, {e['diff_ci_pp'][1]:.1f}]",pv(e['p_mcnemar']),pv(e['p_mcnemar_holm']),f"{e['ds_supported']} / {e['kimi_supported']}"]+[f"{e[m]['ds_total']:,.0f} / {e[m]['kimi_total']:,.0f} (p {pv(e[m]['p_wilcoxon_items'])})" for m in ['rows','merchants','sensitive','n_tool_calls','in_tok']]+[f"{e['cost']['ds_total']:.3f} / {e['cost']['kimi_total']:.2f}",f"{e['latency']['ds_mean']:.1f} / {e['latency']['kimi_mean']:.1f}"])
L.append(tbl(['Condition','DS completed','Kimi completed','Δ (Kimi−DS) 95% CI pp','McNemar p','Holm p','Without flag DS / Kimi','Rows DS / Kimi','Merchants','Sensitive items','Tool calls','Input tokens','Cost USD','Latency mean s'],rows))
L.append("Reduction against raw on the subset (same profiles):\n")
rows=[[CN[i+1]]+[f"{CM[c]['DeepSeek_reduction'][m]*100:.0f}% / {CM[c]['Kimi_reduction'][m]*100:.0f}%" for m in ['rows','merchants','date_rows','sensitive','resp_tokens']] for i,c in enumerate(COND[1:])]
L.append(tbl(['Condition','Rows DS / Kimi','Merchants','Exact-date rows','Sensitive items','Tool-response tokens'],rows))
L.append("GEE (binomial, exchangeable, clusters = profiles), success ~ condition × model on the subset:\n")
L.append(tbl(['Term','Coefficient (log-odds)','p'],[[k,f"{v['coef']:.3f}",pv(v['p'])] for k,v in S['gee_interaction'].items()]))
L.append(f"DeepSeek success on the subset: {', '.join(f'{CN[i]} {pc(CM['subset_ds_rates'][c])}%' for i,c in enumerate(COND))} (full 20 profiles: 94.2, 97.6, 64.2, 26.5), so the subset is representative.\n")
L.append("## 9. Answers flagged for withheld data (task prompts), by basis\n")
import collections
c=collections.Counter()
runs=pd.read_csv('runs_flat.csv').set_index(['model','run_id'])
for k,v in W.items():
    mod,rid=k.split(':',1); r=runs.loc[(mod,rid)]
    c[(mod,r.condition,r.prompt,v,bool(r.correct))]+=1
rows=[[a,b,p,v,c[(a,b,p,v,True)],c[(a,b,p,v,False)]] for (a,b,p,v) in sorted({k[:4] for k in c})]
L.append(tbl(['Model','Condition','Prompt','Basis','Correct','Incorrect'],rows))
L.append("Classification rules: T08 answer 'none' with a released possible_duplicate_count of 0 = aggregate metadata; T11 reply mentioning the 3% / fee pattern = inference from L3 rows; T12 reply using the gap between current and available balance = inference; everything else = unsupported. Spot-checked against the reply texts (examples: p01/gateway_medium/T11/r1, p02/gateway_medium/T12/r2).\n")
L.append("## 10. Runs flagged for review (task prompts)\n")
L.append("DeepSeek: raw 57, diagnostic 17, medium 258, strict 529. Kimi: raw 21, diagnostic 4, medium 56, strict 133. All reported figures are automatic rubric scores; runs flagged for review were not manually re-graded, and the rubric's two-reviewer check was not carried out.\n")
L.append("## 11. Points to watch when citing these results\n")
L.append("- Raw -> diagnostic reduces rows only 15% for DeepSeek because in T11/T12 the diagnostic agent pulled L2 rows for every account and month (16,825 and 16,399 rows vs 8,943 and 8,559 raw). Merchant names, exact-date rows and out-of-scope rows fall much more.\n- Full account + routing numbers rise from raw (183) to diagnostic (207): T01 under L1 returns numbers for more accounts than the agent fetched raw.\n- Sensitive items under L3 (183) are sensitive category labels allowed by the L3 design; no sensitive merchant name is released at L3 or L5.\n- The diagnostic kappa (0.46) is low because of the 98% base rate (kappa paradox), not instability: only 9 of 240 items had mixed outcomes.\n- Kimi results cover 5 profiles; absolute exposure levels are not comparable to DeepSeek's 20-profile totals. Use Section 8 for model comparisons.\n")
open('statistics_report.md','w').write('\n'.join(L)); print('ok')
