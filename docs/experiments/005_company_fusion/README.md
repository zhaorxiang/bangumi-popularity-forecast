# 保留原模型的公司背景修正实验

本轮在004直接加入公司特征的结果后提出，属于探索性改进；使用同一383部作品、766个起点和17／42／101三个种子。

## 做法和控制变量

冻结002原Transformer和DDPM权重，让小型岭回归学习训练组的预测残差，分别使用：control原有评分／辅助特征；history再加7个公司历史统计；full再加公司身份。control不使用公司信息，是判断收益是否来自公司背景所必需的对照。

正则强度为0.1、1、10、100、1000，修正权重为0、0.25、0.5、1。Transformer以验证MAE选择；DDPM以验证CRPS选择。包含0以允许验证结果拒绝修正。测试不参与选择。DDPM只平移原有评分样本并裁剪至1—10分，不重新生成原测试样本。

残差来自原网络对训练集的样本内预测，并非交叉拟合，仍可能有过拟合偏差。所有方案和种子一并报告，不挑选测试最好的权重。

## 结果

| model | origin | MAE | RMSE | CRPS | coverage90 | width90 |
| --- | --- | --- | --- | --- | --- | --- |
| Rating_DDPM | 3 | 0.3803 | 0.5687 | 0.2751 | 0.8280 | 1.2597 |
| Rating_DDPM | 4 | 0.3044 | 0.4173 | 0.2214 | 0.8602 | 1.1814 |
| Rating_Transformer | 3 | 0.3693 | 0.5739 | nan | nan | nan |
| Rating_Transformer | 4 | 0.2921 | 0.4059 | nan | nan | nan |
| Fusion_DDPM_control | 3 | 0.3768 | 0.5631 | 0.2734 | 0.8333 | 1.2574 |
| Fusion_DDPM_control | 4 | 0.2998 | 0.4074 | 0.2185 | 0.8602 | 1.1804 |
| Fusion_DDPM_full | 3 | 0.3858 | 0.5712 | 0.2789 | 0.8172 | 1.2577 |
| Fusion_DDPM_full | 4 | 0.3015 | 0.4122 | 0.2203 | 0.8522 | 1.1799 |
| Fusion_DDPM_history | 3 | 0.3850 | 0.5769 | 0.2810 | 0.8091 | 1.2576 |
| Fusion_DDPM_history | 4 | 0.3084 | 0.4226 | 0.2264 | 0.8387 | 1.1808 |
| Fusion_Transformer_control | 3 | 0.3694 | 0.5594 | nan | nan | nan |
| Fusion_Transformer_control | 4 | 0.2958 | 0.4026 | nan | nan | nan |
| Fusion_Transformer_full | 3 | 0.3766 | 0.5737 | nan | nan | nan |
| Fusion_Transformer_full | 4 | 0.2988 | 0.4062 | nan | nan | nan |
| Fusion_Transformer_history | 3 | 0.3726 | 0.5712 | nan | nan | nan |
| Fusion_Transformer_history | 4 | 0.2980 | 0.4131 | nan | nan | nan |

![残差修正的评分预测比较](fusion_mae.png)

第4周DDPM的full版本MAE为0.3015，原版0.3044，但不加公司信息的control为0.2998；不能把相对原版的微小改善归功于公司信息。Transformer原版第4周MAE为0.2921，仍低于所有本轮修正版。两个观察周的配对区间与CRPS、覆盖和宽度须一并查看。

公司背景在这一已查看测试组上的增量价值尚无稳定证据。它可能已反映在早期评分中，也可能仍受背景噪声、样本数量及模型结构影响；本实验不能区分这些原因，更不能证明公司不影响制作质量。

## 可复查内容

seed_metrics.csv、predictions.csv、paired_bootstrap.csv、settings.json和audit.json包含逐种子结果、逐条预测、配对比较、验证选择与核验。原权重哈希记录在settings.json；工作区与数据来源见[补齐说明](../../公司历史补齐实验说明.md)，直接输入对照见[004实验](../004_company_history/README.md)。
