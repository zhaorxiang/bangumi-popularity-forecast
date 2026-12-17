# 背景信息消融：评分预测

同一383部作品、766个起点，目标仍为第12周平台评分。基准结果从002_rating的同哈希数据实验读取；背景模型使用同一配置、验证选择与三个种子重新训练。

| model | origin | MAE | RMSE | CRPS | coverage90 | width90 |
| --- | --- | --- | --- | --- | --- | --- |
| Background_DDPM | 3 | 0.4408 | 0.6399 | 0.3357 | 0.8790 | 1.9554 |
| Background_DDPM | 4 | 0.3596 | 0.4816 | 0.2716 | 0.9355 | 1.9166 |
| Background_Transformer | 3 | 0.4364 | 0.6571 | nan | nan | nan |
| Background_Transformer | 4 | 0.3714 | 0.5132 | nan | nan | nan |
| Background_ridge | 3 | 0.4322 | 0.6423 | nan | nan | nan |
| Background_ridge | 4 | 0.3632 | 0.4966 | nan | nan | nan |
| Current_rating | 3 | 0.4121 | 0.6234 | nan | nan | nan |
| Current_rating | 4 | 0.3194 | 0.4454 | nan | nan | nan |
| Rating_DDPM | 3 | 0.3803 | 0.5687 | 0.2751 | 0.8280 | 1.2597 |
| Rating_DDPM | 4 | 0.3044 | 0.4173 | 0.2214 | 0.8602 | 1.1814 |
| Rating_Transformer | 3 | 0.3693 | 0.5739 | nan | nan | nan |
| Rating_Transformer | 4 | 0.2921 | 0.4059 | nan | nan | nan |
| Shared_rating_ARX_plus_source | 3 | 0.3924 | 0.5757 | nan | nan | nan |
| Shared_rating_ARX_plus_source | 4 | 0.3199 | 0.4304 | nan | nan | nan |

公司身份只由训练组建立出现至少3部作品的词表，其余标为未见公司；导演当前仅使用是否记录的标志，不声称学习具体导演能力。历史风评是同公司已开播满12周、评分人数≥20的已收集作品在起点前的评分均值，排除目标作品；并非全站公司履历。每个贡献作品和快照保存在WSL的evidence.jsonl。输入字段缺失不让AI猜测补齐。

公司别名由DeepSeek Harness在F盘工作区辅助整理并留存调用证据；实际接受的映射见data_audit。文本风评尚未作为模型输入，未核实时间版本的当前评论继续排除。

MAE差及作品配对区间见paired_bootstrap.csv；负值代表背景版改善。概率误差、区间覆盖及宽度同时报告。当前同一测试组此前已查看，此为探索性消融，不能以此宣布背景信息普遍有效。

## 诊断消融：去掉稀疏公司历史口碑

首次完整背景实验完成后，发现历史口碑在训练组仅4个起点可用，故增加诊断性岭回归，删除历史作品数、均分及对应缺失标志，保留公司身份和资料记录标志。此消融在看到首轮结果后提出，不是预注册验证。

| 观察周 | 仅公司身份回归MAE | RMSE |
| --- | --- | --- |
| 3 | 0.3892 | 0.5855 |
| 4 | 0.3171 | 0.4342 |

其相对原加原作类型回归的改善很小，配对区间见CSV，不能宣称显著提升。完整背景版Transformer和DDPM在本测试组均变差，不推荐以本版替代原评分模型。DDPM覆盖变高同时区间变宽、CRPS变差，不以覆盖率单项宣布改进。

背景采集、标注与复现见[实施说明](../../背景信息实验说明.md)。完整数据按起点的证据见background_evidence.csv；公司标签代理不能作为正式制作职务证明。

![背景信息消融的评分误差](background_mae.png)
