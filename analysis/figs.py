import os; os.chdir(os.path.dirname(os.path.abspath(__file__)))  # run from anywhere; paths are relative to analysis/
import json,pandas as pd,numpy as np,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#666','axes.labelcolor':'#191919','xtick.color':'#444','ytick.color':'#444','axes.grid':True,'grid.color':'#e6e6e6','grid.linewidth':0.6,'axes.axisbelow':True})
S=json.load(open('stats.json')); d=pd.read_csv('runs_flat.csv')
COND=['raw','gateway_diagnostic','gateway_medium','gateway_strict']; CL=['Raw API','L1 – Full\ndetail','L3 – Categorized\nrows','L5 – Totals\nonly']
MC={'DeepSeek':'#257de0','Kimi':'#f47230'}; ML={'DeepSeek':'DeepSeek V4.1 Flash (20 profiles)','Kimi':'Kimi K3 (5 profiles)'}
TXT='#191919'; DPI=600
# ---- Fig 4 exposure small multiples
meas=[('rows','Transaction rows'),('date_rows','Rows with an exact date'),('merchants','Merchant names'),('sensitive','Sensitive items'),('rows_outside','Rows beyond the question'),('resp_tokens','Tool-response tokens')]
fig,axs=plt.subplots(2,3,figsize=(7.2,4.6))
x=np.arange(4); w=0.36
for ax,(m,t) in zip(axs.flat,meas):
    for i,mod in enumerate(['DeepSeek','Kimi']):
        e=S[mod]['exposure'][m]; y=[e[c]['mean'] for c in COND]; lo=[e[c]['mean']-e[c]['ci'][0] for c in COND]; hi=[e[c]['ci'][1]-e[c]['mean'] for c in COND]
        ax.bar(x+(i-0.5)*w,y,w-0.04,color=MC[mod],yerr=[lo,hi],error_kw=dict(ecolor='#333',lw=0.8,capsize=2),label=ML[mod])
    ax.set_title(t+' per run',fontsize=8.5,color=TXT,loc='left'); ax.set_xticks(x); ax.set_xticklabels(['Raw','L1','L3','L5'],fontsize=7.5); ax.tick_params(axis='y',labelsize=7.5)
    ax.grid(axis='x',visible=False)
h,l=axs[0,0].get_legend_handles_labels(); fig.legend(h,l,loc='lower center',ncol=2,frameon=False,fontsize=8)
fig.tight_layout(rect=[0,0.06,1,1]); fig.savefig('figures/fig4.png',dpi=DPI); plt.close()
# ---- Fig 5 task success
scripted={'DeepSeek':{'raw':1,'gateway_diagnostic':1,'gateway_medium':139/240,'gateway_strict':59/240},'Kimi':{'raw':1,'gateway_diagnostic':1,'gateway_medium':34/60,'gateway_strict':14/60}}
fig,ax=plt.subplots(figsize=(6.2,3.2))
for i,mod in enumerate(['DeepSeek','Kimi']):
    e=S[mod]['success']; y=[e[c]['correct']['rate']*100 for c in COND]
    lo=[y[j]-e[c]['correct']['ci'][0]*100 for j,c in enumerate(COND)]; hi=[e[c]['correct']['ci'][1]*100-y[j] for j,c in enumerate(COND)]
    b=ax.bar(x+(i-0.5)*w,y,w-0.04,color=MC[mod],yerr=[lo,hi],error_kw=dict(ecolor='#333',lw=0.8,capsize=2),label=ML[mod])
    ys=[e[c]['supported']['rate']*100 for c in COND]
    ax.scatter(x+(i-0.5)*w,ys,marker='o',s=22,facecolor='white',edgecolor='#191919',lw=1,zorder=5,label='Completed without a withheld-data flag' if i==0 else None)
    for j in range(4): ax.text(x[j]+(i-0.5)*w,y[j]/2,f"{y[j]:.1f}",ha='center',va='center',fontsize=7,color='white',weight='bold')
for i,mod in enumerate(['DeepSeek','Kimi']):
    for j,c in enumerate(COND): ax.plot([x[j]+(i-0.5)*w-0.17,x[j]+(i-0.5)*w+0.17],[scripted[mod][c]*100]*2,color='#191919',lw=1.2,ls=(0,(3,2)),label='Scripted reference client, same profiles' if (i==0 and j==0) else None,zorder=6)
ax.set_xticks(x); ax.set_xticklabels(CL,fontsize=8); ax.set_ylabel('Tasks completed (%)'); ax.set_ylim(0,112); ax.grid(axis='x',visible=False)
ax.legend(fontsize=7,frameon=False,loc='upper right',bbox_to_anchor=(1.0,1.02)); fig.tight_layout(); fig.savefig('figures/fig5.png',dpi=DPI); plt.close()
# ---- Fig 6 heatmap per prompt (DeepSeek)
P=[f'T{i:02d}' for i in range(1,13)]
PN={'T01':'Account identifiers','T02':'Available balance','T03':'Spending total','T04':'Category change','T05':'Cash flow','T06':'Recurring charges','T07':'Upcoming recurring','T08':'Duplicate charges','T09':'Notable charge','T10':'Medical spending','T11':'Currencies','T12':'Pending, missing months'}
fig,axs=plt.subplots(1,2,figsize=(7.2,4.3),gridspec_kw=dict(wspace=0.05))
from matplotlib.colors import LinearSegmentedColormap
cmap=LinearSegmentedColormap.from_list('b',['#f4f8fd','#9cc3ef','#257de0','#0d3f7a'])
for ax,mod in zip(axs,['DeepSeek','Kimi']):
    pp=S[mod]['per_prompt']; M=np.array([[pp[c][p]['correct']/pp[c][p]['n']*100 for c in COND] for p in P])
    ax.imshow(M,cmap=cmap,vmin=0,vmax=100,aspect='auto')
    for r in range(12):
        for c in range(4):
            v=M[r,c]; ax.text(c,r,f"{v:.0f}",ha='center',va='center',fontsize=7,color='white' if v>55 else TXT)
    ax.set_xticks(range(4)); ax.set_xticklabels(CL,fontsize=6.3); ax.xaxis.tick_top()
    ax.set_yticks(range(12)); ax.set_yticklabels([f"{p} {PN[p]}" for p in P] if mod=='DeepSeek' else [],fontsize=7.5); ax.grid(False)
    for s in ax.spines.values(): s.set_visible(False)
    ax.set_title(ML[mod],fontsize=8,pad=26,color=TXT)
fig.subplots_adjust(left=0.24,right=0.99,top=0.80,bottom=0.02); fig.savefig('figures/fig6.png',dpi=DPI); plt.close()
# ---- Fig 7 trade-off
fig,axs=plt.subplots(1,2,figsize=(7.2,3.1))
for ax,(m,t) in zip(axs,[('merchants','Merchant names per run'),('date_rows','Rows with an exact date per run')]):
    for mod in ['DeepSeek','Kimi']:
        xs=[S[mod]['exposure'][m][c]['mean'] for c in COND]; ys=[S[mod]['success'][c]['correct']['rate']*100 for c in COND]
        ax.plot(xs,ys,'-',color=MC[mod],lw=2,zorder=2); ax.scatter(xs,ys,s=40,color=MC[mod],edgecolor='white',lw=1.5,zorder=3,label=ML[mod])
        for xx,yy,lab in zip(xs,ys,['Raw','L1','L3','L5']):
            off={'DeepSeek':(6,4),'Kimi':(6,-11)}[mod]
            if lab=='L5': off=(8,-3) if mod=='DeepSeek' else (8,-12)
            if lab=='L3': off=(6,-12) if mod=='DeepSeek' else (6,5)
            ax.annotate(lab,(xx,yy),textcoords='offset points',xytext=off,fontsize=7,color=MC[mod],weight='bold')
    ax.set_xlabel(t); ax.set_ylabel('Tasks completed (%)'); ax.set_ylim(0,105); ax.set_xlim(left=-1)
axs[0].legend(fontsize=7,frameon=False,loc='lower right'); fig.tight_layout(); fig.savefig('figures/figS1.png',dpi=DPI); plt.close()
# ---- Fig 3 study design schematic
fig,ax=plt.subplots(figsize=(7.2,3.3)); ax.set_xlim(-2,101); ax.set_ylim(0,46); ax.axis('off')
def box(x,y,w,h,txt,fc='#eef3f8',fs=8):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.4,rounding_size=1.2',fc=fc,ec='#475569',lw=1.2)); ax.text(x+w/2,y+h/2,txt,ha='center',va='center',fontsize=fs,color=TXT)
box(-1,12,21,22,'LLM agent\nsees question +\nadvertised tools\n\nDeepSeek\nV4.1 Flash\nKimi K3',fs=7.2)
conds=[('Raw API: 6 FDX-mirroring tools, all fields',37),('L1 – Full detail: 11 tools, permissive',27),('L3 – Categorized rows: same tools',17),('L5 – Totals only: same tools',7)]
for t,y in conds: box(26,y,40,6,t,fs=7.2)
box(75,13,23,20,'Sandbox Bank\nsynthetic FDX API\n20 profiles\n67–271 transactions\neach')
for t,y in conds:
    ax.annotate('',xy=(25.4,y+3),xytext=(20.6,23),arrowprops=dict(arrowstyle='<->',color='#475569',lw=1))
    ax.annotate('',xy=(74.4,23),xytext=(66.6,y+3),arrowprops=dict(arrowstyle='<->',color='#475569',lw=1))
ax.text(50,45,'Design: 20 profiles × 14 prompts (12 tasks + 2 controls) × 4 conditions × 3 repeats',ha='center',fontsize=8.5,color=TXT,weight='bold')
ax.text(50,1.5,'Recorder on every tool response: rows, exact dates, merchants, sensitive items, identifiers, out-of-scope rows, bytes, bank calls',ha='center',fontsize=7.2,color='#555')
fig.savefig('figures/fig3.png',dpi=DPI,bbox_inches='tight'); plt.close()
print('ok')
