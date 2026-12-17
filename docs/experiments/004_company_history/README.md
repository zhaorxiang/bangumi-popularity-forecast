# 公司历史补齐后的评分预测实验

本轮仍使用383部作品、766个起点，前3／4周预测第12周评分。它在同一分支上继续试验，003保留上轮结果。

## 数据真正补了什么

DeepSeek核对官方职务编码67（动画制作），经独立核验后补采每个预测输入快照的作品—公司职务记录。公司采用Bangumi人物type=2的稳定ID，训练中出现一次也保留，不再只编码9家公司。缺少正式职务时才尝试旧版已留证据的公司名称代理，单独标记。

历史库固定在2025-06-03T21:02:51+00:00，早于所有当前预测时点，共4925部较早的TV／WEB作品。要求至少20个评分、开播满12周，并有正式动画制作公司记录。历史分数是该历史快照当时评分，不是今天的分数，也不冒充最终评分。

| split | origins | official_company_known | any_company_known | prior_history_known |
| --- | --- | --- | --- | --- |
| train | 308 | 218 | 267 | 213 |
| validation | 210 | 161 | 199 | 145 |
| test | 248 | 174 | 214 | 166 |

公司历史分布由其历史作品并集计算，合拍作品不重复计数，排除目标作品；小样本均分以10部伪样本向历史库总体均分收缩。全体历史作品与当前目标ID无交集。

## 评分结果

| model | origin | MAE | RMSE | CRPS | coverage90 | width90 |
| --- | --- | --- | --- | --- | --- | --- |
| Company_DDPM | 3 | 0.4416 | 0.6607 | 0.3471 | 0.6290 | 0.9263 |
| Company_DDPM | 4 | 0.3539 | 0.5106 | 0.2775 | 0.6398 | 0.8504 |
| Company_ID_ridge | 3 | 0.4014 | 0.6103 | nan | nan | nan |
| Company_ID_ridge | 4 | 0.3155 | 0.4397 | nan | nan | nan |
| Company_Transformer | 3 | 0.4187 | 0.6345 | nan | nan | nan |
| Company_Transformer | 4 | 0.3344 | 0.4724 | nan | nan | nan |
| Company_full_ridge | 3 | 0.4014 | 0.6131 | nan | nan | nan |
| Company_full_ridge | 4 | 0.3159 | 0.4428 | nan | nan | nan |
| Company_history_ridge | 3 | 0.4069 | 0.6043 | nan | nan | nan |
| Company_history_ridge | 4 | 0.3380 | 0.4647 | nan | nan | nan |
| Current_rating | 3 | 0.4121 | 0.6234 | nan | nan | nan |
| Current_rating | 4 | 0.3194 | 0.4454 | nan | nan | nan |
| Rating_DDPM | 3 | 0.3803 | 0.5687 | 0.2751 | 0.8280 | 1.2597 |
| Rating_DDPM | 4 | 0.3044 | 0.4173 | 0.2214 | 0.8602 | 1.1814 |
| Rating_Transformer | 3 | 0.3693 | 0.5739 | nan | nan | nan |
| Rating_Transformer | 4 | 0.2921 | 0.4059 | nan | nan | nan |
| Shared_rating_ARX_plus_source | 3 | 0.3924 | 0.5757 | nan | nan | nan |
| Shared_rating_ARX_plus_source | 4 | 0.3199 | 0.4304 | nan | nan | nan |

误差单位是评分点。神经模型为17、42、101三个种子的指标平均，参数／早停仅按验证组选择。ID回归仅加公司身份；history回归仅加7个公司历史统计；full回归及两个神经模型加入两类背景。

## 如何解释

paired_bootstrap.csv按作品计算与原对应模型的MAE差，负值才是改善；不能只挑一个观察周、种子或有利指标。概率预测同时评价CRPS、覆盖率和区间宽度。该测试组已经多次查看，本轮是探索性消融，仍需新季度验证。

公司关联及历史作品明细见company_evidence.csv与history_pool.csv；公司标签代理不等于正式制作职务。公司历史评分会混入题材、导演、预算及观众构成，不能解释为公司的因果质量。冻结历史库牺牲时效性以获得统一、早于所有分组的背景依据；新成立或缺少历史作品的公司仍可能缺失。

复现与DeepSeek来源见[实施说明](../../公司历史补齐实验说明.md)。

## 本轮解读

训练身份词表119个：96个官方Person ID与23个有历史名称证据的本地代理ID（负数）。公司身份／全部背景回归在第4周MAE略降，但第3周变差，配对区间均包含0；两个直接输入背景的神经模型在本测试组均变差。

![补齐公司历史后的直接输入比较](company_history_mae.png)

另测试了保留原权重的小幅残差修正，并加入无公司信息的校正对照，见[005实验](../005_company_fusion/README.md)。没有将后者的变化写回本轮成绩。训练恒定输入在本轮神经模型中屏蔽，避免未见公司标志启用未训练的随机权重；原有10维序列在训练中均有变化，不影响原模型。

47份来源清单及CRC／SHA校验方式见source_manifest.csv；11711条当前队列正式制作关联见official_company_credits.csv。完整归档仅第一份下载并验证整体SHA，其余以HTTP范围读取所需ZIP成员并验证成员CRC，不宣称验证了未下载的完整归档SHA。
