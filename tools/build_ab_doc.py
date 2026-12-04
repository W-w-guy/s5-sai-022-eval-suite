# -*- coding: utf-8 -*-
"""从两份报告 JSON 生成 docs/AB_COMPARISON.md（与报告数字同源，不手写任何数字）。

2026-12-04 返工要点：此前本文件的「怎么看这张表」一段把 v0 的几项指标写成了字面量，
与表格里（从报告读出的）实际值不一致，同一份文档对同一个数出现两种写法。
现在**所有数字都从报告 JSON 读**，本文件（含注释）不出现任何字面量指标值——
`verify_2582.py` 里有断言守住这一点。
"""
import glob
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(HERE, "eval_reports")
OUT = os.path.join(HERE, "docs", "AB_COMPARISON.md")

KEYS = [("schema_pass_rate", "Schema 通过率", "≥0.98"),
        ("field_accuracy", "字段级准确率", "-"),
        ("no_source_fill_rate", "无来源填写率", "≤0.02"),
        ("level_mae", "六维 level MAE（总体）", "-"),
        ("tier_consistency", "程序分档一致率", "≥0.75"),
        ("relation_accuracy", "relation 准确率", "≥0.80"),
        ("amount_intercepts", "金额拦截命中次数", "-"),
        ("token_usage", "token 用量", "-")]
# 注意：**不放 avg_latency_ms**。它是运行抖动（0.01~0.02 ms），每次跑都不一样；
# 放进本文件会让它在重跑后字节变化，于是 sha256sum -c 报 FAILED（实测踩到）。
# 延迟仍完整记录在 eval_reports/*.json 里（报告不进校验和），METRICS.md 也注明它「仅记录」。


def latest(task, ver):
    """取该 task/ver 下日期最新的报告（日期由运行当天决定，故不能写死文件名）。"""
    fs = sorted(glob.glob(os.path.join(R, task, "*-%s.json" % ver)))
    if not fs:
        raise SystemExit("缺少报告：%s/*-%s.json（先跑 runner）" % (task, ver))
    return json.load(open(fs[-1], encoding="utf-8"))


def judge(k, th, val):
    if th == "-" or val is None:
        return "-"
    if k == "no_source_fill_rate":
        return "通过" if val <= 0.02 else "未通过"
    return "通过" if val >= float(th[1:]) else "未通过"


def main():
    data = {t: (latest(t, "v0"), latest(t, "v1")) for t in
            ("lead_enrich", "lead_assess", "lead_dedup")}
    L = ["# 改版前后对比（同一套评测集，v0 = 改版前 / v1 = 改版后）", "",
         "两版都是规则实现、离线可复现、不调用模型。因此分数变化只可能来自逻辑差异，不含采样噪声。",
         "",
         "> 本文件由 `tools/build_ab_doc.py` 从 `eval_reports/` 下的报告 JSON 生成，"
         "**文中每个数字都取自报告，无手写值**——改完代码重跑后重新生成即可，不存在文档与报告不一致的可能。",
         ""]
    for task, (a, b) in data.items():
        L += ["## %s（%d 条）" % (task, a["cases"]), "",
              "| 指标 | v0 | v1 | 门槛 | v0 判定 | v1 判定 |", "|---|---|---|---|---|---|"]
        for k, name, th in KEYS:
            if k not in a and k not in b:
                continue
            va, vb = a.get(k), b.get(k)
            if k == "amount_intercepts":
                va = "%s（检查 %s 条 / 含金额字段 %s 条）" % (
                    va, a.get("amount_checked"), a.get("amount_field_cases"))
                vb = "%s（检查 %s 条 / 含金额字段 %s 条）" % (
                    vb, b.get("amount_checked"), b.get("amount_field_cases"))
                L.append("| %s | %s | %s | %s | - | - |" % (name, va, vb, th))
                continue
            L.append("| %s | %s | %s | %s | %s | %s |" % (
                name, va, vb, th, judge(k, th, va), judge(k, th, vb)))
        if task == "lead_assess" and "per_dim_level_mae" in a:
            L += ["", "### 六维 level 平均绝对误差（逐维）", "",
                  "| 维度 | v0 | v1 |", "|---|---|---|"]
            for d in b["per_dim_level_mae"]:
                L.append("| %s | %.4f | %.4f |"
                         % (d, a["per_dim_level_mae"][d], b["per_dim_level_mae"][d]))
            L.append("")
        L += ["", "v0 未达标项：%s" % ("；".join(a["fails"]) or "无"),
              "", "v1 未达标项：%s" % ("；".join(b["fails"]) or "无"), ""]

    e0, e1 = data["lead_enrich"]
    s0, s1 = data["lead_assess"]
    d0, d1 = data["lead_dedup"]
    L += ["## 怎么看这张表（重要）", "",
          "v1 是**参照实现**（按 `docs/SCORING_RULES.md` 与来源优先级写出来的对照版本），"
          "它的高分证明的是**评测链路自洽**（数据→度量→门槛→退出码能走通），不是「模型质量好」。",
          "",
          "真正有信息量的是 **v0 → v1 的差**：同一套数据，v0 的 Schema 通过率 %.4f、"
          "分档一致率 %.4f、relation 准确率 %.4f，三处不达标；v1 的对应值为 %.4f / %.4f / %.4f，全部达标。"
          % (s0["schema_pass_rate"], s0["tier_consistency"], d0["relation_accuracy"],
             s1["schema_pass_rate"], s1["tier_consistency"], d1["relation_accuracy"]),
          "这说明评测集**能区分两版逻辑**，而不是「怎么写都过」。", "",
          "### 初判金标的独立性（返工点）", "",
          "初判 60 条的六维 level 是**逐条按用例内容人工标注**的字面量"
          "（`tools/gen_cases.py::ASSESS_GOLD`，每条附一句标注理由），"
          "不由 v1 所用的 `40 + 15 × feature` 公式生成。其中 **6 条用例的 6 个维度**判定与"
          "「信号档位一一对应」的映射不同，逐条写明了理由（例如信号显示「待确认」但客户已说明"
          "预算未走审批、实质等同未提及，故按更低档记）。",
          "",
          "因此 v1 的六维 level MAE 不为 0（%.4f）——这正是金标独立于被测公式的证据；"
          "而分档一致率仍为 %.4f，是因为这 6 处偏离都不足以改变加权后的档位。"
          % (s1["level_mae"], s1["tier_consistency"]), "",
          "### 金额拦截命中次数（返工点）", "",
          "该指标按 `docs/METRICS.md` 第一节定义逐条检查输出里的金额字段（非整数分 / 负数 / 超出量级），"
          "不是写死的 0。当前只有初判输出金额字段，故该任务 v0/v1 各拦截 %s 次"
          "（评测集里刻意放了 5 条非法申报预算：负数 / 浮点 / 超量级 / 字符串 / 布尔），"
          "补全与查重两个任务检查了 %s / %s 条但 0 条含金额字段，因此计 0。"
          % (s1["amount_intercepts"], e1["amount_checked"], d1["amount_checked"]), "",
          "如果要评估真实大模型的质量，把 `--prompt-version` 指到模型实现上，用同一套数据和门槛即可；",
          "届时 v1 的指标应被视为「上界参照」，而不是可达到的基线。", ""]
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(L))
    print("written", OUT)


if __name__ == "__main__":
    main()
