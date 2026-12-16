# 评分专版实验：前3／4周预测第12周平台评分

当前默认任务只有评分预测。表中所有连续预测误差均以评分点计量；分类目标为高评分或评分下降。历史热度实验位于docs/archive，不作为本实验成绩。

## 数据

849部候选中715部具备完整12周数值记录，616部同时在第3／4／12周有有效评分。本评分专版采用共同评分队列：

| split | works | prediction_origins |
| --- | --- | --- |
| train | 154 | 308 |
| validation | 105 | 210 |
| test | 124 | 248 |

训练／验证／测试使用固定首播日期段，并留出第12周标签成熟间隔。同一作品第3周和第4周均可评分，比较对象一致。当前共766个预测起点；样本是作品×起点，不是同样数量的独立作品。旧混合实验的390部、773起点不再作为本版样本数。

## 平台评分预测

深度及抽样模型汇总种子17、42、101平均，参数与检查点只在验证数据选择。MAE、RMSE越小越好。

| model | origin | works | MAE | RMSE |
| --- | --- | --- | --- | --- |
| ARIMA100_with_persistence_fallback | 3 | 124 | 0.4121 | 0.6234 |
| ARIMA100_with_persistence_fallback | 4 | 124 | 0.4599 | 0.6364 |
| Current_rating | 3 | 124 | 0.4121 | 0.6234 |
| Current_rating | 4 | 124 | 0.3194 | 0.4454 |
| Mean_rating_change_ARIMA010_drift | 3 | 124 | 1.5956 | 2.2375 |
| Mean_rating_change_ARIMA010_drift | 4 | 124 | 1.3142 | 1.9939 |
| Pooled_rating_AR1 | 3 | 124 | 0.4454 | 0.5983 |
| Pooled_rating_AR1 | 4 | 124 | 0.3740 | 0.4758 |
| Rating_ARX_residual_bootstrap | 3 | 124 | 0.3974 | 0.5798 |
| Rating_ARX_residual_bootstrap | 4 | 124 | 0.3279 | 0.4377 |
| Rating_DDPM | 3 | 124 | 0.3803 | 0.5687 |
| Rating_DDPM | 4 | 124 | 0.3044 | 0.4173 |
| Rating_Transformer | 3 | 124 | 0.3693 | 0.5739 |
| Rating_Transformer | 4 | 124 | 0.2921 | 0.4059 |
| Rating_only_ridge | 3 | 124 | 0.3911 | 0.5803 |
| Rating_only_ridge | 4 | 124 | 0.3180 | 0.4296 |
| Shared_rating_ARX | 3 | 124 | 0.3996 | 0.5801 |
| Shared_rating_ARX | 4 | 124 | 0.3253 | 0.4336 |
| Shared_rating_ARX_plus_source | 3 | 124 | 0.3924 | 0.5757 |
| Shared_rating_ARX_plus_source | 4 | 124 | 0.3199 | 0.4304 |

![评分预测误差](rating_mae.png)

ARIMA只在四个评分均有效且拟合通过时使用(1,0,0)，否则回退当前评分。三四周历史很短，回退比例与设置见settings.json；不能把回退版本称为充分估计的复杂ARIMA。

## 评分概率分布

DDPM直接生成第12周评分变化，再还原到1—10分；它不预测关注净增。统计对照用评分回归及训练期评分残差抽样，残差尺度只用验证CRPS选择。CRPS、覆盖和宽度同时报告。

| model | origin | CRPS | coverage90 | width90 |
| --- | --- | --- | --- | --- |
| Rating_ARX_residual_bootstrap | 3 | 0.2963 | 0.8790 | 1.4933 |
| Rating_ARX_residual_bootstrap | 4 | 0.2376 | 0.9086 | 1.4915 |
| Rating_DDPM | 3 | 0.2751 | 0.8280 | 1.2597 |
| Rating_DDPM | 4 | 0.2214 | 0.8602 | 1.1814 |

![评分概率评价](rating_uncertainty.png)

## 评分相关分类

高评分定义为第12周评分≥8.0；评分下降定义为相对当前下降≥0.5分。两个阈值在本评分专版配置中固定。概率成绩及正例数见rating_outcome_classification.csv。AP不等于分类准确率。

## 核验、解释与限制

audit.json记录逐条预测与数据标签匹配、评分边界、分类指标、区间及独立CRPS检查。paired_bootstrap.csv按作品重抽样，深度模型先平均种子误差；置信区间不代表其他季度，也未覆盖全部训练随机性。该时间外测试组此前已在旧实验中查看；本版属于探索性回测，仍需未使用的新季度确认。

Transformer在本测试集的MAE为0.3693／0.2921，相对当前评分基线降低约10.4%／8.5%。按作品配对重抽样，相对该基线的MAE差95%区间分别为[-0.0655,-0.0182]和[-0.0470,-0.0068]。DDPM点预测改善的区间包含0，不宣称其点预测显著优于基线。概率模型的CRPS、覆盖和宽度须一并解释；本轮DDPM覆盖不足，需要保留这一限制。

本任务预测平台口碑，不是客观作品质量。后续未播内容可能带来新信息，模型不能保证提前知道。第4周预测更准也会少一周提前量。完整队列筛选、后期候选ID发现、首次归档首播日期固定、以导出时间近似可用时间都是限制。原作类型标签可以作消融；开播前原作人气、当前评论情绪仍未进入历史特征。rating_predictions.csv发布逐条数值预测，便于复查，不含评论正文。

默认命令及定义见[评分方案](../../评分预测方案.md)和[运行说明](../../实验运行说明.md)。方法参考：[时间序列预测工具](https://otexts.com/fpp3/toolbox.html)、[TimeGrad的条件扩散预测思想](https://proceedings.mlr.press/v139/rasul21a.html)、[DDPM](https://arxiv.org/abs/2006.11239)、[Improved DDPM的余弦调度](https://arxiv.org/abs/2102.09672)。本项目预测一个终点的标量评分，未复现完整TimeGrad。
