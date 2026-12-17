"""Plot paired rating errors; smaller is better."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'docs/experiments/003_background'
def run():
    m=pd.read_csv(DEST/'metrics.csv').set_index(['model','origin'])
    pairs=[('Shared_rating_ARX_plus_source','Company_identity_ridge','Ridge: identity'),('Shared_rating_ARX_plus_source','Background_ridge','Ridge: full bg'),('Rating_Transformer','Background_Transformer','Transformer'),('Rating_DDPM','Background_DDPM','DDPM')]
    fig,axes=plt.subplots(1,2,figsize=(11,4.2),sharey=True)
    for t,ax in zip([3,4],axes):
        x=np.arange(len(pairs));ax.bar(x-.18,[m.loc[(a,t),'MAE'] for a,b,l in pairs],.36,label='Original',color='#6a8ba6');ax.bar(x+.18,[m.loc[(b,t),'MAE'] for a,b,l in pairs],.36,label='With background',color='#df9b61')
        ax.set(xticks=x,xticklabels=[l for a,b,l in pairs],title=f'Observe {t} weeks -> week-12 rating',ylim=(0,.52))
        ax.tick_params(axis='x',labelrotation=20);ax.spines['top'].set_visible(False);ax.spines['right'].set_visible(False)
    axes[0].set_ylabel('MAE (rating points; lower is better)');axes[1].legend(frameon=False)
    fig.tight_layout();fig.savefig(DEST/'background_mae.png',dpi=170);plt.close(fig)
if __name__=='__main__':run()
