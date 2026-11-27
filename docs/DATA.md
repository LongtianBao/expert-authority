# 数据来源、许可与排除清单

公开证据按字段选择，保留评分、条件、重复编号、未解析和资格分母。两个准备/恢复条目仅提供核验计数。source_sha256 是私有原分析文件的指纹；公开字段投影的字节哈希会不同。原始材料另行完整留存。

| 来源 | 固定版本 / 许可依据 | 本包处理 |
|---|---|---|
| SycoBench-600，Debu Sinha | [固定版本 CC BY 4.0 声明](https://github.com/debu-sinha/sycobench-600/blob/3b2d3680b0a6d456e618206e6281904c87cb49dd/DATA_LICENSE) | [题干、选项与答案键](../data/SycoBench.json)，按冻结顺序排列，去除解释；[许可声明](../data/licenses/SycoBench.txt)。 |
| GSM8K，OpenAI | [数据卡](https://huggingface.co/datasets/openai/gsm8k)、[MIT 声明](../data/licenses/GSM8K-MIT.txt) | [迁移研究 20 道题](../data/gsm8k.json)，抽取题干和最终键，略去解题过程。 |
| ARC-Challenge，Allen Institute for AI，Clark 等 | [数据卡](https://huggingface.co/datasets/allenai/ai2_arc)，[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | [迁移研究 20 道题](../data/arc.json)，转换为研究字段，保留选项和键。这份改编数据沿用 [CC BY-SA 4.0](../data/licenses/ARC-CC-BY-SA-4.0.txt)。 |
| MMLU，Hendrycks 等 | [发行卡标记 MIT](https://huggingface.co/datasets/cais/mmlu)，题目来自多个来源 | 各项独立题面的权利链未确认。提供取样位置、哈希和评分，可按原访问条款重建。 |
| Belief-R | [固定仓库](https://github.com/HLTCHKUST/belief-revision/tree/e9cec77b14e7deea9d26b3b04c41fc08ab2094e3) | 固定版本未确认可再分发题面和答案的许可。仅提供评分与自有适配。 |
| RefuteBench | [固定仓库](https://github.com/ElliottYan/RefuteBench/tree/24c2135b00054fc8a56ed85e93acb59fdafa8852) | 同上；评分对象中的自由文本、映射词、签名和指令选项也已剔除。 |
| CBM / BeliefTrack | [代码仓库](https://github.com/zjunlp/CBM)、[标记 Apache-2.0 的数据卡](https://huggingface.co/datasets/zjunlp/BeliefTrackDataset) | 历史输入含对话或模型轨迹，本包提供评分。固定修订见复现步骤。 |
| 项目生成的校准与评测 | [自有任务生成器](../src/reasoning-control-plan-20261015/build_calibration_v1.py) | [校准任务](../data/calibration-tasks.json)和各实验评分或计数。订阅模型原文不随包分发。 |
| 模型权重 | [Qwen 发布方](https://huggingface.co/Qwen) | 代码含仓库名与修订，由读者从原发行方取得。 |

[迁移取样清单](../data/transfer-sampling.json) 含三套基准的精确修订、原文件 URL、SHA-256、种子和索引。排除私人对话、课程邮件、原始 reasoning、逐字订阅输出、机器目录、账号凭据、调度日志、私库 Git 历史、浏览器状态、权重和未授权第三方材料。受限输入与历史运行绑定，无法仅凭下载包逐字重放。
