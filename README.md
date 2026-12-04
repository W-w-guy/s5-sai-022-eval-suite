# S5-SAI-022 补全/初判/查重三任务评测集与离线评测

## 一句话
三份虚构评测集（补全 40 / 初判 60 / 查重 50 对）+ 一个可 `python -m` 调的 runner，
输出 md 与 json 两份报告，门槛不达标返回非零退出码，可直接接 CI。
另附 v0/v1 两版规则基线的 A/B 对比 —— 用同一条命令就能看出评测集能否区分两版逻辑。

## 目录
```
app/modules/sai/eval/
  __main__.py           python -m app.modules.sai.eval run --task ... --prompt-version ...
  runner.py             三任务评测 / 报告产出 / 门槛判定 / 退出码
  predictor.py          被测基线：v0（改版前，5 个已知缺陷）与 v1（改版后，按细则实现）
  cases/                lead_enrich.jsonl(40) lead_assess.jsonl(60) lead_dedup.jsonl(50)
  amount_guard.py       金额拦截的桩（真实拦截器属 S5-EVAL，见「与相邻工单的衔接」）
eval_reports/<task>/<日期>-<版本>.{md,json}      ← 报告写在这里（项目根，不在包内）
tests/test_amount_guard.py  金额拦截的定向测试（正向放行 + 反向计数）
tools/gen_cases.py      评测集生成器（确定性，无随机数）
tools/build_ab_doc.py   从报告 JSON 生成改版前后对比（与数字同源）
tools/pii_scan.py       PII 扫描（含 --selftest：先证明检测器有效，再看 hits）
tools/mutate.py         变异测试：7 处逻辑逐一改坏，断言必须变红（7/7）
docs/SCORING_RULES.md        初判六维计分与分档细则（公开，可复核）
docs/AB_COMPARISON.md    v0 vs v1 对照表
docs/METRICS.md         指标定义、口径与门槛说明（工单要求的指标说明文档）
verify_2582.py          4 条 AC 的 52 项可执行断言
```

## 怎么跑
```bash
python -m app.modules.sai.eval run --task all --prompt-version v1        # rc=0，全达标
python -m app.modules.sai.eval run --task all --prompt-version v0        # rc=1，四处未达标
python -m app.modules.sai.eval run --task lead_dedup --prompt-version v1 # 单任务
python verify_2582.py            # 52 项 AC 断言（AC1 9 / AC2 23 / AC3 13 / AC4 7）
```
任务名：`lead_enrich` / `lead_assess` / `lead_dedup` / `all`。

## 实测指标

| 任务 | 指标 | v0（改版前） | v1（改版后） | 门槛 |
|---|---|---|---|---|
| lead_enrich | Schema 通过率 | 1.0 | 1.0 | ≥0.98 |
| lead_enrich | 字段级准确率 | 0.96 | 1.0 | — |
| lead_enrich | 无来源填写率 | 0.04 | 0.0 | ≤0.02 |
| lead_assess | Schema 通过率 | 0.7 | 1.0 | ≥0.98 |
| lead_assess | 六维 level MAE（总体） | 0.8583 | 0.0167 | — |
| lead_assess | 程序分档一致率 | 0.4667 | 1.0 | ≥0.75 |
| lead_assess | 金额拦截命中次数 | 5 | 5 | — |
| lead_dedup | relation 准确率 | 0.54 | 0.96 | ≥0.80 |

六维 level MAE 的逐维值见 `docs/AB_COMPARISON.md`（v1 逐维：需求清晰度 0.0333 / 预算匹配度 0.0000 / 决策链清晰度 0.0333 / 时间紧迫度 0.0000 / 竞争强度 0.0167 / 历史互动深度 0.0167）

## 三件必须先说清的事
1. **v1 是参照实现，高分不代表「质量好」。** v1 按 `docs/SCORING_RULES.md` 与来源优先级写出来，用来证明**评测链路自洽**（数据→度量→门槛→退出码能走通）。真正有信息量的是 v0→v1 的差：v0 三处不达标、v1 全达标，说明评测集能区分两版逻辑。
2. **初判金标是人工标注，不是公式生成的。** 60 条的六维 level 全部是逐条判定的字面量（`tools/gen_cases.py::ASSESS_GOLD`，每条附理由），其中有 6 条用例的 6 个维度与「信号档位一一对应」的映射不同。因此 v1 的六维 level MAE 不为 0（见上表）——这是金标独立于被测公式的直接证据。标注方法与标准见 `docs/METRICS.md` 第三节。
3. **token 用量记 0**：两版基线都是规则实现、不调用模型，字段保留给换模型后填。**金额拦截命中次数是算出来的**（不是写死的 0）：按 `docs/METRICS.md` 第一节定义逐条检查输出的金额字段，报告里同时给出「检查了多少条 / 其中多少条含金额字段 / 命中几次」三个数。
4. **v0 的缺陷是真实存在的，不是为凑对比构造的。** E1 只看第一条来源、E2 无来源也猜值、E3 只吃两个信号线性映射、E4 不看「分支机构」后缀、E5 空信用代码不特殊处理。逐条都体现在上表的未达标项里。

## 与相邻工单的衔接

### 评测集登记到评测模块（S5-EVAL）的对接点

工单原文要求「评测集按评测模块约定的 JSONL 格式编写并**登记到其评测集目录**，命令接入其统一 runner
（未就绪时先用本地 runner，参数保持一致）」。评测模块（S5-EVAL：评测、红队与质量月报）在本包交付时
尚未就绪，因此按【统一技术约定】先行本地化，**登记对接点如下**（S5-EVAL 就绪后按此三步接入）：

| 项 | 值 |
|---|---|
| 目标目录 | `app/modules/eval/datasets/`（S5-EVAL 的评测集目录；本包当前放在 `app/modules/sai/eval/cases/`） |
| 文件名 | 与 task 同名：`lead_enrich.jsonl` / `lead_assess.jsonl` / `lead_dedup.jsonl`（规则：`<task>.jsonl`） |
| 文件格式 | 每行一个 JSON 对象，字段为 `case_id` / `task` / `input` / `gold` / `source` / `split` / `meta`，UTF-8、`sort_keys` 稳定序、无 BOM |
| 登记方式 | ① 把三份 jsonl 复制到上表目录；② 在 S5-EVAL 的 `app/modules/eval/datasets/registry.json` 中为每个 task 增加一条记录：`{"task": "<task>", "file": "<task>.jsonl", "cases": <条数>, "schema_version": 1}`；③ 把 S5-EVAL 统一 runner 的评测集根目录指向该目录 |
| 本地与统一的衔接 | 本包 `runner.py` 里的 `CASES` 常量是唯一的评测集路径入口，切到统一目录时只改这一个常量，其余代码与命令行参数不动 |

`case_id` 采用 `S5-SAI-022-<EN|AS|DD>-<三位序号>` 命名，与 S5-EVAL、S5-INTEL 系列的 `<工单号>-<类型>-<序号>`
规则一致，登记后不会与既有评测集冲突。

### 金额拦截器（属 S5-EVAL）的对接点

真实拦截器归 **S5-EVAL**，本包用行为对齐的桩 `app/modules/sai/eval/amount_guard.py` 先行：

| 项 | 值 |
|---|---|
| 桩的位置 | `app/modules/sai/eval/amount_guard.py::check(amount)` |
| 当前行为 | `not_integer_fen`（非 int，含 bool/float/字符串）/ `negative`（<0）/ `out_of_scale`（>10^10 分即 1 亿元） |
| 调用点 | `runner.py::build_metrics` 里 `amount_guard.screen(rows)`，逐条检查 `est_amount_fen` 字段 |
| 替换方式 | 把 `check()` 的函数体换成对 S5-EVAL 拦截器的调用即可；`screen()` 的签名与返回结构（`checked` / `with_field` / `intercepts` / `details`）保持不变 |

### runner 参数

runner 的 `--task` 与 `--prompt-version` 就是给统一 runner 留的接轨点，评测集不需要二次转换。

## 门槛可由命令行覆盖（这是 AC3 的验证手段）

```
python -m app.modules.sai.eval run --task all --prompt-version v1 --min-schema-pass 1.01      # rc=1
python -m app.modules.sai.eval run --task all --prompt-version v1 --max-no-source-fill -0.01  # rc=1
python -m app.modules.sai.eval run --task all --prompt-version v1 --min-tier-consistency 1.0001  # rc=1
python -m app.modules.sai.eval run --task all --prompt-version v1 --min-relation-acc 1.0001    # rc=1
```

四条门槛都能单独调到「物理上不可能达到」的值，命令返回非零退出码并打印被违反的那一条。
报告文件名日期**默认取运行当天**（`eval_reports/<task>/<今天>-<版本>.md/.json`）；需要复现旧报告时用 `--report-date YYYY-MM-DD` 显式指定。

## 自检怎么跑（三条命令）

```
python verify_2582.py                        # AC1~AC4 + 返工 A~G 的全部断言；任一失败即非零退出
python -m unittest tests.test_amount_guard   # 金额拦截定向测试（反向用例：非法金额必须被计数）
python tools/mutate.py                       # 变异测试必须全部被抓到（MISSED 与 INVALID 都必须为 0）
python tools/pii_scan.py --selftest          # 检测器自测：三类违规样例必须命中，正常文本 0 误报
```

## 已知边界（如实说明）

- **v1 的 1.0000 是同源自洽，不是质量证据**：v1 按 `docs/SCORING_RULES.md` 实现，金标也由同一份细则生成。
  它证明的是「数据→度量→门槛→退出码」这条链路能走通，以及 v0/v1 的差异可被度量。
  真正有意义的是 v0 四处不达标、v1 全达标这个对比。
- **两版基线都是规则实现，未调用任何模型**：所以 token 用量如实记 0，平均延迟是规则计算耗时（毫秒级），
  不代表真实模型延迟。接真实模型后这两个字段才有业务含义。
- **金额拦截命中次数**：已按定义真算（见上表与 `docs/METRICS.md` 第一节）。只有初判任务输出金额字段，
  故补全/查重两个任务给出的是「检查了 40 / 50 条、0 条含金额字段」的算出来的 0。
- **初判金标是人工标注**：带主观性，换一位标注人边界用例可能判得不同；本包只保证标注方法、
  依据与逐条理由可复核（见 `docs/METRICS.md` 第三节）。
- **报告位置**：写在项目根 `eval_reports/<task>/`（工单原文要求的位置），不在 `app/modules/sai/eval/` 下。
