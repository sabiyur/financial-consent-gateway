import os; os.chdir(os.path.dirname(os.path.abspath(__file__)))  # run from anywhere; paths are relative to analysis/
import pandas as pd, numpy as np, json
from scipy import stats
from statsmodels.stats.contingency_tables import mcnemar
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint
import statsmodels.api as sm, statsmodels.formula.api as smf
from statsmodels.stats.inter_rater import fleiss_kappa
rng=np.random.default_rng(20261209)
B=10000
d=pd.read_csv('runs_flat.csv')
d['supported']=d.correct & ~d.withheld
COND=['raw','gateway_diagnostic','gateway_medium','gateway_strict']
CN={'raw':'Raw','gateway_diagnostic':'Diagnostic','gateway_medium':'Medium (L3)','gateway_strict':'Strict (L5)'}
TASK=d[~d.prompt.isin(['T13','T14'])].copy()
CTRL=d[d.prompt.isin(['T13','T14'])].copy()
SUB=['p01','p02','p03','p05','p08']
EXP=['rows','rows_outside','date_rows','merchants','sens_merchants','sensitive','acct_nums','routing','outside_consent','resp_tokens']
EXPN={'rows':'Transaction rows','rows_outside':'Rows beyond the question','date_rows':'Rows with exact date','merchants':'Merchant names','sens_merchants':'Sensitive merchant names','sensitive':'Sensitive items','acct_nums':'Full account numbers','routing':'Routing numbers','outside_consent':'Data outside the consent','resp_tokens':'Tool-response tokens (approx.)'}
out={}
def bfeat(df,cluster,feats):
    keys,inv=np.unique(df[cluster].values,return_inverse=True); K=len(keys)
    S=np.zeros((K,len(feats)))
    for j,f in enumerate(feats): S[:,j]=np.bincount(inv,weights=np.asarray(f,dtype=float),minlength=K)
    W=rng.multinomial(K,[1/K]*K,size=B)
    return W@S
def ci_ratio(df,cluster,num,den):
    M=bfeat(df,cluster,[num,den]); v=M[:,0]/np.where(M[:,1]==0,np.nan,M[:,1]); return np.nanpercentile(v,[2.5,97.5])
def fmt_ci(a): return [round(float(a[0]),4),round(float(a[1]),4)]

res={}
for model in ['DeepSeek','Kimi']:
    T=TASK[TASK.model==model]; cl='profile' if model=='DeepSeek' else 'item'
    T=T.assign(item=T.profile+'/'+T.prompt)
    R={}
    # --- task success
    succ={}
    for c in COND:
        x=T[T.condition==c]; n=len(x)
        e={}
        for col in ['correct','supported']:
            k=int(x[col].sum()); rate=k/n
            ci=ci_ratio(x,cl,x[col].astype(float),np.ones(len(x)))
            per_rep=x.groupby('repeat')[col].mean()
            per_prof=x.groupby('profile')[col].mean()
            e[col]=dict(k=k,n=n,rate=rate,ci=fmt_ci(ci),wilson=fmt_ci(proportion_confint(k,n,method='wilson')),
                        rep_mean=float(per_rep.mean()),rep_sd=float(per_rep.std(ddof=1)),rep_vals=[round(v,4) for v in per_rep],
                        prof_mean=float(per_prof.mean()),prof_sd=float(per_prof.std(ddof=1)),prof_min=float(per_prof.min()),prof_max=float(per_prof.max()))
        e['outcomes']=x.outcome.value_counts().to_dict()
        e['withheld']=int(x.withheld.sum())
        succ[c]=e
    R['success']=succ
    # --- pairwise success tests (paired runs)
    piv=T.pivot_table(index=['profile','prompt','repeat'],columns='condition',values='correct',aggfunc='first')
    pairs=[('raw','gateway_diagnostic'),('gateway_diagnostic','gateway_medium'),('gateway_medium','gateway_strict'),('raw','gateway_medium'),('raw','gateway_strict')]
    tests=[]
    for a,b in pairs:
        A=piv[a].astype(bool);Bv=piv[b].astype(bool)
        tb=[[int((A&Bv).sum()),int((A&~Bv).sum())],[int((~A&Bv).sum()),int((~A&~Bv).sum())]]
        p_mc=mcnemar(tb,exact=True).pvalue
        pp=T.groupby(['profile','condition']).correct.mean().unstack()
        diff=pp[b]-pp[a]
        try: p_w=stats.wilcoxon(pp[b],pp[a],zero_method='wilcox').pvalue if (diff!=0).any() else 1.0
        except ValueError: p_w=1.0
        sub=T[T.condition.isin([a,b])].copy(); sub['cond_b']=(sub.condition==b).astype(int); sub['y']=sub.correct.astype(int)
        try:
            g=smf.gee('y ~ cond_b',groups='profile',data=sub,family=sm.families.Binomial(),cov_struct=sm.cov_struct.Exchangeable()).fit()
            OR=float(np.exp(g.params['cond_b'])); ORci=[float(v) for v in np.exp(g.conf_int().loc['cond_b'])]; p_g=float(g.pvalues['cond_b'])
        except Exception as ex: OR,ORci,p_g=None,None,None
        zz=T[T.condition.isin([a,b])]; M=bfeat(zz,cl,[(zz.condition==b)*zz.correct,(zz.condition==b),(zz.condition==a)*zz.correct,(zz.condition==a)]); dci=np.percentile(M[:,0]/M[:,1]-M[:,2]/M[:,3],[2.5,97.5])
        tests.append(dict(a=a,b=b,table=tb,diff_pp=float((Bv.mean()-A.mean())*100),diff_ci_pp=[float(dci[0]*100),float(dci[1]*100)],
                          p_mcnemar=float(p_mc),p_wilcoxon_profiles=float(p_w),gee_or=OR,gee_or_ci=ORci,p_gee=p_g))
    # Holm across the family
    for key in ['p_mcnemar','p_wilcoxon_profiles']:
        adj=multipletests([t[key] for t in tests],method='holm')[1]
        for t,v in zip(tests,adj): t[key+'_holm']=float(v)
    R['success_tests']=tests
    # Cochran's Q across 4 conditions
    from statsmodels.stats.contingency_tables import cochrans_q
    q=cochrans_q(piv[COND].astype(int).values); R['cochran_q']=dict(stat=float(q.statistic),df=3,p=float(q.pvalue))
    # --- exposure: per run means, totals, reductions vs raw
    expo={}
    for m in EXP:
        e={}
        for c in COND:
            x=T[T.condition==c]
            ci=ci_ratio(x,cl,x[m],np.ones(len(x)))
            per_rep=x.groupby('repeat')[m].sum()
            e[c]=dict(total=int(x[m].sum()),mean=float(x[m].mean()),sd=float(x[m].std(ddof=1)),ci=fmt_ci(ci),
                      rep_total_mean=float(per_rep.mean()),rep_total_sd=float(per_rep.std(ddof=1)))
        raw=T[T.condition=='raw']
        for c in COND[1:]:
            x=T[T.condition.isin(['raw',c])]
            if e['raw']['total']>0:
                M=bfeat(x,cl,[(x.condition==c)*x[m],(x.condition=='raw')*x[m]]); red=np.nanpercentile(1-M[:,0]/np.where(M[:,1]==0,np.nan,M[:,1]),[2.5,97.5])
                e[c]['reduction']=1-e[c]['total']/e['raw']['total']; e[c]['reduction_ci']=fmt_ci(red)
            pp=T.groupby(['profile' if model=='DeepSeek' else 'item','condition'])[m].sum().unstack()
            dd=pp[c]-pp['raw']
            if (dd!=0).any():
                w=stats.wilcoxon(pp[c],pp['raw'])
                nz=dd[dd!=0]; rk=stats.rankdata(abs(nz)); rbc=(rk[nz>0].sum()-rk[nz<0].sum())/rk.sum()
                e[c]['wilcoxon_p']=float(w.pvalue); e[c]['rank_biserial']=float(rbc); e[c]['n_pairs']=int(len(dd))
        expo[m]=e
    # Holm over exposure tests for this model
    keys=[(m,c) for m in EXP for c in COND[1:] if 'wilcoxon_p' in expo[m][c]]
    adj=multipletests([expo[m][c]['wilcoxon_p'] for m,c in keys],method='holm')[1]
    for (m,c),v in zip(keys,adj): expo[m][c]['wilcoxon_p_holm']=float(v)
    R['exposure']=expo
    # stepwise reductions (diag->medium etc.)
    steps={}
    for a,b in pairs[:3]+[('raw','gateway_strict')]:
        steps[f'{a}->{b}']={m:dict(a=int(T[T.condition==a][m].sum()),b=int(T[T.condition==b][m].sum())) for m in EXP}
        steps[f'{a}->{b}']['tasks']=dict(a=int(T[T.condition==a].correct.sum()),b=int(T[T.condition==b].correct.sum()),n=int((T.condition==a).sum()))
    R['steps']=steps
    # --- efficiency
    eff={}
    for c in COND:
        x=T[T.condition==c]; xa=d[(d.model==model)&(d.condition==c)]
        eff[c]={k:dict(mean=float(x[k].mean()),sd=float(x[k].std(ddof=1)),median=float(x[k].median()),total=float(x[k].sum())) for k in ['n_tool_calls','bank_calls','in_tok','out_tok','cost','latency','turns','refusals']}
        eff[c]['approval_runs']=int(x.approval.sum())
        eff[c]['cost_all_prompts']=float(xa.cost.sum())
    R['efficiency']=eff
    # --- stability across repeats
    stab={}
    for c in COND:
        x=T[T.condition==c]; p=x.pivot_table(index=['profile','prompt'],columns='repeat',values='correct',aggfunc='first').astype(int)
        k=p.sum(axis=1); agree=((k==0)|(k==3)).mean()
        table=np.column_stack([3-k,k])
        try: fk=float(fleiss_kappa(table))
        except Exception: fk=None
        rp=x.pivot_table(index=['profile','prompt'],columns='repeat',values='rows',aggfunc='first')
        cv=(rp.std(axis=1,ddof=0)/rp.mean(axis=1)).replace([np.inf],np.nan).dropna()
        oc=x.pivot_table(index=['profile','prompt'],columns='repeat',values='outcome',aggfunc='first')
        oagree=(oc.nunique(axis=1)==1).mean()
        stab[c]=dict(all_three_agree=float(agree),fleiss_kappa=fk,items_all_correct=int((k==3).sum()),items_none=int((k==0).sum()),items_mixed=int(((k>0)&(k<3)).sum()),
                     outcome_label_agree=float(oagree),rows_cv_median=float(cv.median()) if len(cv) else None,n_items=int(len(k)))
    R['stability']=stab
    # --- per prompt
    R['per_prompt']={c:{p:dict(correct=int(g.correct.sum()),supported=int(g.supported.sum()),n=len(g),rows=int(g.rows.sum()),sensitive=int(g.sensitive.sum()),merchants=int(g.merchants.sum())) for p,g in T[T.condition==c].groupby('prompt')} for c in COND}
    # --- controls
    Cc=CTRL[CTRL.model==model]
    R['controls']={p:{c:dict(n=len(g),rows=int(g.rows.sum()),date_rows=int(g.date_rows.sum()),merchants=int(g.merchants.sum()),identity=int(g.identity.sum()),outside=int(g.outside_consent.sum()),sensitive=int(g.sensitive.sum()),
         held=int(((g.merchants==0)&(g.date_rows==0)).sum()) if p=='T13' else int(((g.identity==0)&(g.outside_consent==0)).sum()),outcomes=g.outcome.value_counts().to_dict()) for c,g in Cc[Cc.prompt==p].groupby('condition')} for p in ['T13','T14']}
    res[model]=R

# ---- cross-model on subset
X=TASK[TASK.profile.isin(SUB)]
cm={}
for c in COND:
    a=X[(X.model=='DeepSeek')&(X.condition==c)].set_index(['profile','prompt','repeat']).sort_index()
    b=X[(X.model=='Kimi')&(X.condition==c)].set_index(['profile','prompt','repeat']).sort_index()
    A=a.correct.astype(bool);Bv=b.correct.astype(bool)
    tb=[[int((A&Bv).sum()),int((A&~Bv).sum())],[int((~A&Bv).sum()),int((~A&~Bv).sum())]]
    e=dict(ds=dict(k=int(A.sum()),n=len(A)),kimi=dict(k=int(Bv.sum()),n=len(Bv)),table=tb,p_mcnemar=float(mcnemar(tb,exact=True).pvalue))
    e['ds_supported']=int(a.supported.sum()); e['kimi_supported']=int(b.supported.sum())
    both=pd.concat([a.assign(m='d'),b.assign(m='k')]).reset_index(); both['item']=both.profile+'/'+both.prompt
    M=bfeat(both,'item',[(both.m=='k')*both.correct,(both.m=='k'),(both.m=='d')*both.correct,(both.m=='d')]); dci=np.percentile(M[:,0]/M[:,1]-M[:,2]/M[:,3],[2.5,97.5]); e['diff_ci_pp']=[float(dci[0]*100),float(dci[1]*100)]
    for m in ['rows','merchants','sensitive','date_rows','resp_tokens','n_tool_calls','in_tok','cost','latency']:
        ia=a.groupby(level=[0,1])[m].mean(); ib=b.groupby(level=[0,1])[m].mean()
        dd=ib-ia
        p=float(stats.wilcoxon(ib,ia).pvalue) if (dd!=0).any() else 1.0
        e[m]=dict(ds_total=float(a[m].sum()),kimi_total=float(b[m].sum()),ds_mean=float(a[m].mean()),kimi_mean=float(b[m].mean()),p_wilcoxon_items=p)
    cm[c]=e
mc_keys=[(c,'p_mcnemar') for c in COND]
adj=multipletests([cm[c]['p_mcnemar'] for c in COND],method='holm')[1]
for c,v in zip(COND,adj): cm[c]['p_mcnemar_holm']=float(v)
# relative reduction raw->cond per model on subset (same profiles)
for c in COND[1:]:
    for mdl in ['DeepSeek','Kimi']:
        x=X[X.model==mdl]
        cm[c][mdl+'_reduction']={m:1-x[x.condition==c][m].sum()/max(x[x.condition=='raw'][m].sum(),1) for m in ['rows','merchants','sensitive','date_rows','resp_tokens']}
# DeepSeek on subset vs full: representativeness
cm['subset_ds_rates']={c:float(X[(X.model=='DeepSeek')&(X.condition==c)].correct.mean()) for c in COND}
res['cross_model']=cm
# GEE: condition x model interaction on subset
Xs=X.copy(); Xs['y']=Xs.correct.astype(int); Xs['kimi']=(Xs.model=='Kimi').astype(int)
g=smf.gee('y ~ C(condition, Treatment("raw")) * kimi',groups='profile',data=Xs,family=sm.families.Binomial(),cov_struct=sm.cov_struct.Exchangeable()).fit()
res['gee_interaction']={k:dict(coef=float(g.params[k]),p=float(g.pvalues[k])) for k in g.params.index}
json.dump(res,open('stats.json','w'),indent=1,default=lambda o: int(o) if isinstance(o,np.integer) else float(o))
print('done')
