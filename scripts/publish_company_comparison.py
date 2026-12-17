"""Figures and report for both direct background input and controlled residual fusion."""
import hashlib,json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];DIRECT=ROOT/'docs/experiments/004_company_history';FUSION=ROOT/'docs/experiments/005_company_fusion'
def table(frame):
    return '| '+' | '.join(frame.columns)+' |\n| '+' | '.join(['---']*len(frame.columns))+' |\n'+'\n'.join('| '+' | '.join(f'{v:.4f}' if isinstance(v,float) else str(v) for v in row)+' |' for row in frame.itertuples(index=False,name=None))
def run():
    original=pd.read_csv(ROOT/'results/rating_experiment/metrics.csv');original=original[original.task=='rating_week12'].groupby(['model','origin'],as_index=False)[['MAE','RMSE','CRPS','coverage90','width90']].mean()
    direct=pd.read_csv(DIRECT/'metrics.csv').set_index(['model','origin']);fusion=pd.read_csv(FUSION/'metrics.csv');base=original.set_index(['model','origin'])
    fig,axes=plt.subplots(1,2,figsize=(10,4),sharey=True)
    pairs=[('Shared_rating_ARX_plus_source','Company_full_ridge','Ridge'),('Rating_Transformer','Company_Transformer','Transformer'),('Rating_DDPM','Company_DDPM','DDPM')]
    for t,ax in zip([3,4],axes):
        x=np.arange(3);ax.bar(x-.18,[direct.loc[(a,t),'MAE'] for a,b,l in pairs],.36,label='Original',color='#667f94');ax.bar(x+.18,[direct.loc[(b,t),'MAE'] for a,b,l in pairs],.36,label='Company history + ID',color='#b87954')
        ax.set(xticks=x,xticklabels=[l for a,b,l in pairs],title=f'Observe {t} weeks',ylim=(0,.52));ax.spines['top'].set_visible(False);ax.spines['right'].set_visible(False)
    axes[0].set_ylabel('Rating MAE (lower is better)');axes[1].legend(frameon=False,fontsize=8);fig.tight_layout();fig.savefig(DIRECT/'company_history_mae.png',dpi=170);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10,4),sharey=True)
    for b,ax in zip(['Transformer','DDPM'],axes):
        ax.plot([3,4],[base.loc[(f'Rating_{b}',t),'MAE'] for t in [3,4]],marker='o',color='#333333',label='Original')
        for label,color in [('control','#7892a4'),('history','#ad795b'),('full','#688f76')]:
            g=fusion[fusion.model==f'Fusion_{b}_{label}'];ax.plot(g.origin,g.MAE,marker='o',color=color,label=f'Correction: {label}')
        ax.set(title=b,xticks=[3,4],xlabel='Observed weeks');ax.spines['top'].set_visible(False);ax.spines['right'].set_visible(False)
    axes[0].set_ylabel('Rating MAE (lower is better)');axes[1].legend(frameon=False,fontsize=8);fig.tight_layout();fig.savefig(FUSION/'fusion_mae.png',dpi=170);plt.close(fig)
    settings=json.loads((FUSION/'settings.json').read_text());settings['data_panel_sha256']=json.loads((ROOT/'data/company_history_v2/audit.json').read_text())['panel_sha256'];settings['backbone_sha256']={name:hashlib.sha256((ROOT/'results/rating_experiment'/name).read_bytes()).hexdigest() for seed in [17,42,101] for name in [f'rating_transformer_{seed}.pt',f'rating_ddpm_{seed}.pt',f'rating_ddpm_samples_{seed}.npz']}
    (FUSION/'settings.json').write_text(json.dumps(settings,indent=2))
    comparison=pd.concat([original[original.model.isin(['Rating_Transformer','Rating_DDPM'])],fusion],ignore_index=True);comparison.to_csv(FUSION/'comparison_metrics.csv',index=False)
    text='# 保留原模型的公司背景修正实验\n\n本轮在004直接加入公司特征的结果后提出，属于探索性改进；使用同一383部作品、766个起点和17／42／101三个种子。\n\n## 做法和控制变量\n\n冻结002原Transformer和DDPM权重，让小型岭回归学习训练组的预测残差，分别使用：control原有评分／辅助特征；history再加7个公司历史统计；full再加公司身份。control不使用公司信息，是判断收益是否来自公司背景所必需的对照。\n\n正则强度为0.1、1、10、100、1000，修正权重为0、0.25、0.5、1。Transformer以验证MAE选择；DDPM以验证CRPS选择。包含0以允许验证结果拒绝修正。测试不参与选择。DDPM只平移原有评分样本并裁剪至1—10分，不重新生成原测试样本。\n\n残差来自原网络对训练集的样本内预测，并非交叉拟合，仍可能有过拟合偏差。所有方案和种子一并报告，不挑选测试最好的权重。\n\n## 结果\n\n'+table(comparison)+'\n\n![残差修正的评分预测比较](fusion_mae.png)\n\n第4周DDPM的full版本MAE为0.3015，原版0.3044，但不加公司信息的control为0.2998；不能把相对原版的微小改善归功于公司信息。Transformer原版第4周MAE为0.2921，仍低于所有本轮修正版。两个观察周的配对区间与CRPS、覆盖和宽度须一并查看。\n\n公司背景在这一已查看测试组上的增量价值尚无稳定证据。它可能已反映在早期评分中，也可能仍受背景噪声、样本数量及模型结构影响；本实验不能区分这些原因，更不能证明公司不影响制作质量。\n\n## 可复查内容\n\nseed_metrics.csv、predictions.csv、paired_bootstrap.csv、settings.json和audit.json包含逐种子结果、逐条预测、配对比较、验证选择与核验。原权重哈希记录在settings.json；工作区与数据来源见[补齐说明](../../公司历史补齐实验说明.md)，直接输入对照见[004实验](../004_company_history/README.md)。\n'
    (FUSION/'README.md').write_text(text)
    text=(DIRECT/'README.md').read_text().split('\n## 本轮解读')[0]
    text+='\n## 本轮解读\n\n训练身份词表119个：96个官方Person ID与23个有历史名称证据的本地代理ID（负数）。公司身份／全部背景回归在第4周MAE略降，但第3周变差，配对区间均包含0；两个直接输入背景的神经模型在本测试组均变差。\n\n![补齐公司历史后的直接输入比较](company_history_mae.png)\n\n另测试了保留原权重的小幅残差修正，并加入无公司信息的校正对照，见[005实验](../005_company_fusion/README.md)。没有将后者的变化写回本轮成绩。训练恒定输入在本轮神经模型中屏蔽，避免未见公司标志启用未训练的随机权重；原有10维序列在训练中均有变化，不影响原模型。\n\n47份来源清单及CRC／SHA校验方式见source_manifest.csv；11711条当前队列正式制作关联见official_company_credits.csv。完整归档仅第一份下载并验证整体SHA，其余以HTTP范围读取所需ZIP成员并验证成员CRC，不宣称验证了未下载的完整归档SHA。\n'
    (DIRECT/'README.md').write_text(text)
if __name__=='__main__':run()
