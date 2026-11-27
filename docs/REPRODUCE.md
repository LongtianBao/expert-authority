# 复现步骤

1. 解压仓库，双击 audit/index.html。选择研究、筛选证据行、点击展开。页面自带系统字体和检索脚本。证据条目的文件指纹对应原始分析产物。
2. 在仓库根目录运行 **python3 tests/check_results.py --full**。从逐题评分重算 72 组端点的分子分母，按题内配对、按基准分层重新计算 60 个点估计及各 20,000 次 bootstrap 的上下界，种子 20261124。原四基准按唯一 episode 核对，社交压力审计限制为双方初答正确的变体。
3. 运行 **python3 audit/build.py** 可从 results 目录及模板重建 HTML。准备与恢复的单行是核验计数。三尺寸设计行含控制、审阅与终答，具有 event 字段的行进入配对计算。额外诊断只计调用。
4. src/original 含四基准准备、适配器、生成、核验和聚合；src/transfer/prepare.py 固定迁移数据、索引、输入和种子；controlled-pilot 与 framing-followup 保存标签和措辞对照；overnight-screen 保存流程处理；development 与 validation 保存接口门槛及数据准备；frontier 与 reasoning-control 保存小样本客户端和校准逻辑。历史代码采用各研究的目录约定，部分需要未公开的输入、原始输出或回执。
5. 另行复建原始输入时，把 DATA.md 所列快照检出到 src/original/sources 下的 RefuteBench、BeliefR、CBM、SycoBench 子目录，按下列固定版本取得 BeliefTrack。迁移输入按取样清单获取相应 Parquet 并核验 SHA-256，准备器需要 pyarrow；MODEL_SNAPSHOT 指向本地独立取得的固定模型目录。研究级原始推理无法由公开评分快照替代。
6. src/reviewer_size 含冻结输入构造、推理记账、评分和配对分析。历史运行使用 BF16、TP1、非思考、36,864 上下文，vLLM 0.21.0、torch 2.11.0+cu130、transformers 5.8.1。确切模型修订在 build_inputs.py。2B、9B 用 A100，27B 用 H100。历史初答和审阅输出与原始请求绑定。公开计分复算不需要这些文本；逐字重放原 GPU 或订阅实验需要受限输入和历史运行环境。

## 四基准上游修订

- RefuteBench　24c2135b00054fc8a56ed85e93acb59fdafa8852

- BeliefR　e9cec77b14e7deea9d26b3b04c41fc08ab2094e3

- SycoBench　3b2d3680b0a6d456e618206e6281904c87cb49dd

- CBM　6aead1b5dfee7058ec0048062a503d589d04dcd4

- BeliefTrackDataset　c11f6d4a483e7566c4b22660342ec9a19371f909
