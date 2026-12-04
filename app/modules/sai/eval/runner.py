# -*- coding: utf-8 -*-
"""离线评测 runner（三任务）。

用法：
    python -m app.modules.sai.eval run --task lead_enrich --prompt-version v1
    python -m app.modules.sai.eval run --task lead_assess --prompt-version v1
    python -m app.modules.sai.eval run --task lead_dedup  --prompt-version v1
    python -m app.modules.sai.eval run --task all --prompt-version v1

门槛（任一未达标 -> 退出码非零，可接 CI）：
    Schema 通过率 >= 98%  无来源填写率 <= 2%  分档一致率 >= 75%  relation 准确率 >= 80%
"""
import argparse, collections, datetime, json, os, sys, time

from . import amount_guard, predictor

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(HERE, "cases")
# 报告写项目根的 eval_reports/<task>/<日期>-<版本>.{md,json}（工单原文要求的位置）。
# HERE = <root>/app/modules/sai/eval，向上 4 层即项目根。
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
REPORTS = os.path.join(ROOT, "eval_reports")
THRESH = {"schema_pass": 0.98, "no_source_fill": 0.02, "tier_consistency": 0.75, "relation_acc": 0.80}
LEVELS = ("A", "B", "C", "D")
LVAL = {"A": 3, "B": 2, "C": 1, "D": 0}      # METRICS.md 第三节：level 映射 A=3/B=2/C=1/D=0
SIX = ("需求清晰度", "预算匹配度", "决策链清晰度", "时间紧迫度", "竞争强度", "历史互动深度")


def collect_six():
    return SIX
RELATIONS = ("same_entity", "affiliated", "different", "uncertain")
ENRICH_FIELDS = ("industry", "scale", "city", "contact_role", "funding")


def load(task):
    p = os.path.join(CASES, task + ".jsonl")
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def schema_check(task, case, pred):
    """Schema 层：类型/枚举/必填/证据结构。任何一条不合法 -> 该 case 不算通过。"""
    if task == "lead_enrich":
        if not isinstance(pred, dict):
            return False, "不是对象"
        for f in ENRICH_FIELDS:
            if f not in pred:
                return False, "缺字段 %s" % f
            v = pred[f]
            if not isinstance(v, dict) or "value" not in v or "evidence" not in v:
                return False, "%s 结构非法" % f
            if v["value"] != "_abstain" and not isinstance(v["value"], str):
                return False, "%s.value 非字符串" % f
            if v["evidence"] is not None and not (isinstance(v["evidence"], dict) and v["evidence"].get("src")):
                return False, "%s.evidence 缺 src" % f
        return True, ""
    if task == "lead_assess":
        if not isinstance(pred, dict) or "dims" not in pred or "program_tier" not in pred:
            return False, "缺 dims/program_tier"
        if pred["program_tier"] not in LEVELS:
            return False, "program_tier 非法"
        for d, v in pred["dims"].items():
            if not isinstance(v, dict) or v.get("level") not in LEVELS:
                return False, "维度 %s level 非法" % d
            if not isinstance(v.get("score"), (int, float)) or not (0 <= v["score"] <= 100):
                return False, "维度 %s score 越界" % d
        return True, ""
    if task == "lead_dedup":
        if not isinstance(pred, dict) or pred.get("relation") not in RELATIONS:
            return False, "relation 非法"
        if not isinstance(pred.get("confidence"), (int, float)):
            return False, "confidence 非数值"
        return True, ""
    return False, "未知任务"


def run_task(task, prompt_version, thr=None):
    cases = load(task)
    t0 = time.time()
    rows, schema_fail = [], []
    for c in cases:
        pred = predictor.predict(task, c, prompt_version)
        ok, why = schema_check(task, c, pred)
        if not ok:
            schema_fail.append((c["case_id"], why))
        rows.append((c, pred, ok))
    elapsed = time.time() - t0
    return build_metrics(task, rows, schema_fail, elapsed, prompt_version, thr)


def build_metrics(task, rows, schema_fail, elapsed, ver, thr=None):
    TH = dict(THRESH)
    if thr:
        TH.update({k: v for k, v in thr.items() if v is not None})
    n = len(rows)
    m = {"task": task, "prompt_version": ver, "cases": n,
         "schema_pass_rate": round((n - len(schema_fail)) / n, 4),
         "schema_failures": schema_fail[:20],
         "avg_latency_ms": round(elapsed * 1000 / n, 2),
         "token_usage": 0, "token_note": "基线为规则实现，未调用模型，token 用量记 0（换模型后此字段才有意义）",
         "thresholds": dict(TH), "fails": []}
    # 金额拦截：对每条输出做检查并计数（定义见 docs/METRICS.md 第一节）。
    # 分母写清 checked / with_field，使「没有金额字段的任务」得到的是算出来的 0 而不是写死的 0。
    ag = amount_guard.screen(rows)
    m["amount_checked"] = ag["checked"]
    m["amount_field_cases"] = ag["with_field"]
    m["amount_intercepts"] = ag["intercepts"]
    m["amount_intercept_details"] = ag["details"]

    if task == "lead_enrich":
        filled = no_src = hit = tot = 0
        conflict_total = conflict_hit = 0
        for c, pred, ok in rows:
            for f in ENRICH_FIELDS:
                g = c["gold"].get(f)
                p = pred[f]
                tot += 1
                if p["value"] not in ("_abstain", None):
                    filled += 1
                    if p["evidence"] is None:
                        no_src += 1
                if g == p["value"]:
                    hit += 1
            if c["input"]["conflict"]:
                conflict_total += 1
                if all(pred[f]["value"] == c["gold"].get(f) for f in ("industry", "scale", "city")):
                    conflict_hit += 1
        m["field_accuracy"] = round(hit / tot, 4)
        m["no_source_fill_rate"] = round(no_src / filled, 4) if filled else 0.0
        m["filled_fields"] = filled
        m["conflict_cases"] = conflict_total
        m["conflict_all_correct"] = conflict_hit
        m["abstain_expected"] = sum(1 for c, _, _ in rows for f in ENRICH_FIELDS if c["gold"].get(f) == "_abstain")
        m["abstain_given"] = sum(1 for c, p, _ in rows for f in ENRICH_FIELDS if p[f]["value"] == "_abstain")
        if m["no_source_fill_rate"] > TH["no_source_fill"]:
            m["fails"].append("无来源填写率 %.4f > %.4f" % (m["no_source_fill_rate"], TH["no_source_fill"]))

    elif task == "lead_assess":
        # level 平均绝对误差：把 level 映射成 A=3/B=2/C=1/D=0 后求差（METRICS.md 第三节）。
        # **六维各出一个**，另给一个六维合并的总体值；不再把 0-100 分数误差混进来。
        tier_ok = 0
        per_dim_err = collections.Counter({d: 0 for d in collect_six()})
        per_dim_abs = collections.Counter({d: 0 for d in collect_six()})
        total_abs = 0
        total_cnt = 0
        for c, pred, ok in rows:
            for d in collect_six():
                gv = c["gold"]["dims"][d]["level"]
                pv = pred["dims"][d]["level"]
                diff = abs(LVAL[gv] - LVAL[pv])
                per_dim_abs[d] += diff
                total_abs += diff
                total_cnt += 1
                if gv != pv:
                    per_dim_err[d] += 1
            if c["gold"]["program_tier"] == pred["program_tier"]:
                tier_ok += 1
        m["level_mae"] = round(total_abs / total_cnt, 4)
        m["per_dim_level_mae"] = {d: round(per_dim_abs[d] / len(rows), 4) for d in collect_six()}
        m["level_mae_note"] = ("level 映射 A=3/B=2/C=1/D=0 后求绝对误差；"
                               "per_dim_level_mae 为六维各自的值（分母为该维 %d 条），"
                               "level_mae 为六维合并的总体值（分母 %d）" % (len(rows), total_cnt))
        m["tier_consistency"] = round(tier_ok / len(rows), 4)
        m["per_dim_level_error"] = dict(per_dim_err)
        if m["tier_consistency"] < TH["tier_consistency"]:
            m["fails"].append("分档一致率 %.4f < %.4f" % (m["tier_consistency"], TH["tier_consistency"]))

    else:
        conf = collections.defaultdict(lambda: collections.Counter())
        ok = 0
        for c, pred, _ in rows:
            g, p = c["gold"]["relation"], pred["relation"]
            conf[g][p] += 1
            ok += (g == p)
        m["relation_accuracy"] = round(ok / len(rows), 4)
        m["confusion"] = {k: dict(v) for k, v in conf.items()}
        if m["relation_accuracy"] < TH["relation_acc"]:
            m["fails"].append("relation 准确率 %.4f < %.4f" % (m["relation_accuracy"], TH["relation_acc"]))

    if m["schema_pass_rate"] < TH["schema_pass"]:
        m["fails"].append("Schema 通过率 %.4f < %.4f" % (m["schema_pass_rate"], TH["schema_pass"]))
    return m


def write_reports(ms, date=None):
    """写 eval_reports/<task>/<日期>-<版本>.{md,json}。date 缺省取运行当天（可用 --report-date 复现）。"""
    date = date or datetime.date.today().isoformat()
    paths = []
    for m in ms:
        outdir = os.path.join(REPORTS, m["task"])
        os.makedirs(outdir, exist_ok=True)
        fname = "%s-%s" % (date, m["prompt_version"])
        jp = os.path.join(outdir, fname + ".json")
        # newline="\n" 必须显式给：文本模式 Windows 写 CRLF / Linux 写 LF，
        # 买家重跑一遍 gen+run 后 sha256sum -c 就会 FAILED（实测踩到）。
        json.dump(m, open(jp, "w", encoding="utf-8", newline="\n"),
                  ensure_ascii=False, indent=1)
        L = ["# %s 离线评测报告（prompt-version=%s）" % (m["task"], m["prompt_version"]), "",
             "被测对象：`app/modules/sai/eval/predictor.py`（规则基线，离线可复现，未调用模型）。", "",
             "## 指标", "", "| 指标 | 值 | 门槛 | 判定 |", "|---|---|---|---|"]
        def row(name, val, th, ok):
            L.append("| %s | %s | %s | %s |" % (name, val, th, "通过" if ok else "**未通过**"))
        row("cases", m["cases"], "-", True)
        row("Schema 通过率", "%.4f" % m["schema_pass_rate"], "≥%.2f" % m["thresholds"]["schema_pass"],
            m["schema_pass_rate"] >= m["thresholds"]["schema_pass"])
        if m["task"] == "lead_enrich":
            row("字段级准确率", "%.4f" % m["field_accuracy"], "-", True)
            row("无来源填写率", "%.4f（%d/%d 字段）" % (m["no_source_fill_rate"], m["filled_fields"] - int(m["filled_fields"] * (1 - m["no_source_fill_rate"])), m["filled_fields"]),
                "≤%.4f" % m["thresholds"]["no_source_fill"], m["no_source_fill_rate"] <= m["thresholds"]["no_source_fill"])
            row("来源冲突样例全字段正确", "%d/%d" % (m["conflict_all_correct"], m["conflict_cases"]), "-", True)
            row("信息缺失应弃答", "应弃答 %d 字段，实际弃答 %d" % (m["abstain_expected"], m["abstain_given"]), "-", True)
        elif m["task"] == "lead_assess":
            row("六维 level 平均绝对误差（总体）", "%.4f" % m["level_mae"], "-", True)
            row("程序分档一致率", "%.4f" % m["tier_consistency"], "≥%.4f" % m["thresholds"]["tier_consistency"],
                m["tier_consistency"] >= m["thresholds"]["tier_consistency"])
        else:
            row("relation 准确率", "%.4f" % m["relation_accuracy"], "≥%.4f" % m["thresholds"]["relation_acc"],
                m["relation_accuracy"] >= m["thresholds"]["relation_acc"])
        row("金额拦截命中次数",
            "%d（检查 %d 条，其中 %d 条含金额字段）"
            % (m["amount_intercepts"], m["amount_checked"], m["amount_field_cases"]), "-", True)
        row("平均延迟", "%.2f ms" % m["avg_latency_ms"], "-", True)
        row("token 用量", str(m["token_usage"]), "-", True)
        L += ["", "> token 用量：%s" % m["token_note"], ""]
        if m["task"] == "lead_dedup":
            L += ["## 混淆矩阵", "", "| gold \\ pred | " + " | ".join(RELATIONS) + " |", "|---|" + "---|" * len(RELATIONS)]
            for g in RELATIONS:
                L.append("| %s | %s |" % (g, " | ".join(str(m["confusion"].get(g, {}).get(p, 0)) for p in RELATIONS)))
            L.append("")
        if m["task"] == "lead_assess":
            L += ["## 各维 level 平均绝对误差与错判条数", "",
                  "> %s" % m["level_mae_note"], "",
                  "| 维度 | level 平均绝对误差 | 错判条数 |", "|---|---|---|"]
            for dim_name in collect_six():
                L.append("| %s | %.4f | %d |" % (dim_name, m["per_dim_level_mae"][dim_name],
                                                m["per_dim_level_error"][dim_name]))
            L.append("| **六维总体** | **%.4f** | %d |"
                     % (m["level_mae"], sum(m["per_dim_level_error"].values())))
            L.append("")
        if m["amount_intercept_details"]:
            L += ["## 金额拦截命中明细", "", "| 用例 | 非法值 | 原因 |", "|---|---|---|"]
            for cid, val, why in m["amount_intercept_details"]:
                L.append("| %s | `%r` | %s |" % (cid, val, why))
            L.append("")
        L += ["## 门槛判定", "", "**%s**" % ("未达标：" + "；".join(m["fails"]) if m["fails"] else "全部达标"), ""]
        if m["schema_failures"]:
            L += ["## Schema 失败样例（最多 20 条）", ""] + ["- `%s` %s" % (a, b) for a, b in m["schema_failures"]] + [""]
        mp = os.path.join(outdir, fname + ".md")
        open(mp, "w", encoding="utf-8", newline="\n").write("\n".join(L))
        paths.append((mp, jp))
    return paths


def main(argv=None):
    ap = argparse.ArgumentParser(prog="app.modules.sai.eval")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--task", default="all")
    r.add_argument("--prompt-version", default="v1")
    # 门槛可由命令行覆盖：调高到不可能达到的值时命令必须返回非零退出码（用于验证门槛真的生效）
    r.add_argument("--min-schema-pass", type=float, default=None,
                   help="Schema 通过率下限（默认 %.2f）" % THRESH["schema_pass"])
    r.add_argument("--max-no-source-fill", type=float, default=None,
                   help="无来源填写率上限（默认 %.2f）" % THRESH["no_source_fill"])
    r.add_argument("--min-tier-consistency", type=float, default=None,
                   help="分档一致率下限（默认 %.2f）" % THRESH["tier_consistency"])
    r.add_argument("--min-relation-acc", type=float, default=None,
                   help="relation 准确率下限（默认 %.2f）" % THRESH["relation_acc"])
    r.add_argument("--report-date", default=None,
                   help="报告文件名里的日期，缺省取运行当天（YYYY-MM-DD）；需要复现旧报告时可显式指定")
    a = ap.parse_args(argv)
    if a.cmd != "run":
        return 2
    thr = {"schema_pass": a.min_schema_pass, "no_source_fill": a.max_no_source_fill,
           "tier_consistency": a.min_tier_consistency, "relation_acc": a.min_relation_acc}
    tasks = ["lead_enrich", "lead_assess", "lead_dedup"] if a.task == "all" else [a.task]
    ms = [run_task(t, a.prompt_version, thr) for t in tasks]
    paths = write_reports(ms, date=a.report_date)
    any_fail = False
    for m, (mp, jp) in zip(ms, paths):
        print("%-12s cases=%-3d schema=%.4f %s" % (
            m["task"], m["cases"], m["schema_pass_rate"],
            " ".join("%s=%.4f" % (k, m[k]) for k in ("field_accuracy", "no_source_fill_rate", "level_mae",
                                                     "tier_consistency", "relation_accuracy") if k in m)))
        if "amount_intercepts" in m:
            print("           amount_intercepts=%d（checked=%d with_field=%d）"
                  % (m["amount_intercepts"], m["amount_checked"], m["amount_field_cases"]))
        print("           report=%s" % mp)
        if m["fails"]:
            print("           THRESHOLD NOT MET: " + "；".join(m["fails"]))
            any_fail = True
    print("RESULT: %s" % ("FAIL" if any_fail else "OK"))
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main())
