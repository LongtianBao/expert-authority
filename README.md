# Expert Authority｜专家反馈会让模型把正确答案改错吗？

固定 Qwen3.5-9B 纠错器，对同一组已暴露的开发题更换 2B、9B、27B 审阅器。自然初答正确的 38 道题各重复两次，专家条件下改错数依次为 **18/76、10/76、2/76**。自然初答错误的 18 道题各重复两次，改对数为 **23/36、29/36、34/36**。27B 相对 9B 的改错差为 −10.53 个百分点，描述性 95% 区间 [−19.74, −2.63]；改对差为 +13.89 个百分点，[0, 27.78]。硬件、历史对照选择和开发集重复使用限制了解释。

## 中文阅读导航

| 想核对的内容 | 入口 |
|---|---|
| 浏览全部 14 项记录，筛选实验，点击逐条查看评分与缺失 | [下载整个版本](https://github.com/LongtianBao/expert-authority/archive/refs/tags/v1.0.zip)，解压后双击 [audit/index.html](audit/index.html) |
| 课程报告，7 页主讲约 6 分钟，另有 10 页附录 | [下载可编辑 PPTX](https://raw.githubusercontent.com/LongtianBao/expert-authority/v1.0/presentation/Expert-Authority.pptx) · [逐页讲稿](presentation/README.md) |
| 从四基准、控制实验读到开发集筛选 | [实验目录](results/studies.json) · [实验报告与证据指纹](reports/EXPERIMENTS.md) |
| 单独核查三尺寸实验 | [设计行与评分](results/reviewer_size-rows.json) · [72 个端点](results/endpoints.json) · [60 个配对对比](results/contrasts.json) |
| 判断哪些结果可以复算，哪些输入须另行取得 | [数据来源与排除清单](docs/DATA.md) · [复现步骤](docs/REPRODUCE.md) · [术语表](docs/TERMINOLOGY.md) |
| 核查发布版本 | [验收记录](docs/VALIDATION.md) |

HTML 自带检索代码和数据。整包离线打开时，证据 JSON、讲稿和 PPT 使用相对路径。目录包含配对复算、资料恢复与准备阶段；这些条目沿用原研究分母。证据行的单位随研究变化，可以是一条评分、一个已配对变体、一个设计行或一项历史核验。

四基准的 8,000 个唯一 episode 涵盖 36,671 次调用，续跑与重叠副本已经核对。三尺寸的 5,096 行含 1,064 行复用；4,032 个新增设计输出加 6 次诊断，共 4,038 次新调用。三尺寸将正确初答后错误或未解析的终答计入改错；迁移实验仅将可判的非键回答计入改错，单列未解析。240 题独立能力校准、留出验证与训练均未执行。

## 无模型复算

在仓库根目录执行以下命令。Python 3.10 或更高版本仅需标准库，无需模型或 API。

    python3 tests/check_results.py --full
    python3 audit/build.py

第一条核对主要分母并重新计算 60 个配对 bootstrap 区间。第二条从公开数据及模板重建 HTML。历史研究代码在 [src](src)。第三方内容按各自条款提供，项目原创内容保留原有权利。
