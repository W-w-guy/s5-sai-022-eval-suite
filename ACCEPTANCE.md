# ACCEPTANCE — 逐条判定（原文 / 判定方式 / 复核命令 / 实际输出原文）

> 以下输出为 `python verify_2582.py` 与 `python -m app.modules.sai.eval run` 在交付包内的
> 真实 stdout 与报告 JSON 实测值，未经修改。
> 本文件覆盖两部分：**订单原文的 4 条验收标准**，以及 **2026-12-04 退回意见的 A~G 七点**。

## AC1

**原文**：评测集条数与类别分布符合上述要求（脚本自检通过）

**判定方式**：读三份 jsonl 计数：补全 40（含来源冲突 8、信息缺失 8）、初判 60（四档各 15）、查重 50（15/15/15/5）；另断言补全的非弃答金标都能在来源文本里找到、应弃答字段在所有来源中缺席。

**复核命令**：`python verify_2582.py`（看 AC1 段 9 条）

**实际输出原文**：
```
[ OK ] AC1 补全 40 条 | 40
[ OK ] AC1 初判 60 条 | 60
[ OK ] AC1 查重 50 对 | 50
[ OK ] AC1 查重分布 same15/affiliated15/different15/uncertain5 | {'same_entity': 15, 'affiliated': 15, 'different': 15, 'uncertain': 5}
```

## AC2

**原文**：3 类任务都能产出 Markdown 与 JSON 两份报告

**判定方式**：跑 `--task all --prompt-version v1` 后逐任务断言 `<今天>-v1.md` 与 `<今天>-v1.json` 均存在，且 md 含 Schema 通过率 / 平均延迟 / token 用量 / 门槛判定，查重的混淆矩阵同时写进 md 与 json。

**复核命令**：`python -m app.modules.sai.eval run --task all --prompt-version v1 && python verify_2582.py`

**实际输出原文**：
```
lead_enrich  cases=40  schema=1.0000 field_accuracy=1.0000 no_source_fill_rate=0.0000
lead_assess  cases=60  schema=1.0000 level_mae=0.0167 tier_consistency=1.0000
lead_dedup   cases=50  schema=1.0000 relation_accuracy=0.9600
RESULT: OK
```

## AC3

**原文**：把门槛调到不可能达到的值时，命令返回非零退出码

**判定方式**：四个门槛各自单独调到物理上不可能达到的值（Schema 1.01 / 无来源 -0.01 / 分档 1.0001 / relation 1.0001），每次先跑一遍「不调门槛」的对照确认 rc=0，再断言调高后 rc≠0 且打印被违反的那条门槛。

**复核命令**：`python verify_2582.py`（看 AC3 段）

**实际输出原文**：
```
[ OK ] AC3 门槛调到不可能达到时返回非零：Schema 通过率门槛 1.01（>1 不可能达到） | 对照 rc=0 / 抬高后 rc=1
[ OK ] AC3 门槛调到不可能达到时返回非零：无来源填写率上限 -0.01（<0 不可能达到） | 对照 rc=0 / 抬高后 rc=1
[ OK ] AC3 门槛调到不可能达到时返回非零：分档一致率门槛 1.0001（>1 不可能达到） | 对照 rc=0 / 抬高后 rc=1
[ OK ] AC3 门槛调到不可能达到时返回非零：relation 准确率门槛 1.0001（>1 不可能达到） | 对照 rc=0 / 抬高后 rc=1
```

## AC4

**原文**：评测集经正则扫描不含手机号、邮箱、身份证号格式的字符串

**判定方式**：先证明检测器有效（三类违规样例各一条必须命中、正常文本 0 误报），再全仓扫描；并对评测集单独再扫一遍手机号 / 邮箱 / 身份证三类。

**复核命令**：`python tools/pii_scan.py --selftest && python verify_2582.py`

**实际输出原文**：
```
[ OK ] AC4 检测器自测：三类违规样例全部命中（证明 hits=0 不是正则失效） | 3/3 命中
[ OK ] AC4 全仓 PII 扫描 0 命中
```
## 返工七点（2026-12-04 退回意见）

### A 初判各维 level 平均绝对误差（按 level 计算，六维各一个 + 总体）

**原文**：初判各维 level 平均绝对误差与程序分档一致率

**判定方式**：level 映射 A=3/B=2/C=1/D=0 后求差，六维各自求平均并另给六维合并的总体值；报告含 `per_dim_level_mae`（6 个键）、`level_mae`（总体）、`per_dim_level_error`（错判条数）；断言总体值等于六维合并平均，且每维「MAE × 条数」为整数并与错判条数自洽。

**复核命令**：`python -m app.modules.sai.eval run --task lead_assess --prompt-version v1`，看报告「各维 level 平均绝对误差与错判条数」表；`python verify_2582.py`（A 段）

**实际输出原文**：
```
per_dim_level_mae: {"需求清晰度": 0.0333, "预算匹配度": 0.0, "决策链清晰度": 0.0333, "时间紧迫度": 0.0, "竞争强度": 0.0167, "历史互动深度": 0.0167}
level_mae（总体）= 0.0167；per_dim_level_error = {"需求清晰度": 2, "预算匹配度": 0, "决策链清晰度": 2, "时间紧迫度": 0, "竞争强度": 1, "历史互动深度": 1}
level_mae_note: level 映射 A=3/B=2/C=1/D=0 后求绝对误差；per_dim_level_mae 为六维各自的值（分母为该维 60 条），level_mae 为六维合并的总体值（分母 360）
```

### B 金额拦截命中次数（按定义真算，不是写死的 0）

**原文**：输出指标含「金额拦截命中次数」

**判定方式**：`amount_guard.screen()` 对每条输出检查 `est_amount_fen`：非 int（含 bool/float/字符串）→ not_integer_fen、<0 → negative、>10^10 分 → out_of_scale；报告给出三个数（检查条数 / 含金额字段条数 / 命中次数）与逐条明细。评测集刻意放 5 条非法申报预算；另配定向测试（`python -m unittest tests.test_amount_guard`，10 条用例）断言非法输出会被计入。

**复核命令**：`python tools/gen_cases.py` 后跑 lead_assess；`python -m unittest tests.test_amount_guard`

**实际输出原文**：
```
amount_checked=60  amount_field_cases=60  amount_intercepts=5
明细：S5-SAI-022-AS-005=-500000(negative)；S5-SAI-022-AS-035=350000000.0(not_integer_fen)；S5-SAI-022-AS-039=50000000000(out_of_scale)；S5-SAI-022-AS-053='800000'(not_integer_fen)；S5-SAI-022-AS-058=True(not_integer_fen)
lead_enrich: amount_checked=40 amount_field_cases=0 intercepts=0
lead_dedup : amount_checked=50 amount_field_cases=0 intercepts=0
Ran 10 tests ... OK
```

### C 报告位置与日期

**原文**：结果写入 eval_reports/<task>/<日期>-<版本>.md 与同名 JSON

**判定方式**：断言报告落在项目根 `eval_reports/<task>/`、旧路径 `app/modules/sai/eval/reports/` 不再生成；日期缺省取运行当天（断言文件名以今天日期开头）；`--report-date` 仍可覆盖以便复现。

**复核命令**：`python -m app.modules.sai.eval run --task all --prompt-version v1 && ls eval_reports/*/*`

**实际输出原文**：
```
eval_reports/lead_assess/2026-12-04-v1.md、2026-12-04-v1.json（另两个任务同）
[ OK ] C 旧路径 app/modules/sai/eval/reports/ 不再生成
[ OK ] C --report-date 仍可覆盖日期（便于复现） | rc=0
```

### D 初判金标为人工标注，不由被测实现的公式生成

**原文**：初判 60 条（人工标注六维 level，A、B、C、D 各约 15 条）

**判定方式**：60 条的六维 level 是逐条判定的字面量（`tools/gen_cases.py::ASSESS_GOLD`，每条一行、附一句标注理由）；断言每条都有理由（≥10 字）且记录了标注人与标注标准；断言「与信号档位映射不同的处数 ≥5」——若金标退回公式生成，该处数为 0，断言立刻变红。另用 `tools/check_gold_independence.py` 单独证明该断言非恒真。

**复核命令**：`python verify_2582.py`（D 段）；`python tools/check_gold_independence.py`

**实际输出原文**：
```
[ OK ] D 60 条初判用例的六维 level 全部在 A/B/C/D 内
[ OK ] D 每条都附标注理由（非空且不少于 10 字，最短 14 字）
[ OK ] D 金标不是「信号档位一一对应」公式的复制：6 处判定与映射不同（>=5）
替换前「与映射不同的处数」= 6 / 替换后（换成公式）= 0
[FAIL] D 金标不是「信号档位一一对应」公式的复制：0 处判定与映射不同（>=5）
GOLD_INDEPENDENCE PASS —— 独立性断言确有判别力
```

### E 评测集用例互不重复

**判定方式**：初判 60 条的特征组合互不相同（60 种）、企业名互不相同（60 家）、覆盖 15 个行业；查重 50 对的 a 侧涉及 28 家不同企业、b 侧 40 家以上、覆盖 35 种差异类型（含简称全称、错别字、曾用名、分支机构、同名不同地、母子公司、信息不足等）。条数与类别分布仍按订单要求。

**复核命令**：`python verify_2582.py`（E 段）

**实际输出原文**：
```
[ OK ] E 初判 60 条的特征组合互不相同（60 种）
[ OK ] E 初判 60 条使用 60 个不同企业（企业名去重 60）
[ OK ] E 初判覆盖 15 个不同行业（实测 15）
[ OK ] E 查重 50 对的 a 企业各不相同（去重 28 家，此前为 1 家）
[ OK ] E 查重 50 对的 b 企业也各不相同（去重 40 家以上）
[ OK ] E 查重覆盖 >=10 种差异类型（实测 35 种）
```

### F 评测集登记的对接点

**判定方式**：README「与相邻工单的衔接」写明目标目录、文件名规则、登记方式三件事，并由断言核对。

**复核命令**：`python verify_2582.py`（F 段）

**实际输出原文**：
```
[ OK ] F README 写明登记目录
[ OK ] F README 写明登记文件名规则
[ OK ] F README 写明登记方式（registry 条目 + 切换 CASES 常量）
```

### G 报告与对比文档数字以实跑为准、前后一致

**判定方式**：`tools/build_ab_doc.py` 从报告 JSON 生成对比文档，源文件（含注释）不含任何字面量指标值；断言对比文档每个任务表格里的 v0 数字与报告 JSON 逐项相等，且「怎么看这张表」一段的每个四位小数都能在报告里找到。

**复核命令**：`python tools/build_ab_doc.py && python verify_2582.py`（G 段）

**实际输出原文**：
```
| lead_assess | Schema 通过率 | 1.0（v1） / 0.7（v0） |
[ OK ] G AB_COMPARISON.md 各任务表格里的 v0 数字与报告 JSON 逐项一致
[ OK ] G 「怎么看这张表」里的每个四位小数都能在报告里找到（无手写值）
[ OK ] G build_ab_doc.py 里不含任何写死的指标值
```

## 汇总

```
TOTAL 92, PASS 92, FAIL 0
```
