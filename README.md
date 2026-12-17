# 番剧平台评分预测

用开播后的前3或4周评分历史，预测首播后第12周的Bangumi平台评分，并估计评分区间、高评分概率与口碑下滑风险。

## 本分支：约八分之一作品留出测试

**最新004：容量与训练改进已完成。** [主要发现](docs/experiments/004_capacity_robustness/主要发现.md) · [完整成绩](docs/experiments/004_capacity_robustness/README.md) · [复现说明](docs/模型容量改进实验运行说明.md)。GTX1650完成96次拟合；三个不重叠季度共346部，验证选型的Transformer及其集成在两个观察时点的MAE均呈一致改善方向；半分命中率未跨所有季度稳定提高，DDPM也未在两个起点都获得稳健优势。模型大小、训练配方、概率校准和命中导向动作均保留对照，未合并main。

同样集成的原32维Transformer取得接近成绩，新组合尚未证明更准确；不能把对评分延续的收益全部归因于缩小模型。小模型参数从9057降至2497，效果与容量的解释见配对区间和学习曲线。

`experiment/rating-eighth-temporal-holdout`新增一次按时间留出48部作品的敏感性实验。训练154部、验证48部，另133部因标签尚未成熟而排除；配置和划分在拟合前冻结，GTX1650完成三个固定种子。结果与原评分专版分别保存，未合并main。

[实验成绩与边界](docs/experiments/003_eighth_holdout/README.md) · [复现说明](docs/八分之一留出测试运行说明.md)。Transformer的MAE略低，但对简单延续基线的配对区间跨零，且±0.5分命中率更低；这是已查看队列上的一次时间留出检查，不是八折交叉验证或新的未见测试。

**当前主任务是评分预测。** 默认数据构造、实验命令、模型目标与报告均已切换到评分；条件DDPM直接生成第12周评分的分布。收藏与关注规模仅作为可选辅助输入，不作为当前预测目标。

## 当前结果入口

- [评分专版实验报告](docs/experiments/002_rating/README.md)：评分MAE、RMSE、CRPS、区间覆盖及评分分类。
- [评分预测方案](docs/评分预测方案.md)：目标、时间对齐、输入与评价。
- [数据与模型说明](docs/数据与模型说明.md)：样本口径、实际模型及输出。
- [复现命令](docs/实验运行说明.md)。

## 数据与实际使用范围

849部候选中，715部具备完整12周基础数值记录，616部还同时具有第3／4／12周有效评分。评分专版固定时间段共使用**383部不同作品**，训练／验证／测试为**154／105／124部**；每部在第3、4周分别预测，共**766个预测起点**。

三个分组之间留出第12周标签成熟时间，作品ID不跨组。两个观察时点采用同一批作品。旧混合实验的446部、2676个关注增长起点，以及390部、773个评分起点，均不作为当前评分专版样本数。

“完整”不表示原作和评论等所有增强信息完整。当前评论及原作API数据缺少可靠的历史版本证据，未回填本版回测输入。评论情绪分析固定为gpt-6.1-sol、low，它是文本标注工具，不替代数值预测模型。

## 默认运行

在WSL工程根目录运行，依赖见requirements-experiments.txt：

    .venv-exp/bin/python scripts/build_experiment_data.py
    .venv-exp/bin/python scripts/check_experiments.py
    .venv-exp/bin/python scripts/run_experiments.py
    .venv-exp/bin/python scripts/audit_results.py
    .venv-exp/bin/python scripts/summarize_experiments.py

默认实验包含评分统计基线、评分Transformer与评分DDPM，使用GTX1650和三个固定种子。配置明确声明task=rating_forecast、target=platform_score_at_week12。数据位于data/rating_experiments，权重和逐条预测位于results/rating_experiment，公开报告位于docs/experiments/002_rating。

## 文件位置

代码与实验文件在WSL现有工程目录/home/hewenyi/projects/bangumi-popularity-forecast；该磁盘目录名是历史路径，代码不依赖它作为任务名称。公开仓库现名为[bangumi-rating-forecast](https://github.com/zhaorxiang/bangumi-rating-forecast)。已有原始资料位于/home/hewenyi/data_look/bangumi。新版PPT、14页主讲PDF、讲稿与模板参考已输出到F:/时间序列分析结课报告/bangumi_presentation；[汇报速记](docs/presentation/明日汇报速记.md)与[版式参考](docs/presentation/模板与版式参考.md)随当前实验分支保存。PPT为14页主讲、6页隐藏备份，编排8—10分钟。

## 历史归档

[旧热度／混合实验](docs/archive/heat_experiment_001/README.md)保留原始证据，明确标为历史；旧方案位于docs/archive，旧代码位于scripts/archive，旧配置位于configs/archive。它们不是默认任务，不把旧增长预测数字重新标成评分成绩。
