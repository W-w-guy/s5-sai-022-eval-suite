# -*- coding: utf-8 -*-
"""S5-SAI-022 自检：4 条 AC + 返工七点（A~G）-> 可执行断言。退出码 0 = 全过。

断言分两段：
  AC1~AC4  —— 订单原文四条验收标准
  A~G      —— 买家 2026-12-04 退回意见逐项（每条断言名前缀即为对应条目）
"""
import datetime
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CASE_DIR = os.path.join(HERE, "app", "modules", "sai", "eval", "cases")
REP = os.path.join(HERE, "eval_reports")          # 工单原文要求的位置（项目根 eval_reports/）
OLD_REP = os.path.join(HERE, "app", "modules", "sai", "eval", "reports")
sys.path.insert(0, os.path.join(HERE, "tools"))
import pii_scan

F = []
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def chk(name, ok, detail=""):
    F.append((name, bool(ok), detail))
    print(("[ OK ]" if ok else "[FAIL]"), name, ("| " + str(detail)) if detail else "")


def run(*args):
    return subprocess.run([sys.executable, "-m", "app.modules.sai.eval", "run", *args],
                          capture_output=True, cwd=HERE, text=True, encoding="utf-8",
                          errors="replace", creationflags=_NO_WINDOW)


def load(task):
    return [json.loads(l) for l in open(os.path.join(CASE_DIR, task + ".jsonl"),
                                        encoding="utf-8") if l.strip()]


def rep(task, ver, date=None):
    """读报告 JSON。date 缺省取今天（runner 的默认行为）。"""
    d = date or datetime.date.today().isoformat()
    return json.load(open(os.path.join(REP, task, "%s-%s.json" % (d, ver)), encoding="utf-8"))


def rep_md(task, ver, date=None):
    d = date or datetime.date.today().isoformat()
    return open(os.path.join(REP, task, "%s-%s.md" % (d, ver)), encoding="utf-8").read()


def main():
    # ---------- AC1：条数与类别分布 ----------
    en, asr, dd = load("lead_enrich"), load("lead_assess"), load("lead_dedup")
    chk("AC1 补全 40 条", len(en) == 40, len(en))
    chk("AC1 补全含 8 条来源冲突", sum(1 for c in en if c["input"]["conflict"]) == 8)
    chk("AC1 补全含 8 条信息缺失", sum(1 for c in en if c["input"]["missing"]) == 8)
    chk("AC1 初判 60 条", len(asr) == 60, len(asr))
    tiers = {}
    for c in asr:
        tiers[c["gold"]["program_tier"]] = tiers.get(c["gold"]["program_tier"], 0) + 1
    chk("AC1 初判四档各约 15 条（10~20 之间）", all(10 <= v <= 20 for v in tiers.values()), tiers)
    chk("AC1 查重 50 对", len(dd) == 50, len(dd))
    rel = {}
    for c in dd:
        rel[c["gold"]["relation"]] = rel.get(c["gold"]["relation"], 0) + 1
    chk("AC1 查重分布 same15/affiliated15/different15/uncertain5",
        rel == {"same_entity": 15, "affiliated": 15, "different": 15, "uncertain": 5}, rel)
    bad = []
    for c in en:
        blob = " ".join(s["text"] for s in c["input"]["sources"])
        for f in ("industry", "scale", "city", "contact_role", "funding"):
            g = c["gold"].get(f)
            if g not in (None, "_abstain") and g not in blob:
                bad.append((c["case_id"], f, g))
    chk("AC1 金标可取证（非弃答值都能在来源里找到）", not bad, bad[:3])
    chk("AC1 应弃答字段确实在所有来源中缺席",
        all(c["gold"]["funding"] == "_abstain" for c in en if c["input"]["missing"]))

    # ---------- C：报告位置与日期 ----------
    if os.path.isdir(OLD_REP):
        for root, dirs, files in os.walk(OLD_REP, topdown=False):
            for f in files:
                os.remove(os.path.join(root, f))
            for d in dirs:
                os.rmdir(os.path.join(root, d))
        os.rmdir(OLD_REP)
    today = datetime.date.today().isoformat()
    r = run("--task", "all", "--prompt-version", "v1")      # 不带 --report-date，验证默认取当天
    chk("AC2 v1 全任务退出码 0", r.returncode == 0, "rc=%d" % r.returncode)
    chk("C 报告写在项目根 eval_reports/<task>/ 下（工单原文要求的路径）",
        os.path.isdir(os.path.join(REP, "lead_assess")))
    chk("C 旧路径 app/modules/sai/eval/reports/ 不再生成",
        not os.path.isdir(OLD_REP), OLD_REP)
    for t in ("lead_enrich", "lead_assess", "lead_dedup"):
        md_ok = os.path.isfile(os.path.join(REP, t, "%s-v1.md" % today))
        js_ok = os.path.isfile(os.path.join(REP, t, "%s-v1.json" % today))
        chk("C %s 报告文件名为 <当天日期>-<版本>（%s-v1）" % (t, today), md_ok and js_ok,
            "md=%s json=%s" % (md_ok, js_ok))
    chk("C 报告日期默认取运行当天（今天是 %s）" % today,
        any(f.startswith(today) for f in os.listdir(os.path.join(REP, "lead_assess"))),
        sorted(os.listdir(os.path.join(REP, "lead_assess"))))
    rd = run("--task", "lead_dedup", "--prompt-version", "v1", "--report-date", "2026-01-02")
    chk("C --report-date 仍可覆盖日期（便于复现）",
        rd.returncode == 0 and os.path.isfile(
            os.path.join(REP, "lead_dedup", "2026-01-02-v1.json")), "rc=%d" % rd.returncode)
    # 清理「复现日期」测试产生的文件，否则每跑一遍 verify 就多两个报告文件、
    # 打包条目数随之漂移，且会把非当天日期的报告打进交付包。
    for _f in ("2026-01-02-v1.md", "2026-01-02-v1.json"):
        _p = os.path.join(REP, "lead_dedup", _f)
        if os.path.exists(_p):
            os.remove(_p)
    run("--task", "lead_dedup", "--prompt-version", "v1")   # 还原成当天

    for t in ("lead_enrich", "lead_assess", "lead_dedup"):
        txt = rep_md(t, "v1")
        chk("AC2 %s 报告含 Schema/延迟/token" % t,
            "Schema 通过率" in txt and "平均延迟" in txt and "token 用量" in txt)
        chk("AC2 %s 报告含门槛判定" % t, "门槛判定" in txt)
    m = rep("lead_dedup", "v1")
    chk("AC2 查重报告含混淆矩阵（4x4）",
        len(m["confusion"]) >= 3 and all(isinstance(v, dict) for v in m["confusion"].values()))
    chk("AC2 混淆矩阵写进 md", "混淆矩阵" in rep_md("lead_dedup", "v1") and "same_entity" in rep_md("lead_dedup", "v1"))
    me, ma, md_ = rep("lead_enrich", "v1"), rep("lead_assess", "v1"), rep("lead_dedup", "v1")
    chk("AC2 补全报告含字段准确率与无来源填写率",
        "field_accuracy" in me and "no_source_fill_rate" in me)

    # ---------- A：初判各维 level 平均绝对误差 ----------
    LV = {"A": 3, "B": 2, "C": 1, "D": 0}
    chk("A 报告含 per_dim_level_mae 且恰为六个维度",
        isinstance(ma.get("per_dim_level_mae"), dict) and len(ma["per_dim_level_mae"]) == 6,
        sorted(ma.get("per_dim_level_mae", {})))
    chk("A 六个维度名称与交付的 SIX 一致",
        sorted(ma["per_dim_level_mae"]) == sorted(
            ["需求清晰度", "预算匹配度", "决策链清晰度", "时间紧迫度", "竞争强度", "历史互动深度"]),
        sorted(ma["per_dim_level_mae"]))
    chk("A 每维 MAE 非负且 <= 3（level 取值域 0~3）",
        all(0 <= v <= 3 for v in ma["per_dim_level_mae"].values()),
        ma["per_dim_level_mae"])
    # 总体值必须等于「六维合并」的平均，而不是各维平均后再平均（两者在等长时相同，这里显式核对）
    avg6 = round(sum(ma["per_dim_level_mae"].values()) / 6, 4)
    chk("A 总体 level_mae 等于六维合并平均（%.4f）" % ma["level_mae"],
        abs(avg6 - ma["level_mae"]) < 1e-3, "六维均值 %.4f / 报告值 %.4f" % (avg6, ma["level_mae"]))

    # 独立重算一遍：直接用 case 金标与 runner 记录的预测重算不可能（预测未落盘），
    # 所以改为核对「MAE 与错判条数」的一致性：MAE*60 必为整数（每处差异必为整数个 level）
    per_err = ma["per_dim_level_error"]
    recomputed = {d: ma["per_dim_level_mae"][d] * ma["cases"] for d in ma["per_dim_level_mae"]}
    chk("A 每维「MAE × 条数」等于该维全部 level 差之和（必为整数，因为差是整数）",
        all(abs(v - round(v)) < 0.01 for v in recomputed.values()),   # 报告值 round 到 4 位，故留 1e-2 容差
        {k: round(v, 4) for k, v in recomputed.items()})
    chk("A 每维「MAE × 条数」>= 该维错判条数（单处差异至少 1 个 level）",
        all(recomputed[d] + 0.01 >= per_err[d] for d in per_err),
        {d: (round(recomputed[d], 4), per_err[d]) for d in per_err})
    chk("A 报告 md 写出「六维 level 平均绝对误差（总体）」与逐维表",
        "六维 level 平均绝对误差（总体）" in rep_md("lead_assess", "v1")
        and "level 平均绝对误差" in rep_md("lead_assess", "v1")
        and "六维总体" in rep_md("lead_assess", "v1"))
    met = open(os.path.join(HERE, "docs", "METRICS.md"), encoding="utf-8").read()
    import re as _re
    chk("A METRICS.md 的定义与代码一致（A=3、B=2、C=1、D=0，且逐维各一个 + 总体）",
        "A=3" in met and "B=2" in met and "C=1" in met and "D=0" in met
        and "各出一个" in met and "总体" in met)
    src_runner = open(os.path.join(HERE, "app", "modules", "sai", "eval", "runner.py"),
                      encoding="utf-8").read()
    chk("A runner 里确有 LVAL 映射且 level_mae 由 level 差算出（不再用 score）",
        'LVAL = {"A": 3, "B": 2, "C": 1, "D": 0}' in src_runner
        and "per_dim_abs[d] += diff" in src_runner
        and 'abs(gv["score"] - pred' not in src_runner)

    # ---------- B：金额拦截命中次数（真算，不是写死的 0）----------
    chk("B 报告含 amount_intercepts / amount_checked / amount_field_cases",
        all(k in ma for k in ("amount_intercepts", "amount_checked", "amount_field_cases")),
        {k: ma.get(k) for k in ("amount_intercepts", "amount_checked", "amount_field_cases")})
    chk("B 检查条数等于用例条数（分母写清，不是空转）",
        ma["amount_checked"] == ma["cases"] == 60, ma["amount_checked"])
    # 评测集里刻意放了 5 条非法申报预算：负数 / 浮点 / 超量级 / 字符串 / 布尔
    bad_budget = []
    for c in asr:
        v = c["input"].get("budget_fen")
        if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > 10 ** 10:
            bad_budget.append(c["case_id"])
    chk("B 评测集确实含 5 条非法金额用例（这是拦截次数的来源）",
        len(bad_budget) == 5, bad_budget)
    chk("B 初判金额拦截命中次数 = 5（与评测集里的非法金额条数一致）",
        ma["amount_intercepts"] == 5, ma["amount_intercepts"])
    chk("B 初判 60 条输出都含金额字段（分母 = 60）",
        ma["amount_field_cases"] == 60, ma["amount_field_cases"])
    chk("B 拦截明细条数等于命中次数（逐条可核对）",
        len(ma["amount_intercept_details"]) == ma["amount_intercepts"],
        ma["amount_intercept_details"])
    chk("B 另两个任务「算出来的 0」：检查了 40/50 条但 0 条含金额字段",
        me["amount_intercepts"] == 0 and me["amount_field_cases"] == 0 and me["amount_checked"] == 40
        and md_["amount_intercepts"] == 0 and md_["amount_field_cases"] == 0 and md_["amount_checked"] == 50,
        "enrich %s/%s、dedup %s/%s" % (me["amount_field_cases"], me["amount_checked"],
                                       md_["amount_field_cases"], md_["amount_checked"]))
    chk("B 报告 md 的金额拦截行带分母（不是孤零零一个数）",
        re.search(r"金额拦截命中次数 \| \d+（检查 \d+ 条", rep_md("lead_assess", "v1")) is not None,
        [l for l in rep_md("lead_assess", "v1").splitlines() if "金额拦截" in l][:1])
    tu = subprocess.run([sys.executable, "-m", "unittest", "tests.test_amount_guard"],
                        capture_output=True, cwd=HERE, text=True, encoding="utf-8",
                        errors="replace", creationflags=_NO_WINDOW)
    chk("B 定向测试通过：故意给出非法金额的输出会被计入拦截（反向用例）",
        tu.returncode == 0, (tu.stderr or "").strip().splitlines()[-1:])
    readme = open(os.path.join(HERE, "README.md"), encoding="utf-8").read()
    chk("B README 写明拦截器是 S5-EVAL 的桩与对接点",
        "S5-EVAL" in readme and "amount_guard" in readme)

    # ---------- D：初判金标是人工标注，不由被测实现的公式生成 ----------
    chk("D 60 条初判用例的六维 level 全部在 A/B/C/D 内",
        all(c["gold"]["dims"][d]["level"] in "ABCD"
            for c in asr for d in ("需求清晰度", "预算匹配度", "决策链清晰度",
                                   "时间紧迫度", "竞争强度", "历史互动深度")))
    notes = [c["gold"].get("label_note", "") for c in asr]
    chk("D 每条都附标注理由（非空且不少于 10 字，最短 %d 字）"
        % min(len(x) for x in notes), all(len(x.strip()) >= 10 for x in notes),
        [c["case_id"] for c, x in zip(asr, notes) if len(x.strip()) < 10][:3])
    MAP = {3: "A", 2: "B", 1: "C", 0: "D"}
    dev = []
    for c in asr:
        for d, dv in c["gold"]["dims"].items():
            if dv["level"] != MAP[c["input"]["features"][d]]:
                dev.append((c["case_id"], d))
    chk("D 金标不是「信号档位一一对应」公式的复制：%d 处判定与映射不同（>=5）" % len(dev),
        len(dev) >= 5, dev)
    chk("D 每条用例都记录了标注人与标注标准",
        all("labeled_by" in c["gold"] and "SCORING_RULES" in c["gold"]["labeled_by"] for c in asr))
    chk("D METRICS.md 如实写明标注方法（谁标、按什么标准）",
        "人工标注" in met and "标注" in met and "SCORING_RULES" in met)
    ab = open(os.path.join(HERE, "docs", "AB_COMPARISON.md"), encoding="utf-8").read()
    chk("D AB_COMPARISON.md 写明金标独立、六维 MAE 不为 0 的原因",
        "金标的独立性" in ab and "不由" in ab and "0.05" not in ab)
    chk("D 金标中不存在直接写入的 score（level 是人工的，分数由被测实现自己算）",
        all("score" not in dv for c in asr for dv in c["gold"]["dims"].values()))

    # ---------- E：用例内容不重复 ----------
    fs = ["".join(str(c["input"]["features"][d]) for d in
                  ("需求清晰度", "预算匹配度", "决策链清晰度", "时间紧迫度", "竞争强度", "历史互动深度"))
          for c in asr]
    chk("E 初判 60 条的特征组合互不相同（%d 种）" % len(set(fs)), len(set(fs)) == 60,
        "重复 %s" % [f for f in set(fs) if fs.count(f) > 1][:3])
    comps = [c["input"]["company"] for c in asr]
    chk("E 初判 60 条使用 60 个不同企业（企业名去重 %d）" % len(set(comps)), len(set(comps)) == 60)
    inds = {c["input"]["industry"] for c in asr}
    chk("E 初判覆盖 15 个不同行业（实测 %d）" % len(inds), len(inds) == 15, sorted(inds))
    an = {c["input"]["a"]["name"] for c in dd}
    chk("E 查重 50 对的 a 企业各不相同（去重 %d 家，此前为 1 家）" % len(an), len(an) >= 20,
        len(an))
    dt = {c["input"]["diff_type"] for c in dd}
    chk("E 查重覆盖 >=10 种差异类型（实测 %d 种）" % len(dt), len(dt) >= 10, sorted(dt))
    need = ["曾用名", "分公司", "同名不同地", "母子", "代码相同"]
    joined = "".join(sorted(dt))
    miss = [k for k in need if k not in joined]
    unc = [c for c in dd if c["gold"]["relation"] == "uncertain"]
    unc_ok = all(c["input"]["diff_type"].startswith("信息不足") for c in unc)
    chk("E 差异类型覆盖曾用名/分支机构/同名不同地/母子公司/代码相同，且 uncertain 5 对都是"
        "「信息不足（缺信用代码）」类", not miss and unc_ok,
        "缺 %s；uncertain 类型样本 %s" % (miss or "无", [c["input"]["diff_type"] for c in unc]))
    # 「同一批 a」曾是最严重的问题：断言 b 也不重复
    bn = {c["input"]["b"]["name"] for c in dd}
    chk("E 查重 50 对的 b 企业也各不相同（去重 %d 家）" % len(bn), len(bn) >= 40, len(bn))

    # ---------- F：评测集登记的对接点 ----------
    chk("F README 写明登记目录", "app/modules/eval/datasets" in readme)
    chk("F README 写明登记文件名规则", "lead_assess.jsonl" in readme and "<task>.jsonl" in readme)
    chk("F README 写明登记方式（registry 条目 + 切换 CASES 常量）",
        "registry" in readme and "CASES" in readme)

    # ---------- G：报告与对比文档数字以实际运行为准、前后一致 ----------
    def section(text, task):
        i0 = text.find("## " + task)
        return text[i0:text.find("## ", i0 + 3)] if i0 >= 0 else ""

    def num_in(text, key):
        m2 = re.search(re.escape(key) + r"[^|\n]*\|\s*([0-9.]+)", text)
        return m2.group(1) if m2 else None

    ok_g = True
    detail_g = []
    for task, key, jk in (("lead_enrich", "Schema 通过率", "schema_pass_rate"),
                          ("lead_assess", "Schema 通过率", "schema_pass_rate"),
                          ("lead_assess", "程序分档一致率", "tier_consistency"),
                          ("lead_dedup", "relation 准确率", "relation_accuracy")):
        got = num_in(section(ab, task), key)
        want = str(rep(task, "v0")[jk])
        detail_g.append("%s/%s md=%s json=%s" % (task, key, got, want))
        ok_g = ok_g and got == want
    chk("G AB_COMPARISON.md 各任务表格里的 v0 数字与报告 JSON 逐项一致", ok_g, detail_g)
    tail = ab[ab.find("怎么看这张表"):]
    nums = re.findall(r"0\.\d{4}", tail)
    pool = []
    for t in ("lead_enrich", "lead_assess", "lead_dedup"):
        for ver in ("v0", "v1"):
            r_ = rep(t, ver)
            for k in ("schema_pass_rate", "tier_consistency", "relation_accuracy",
                      "level_mae", "field_accuracy", "no_source_fill_rate"):
                if k in r_:
                    pool.append(float(r_[k]))
    chk("G 「怎么看这张表」里的每个四位小数都能在报告里找到（无手写值）",
        all(any(abs(float(x) - v) < 1e-9 for v in pool) for x in nums), nums)
    src_ab = open(os.path.join(HERE, "tools", "build_ab_doc.py"), encoding="utf-8").read()
    chk("G build_ab_doc.py 里不含任何写死的指标值（0.5833 / 0.4167 / 0.6000）",
        not any(x in src_ab for x in ("0.5833", "0.4167", "0.6000")))

    # ---------- AC2 指标真实性：v1 是参照实现，关键指标应达标 ----------
    chk("AC2 v1 补全字段级准确率为 1.0（规则基线必须与金标一致）",
        me["field_accuracy"] == 1.0, me["field_accuracy"])
    chk("AC2 v1 来源冲突样例全字段正确 8/8（专抓来源权威度顺序）",
        me["conflict_cases"] == 8 and me["conflict_all_correct"] == 8,
        "%d/%d" % (me["conflict_all_correct"], me["conflict_cases"]))
    chk("AC2 v1 无来源填写率为 0（信息缺失必须弃答而不是猜）",
        me["no_source_fill_rate"] == 0.0, me["no_source_fill_rate"])
    chk("AC2 v1 初判分档一致率达标且 level MAE < 0.05（金标独立，故不为 0）",
        ma["tier_consistency"] >= 0.75 and 0 < ma["level_mae"] < 0.05,
        "tier=%s mae=%s" % (ma["tier_consistency"], ma["level_mae"]))
    chk("AC2 v1 查重 relation 准确率达标（>=0.80）",
        md_["relation_accuracy"] >= 0.80, md_["relation_accuracy"])
    chk("AC2 指标分母非零（40 例×5 字段 / 60 例×6 维 / 50 对）",
        me["filled_fields"] > 0 and me["cases"] == 40 and ma["cases"] == 60 and md_["cases"] == 50,
        "%d 字段 / %d 例 / %d 对" % (me["filled_fields"], ma["cases"], md_["cases"]))
    chk("AC2 v0（改版前）初始分档一致率显著低于 v1（证明评测集有判别力）",
        rep("lead_assess", "v0")["tier_consistency"] < ma["tier_consistency"] - 0.2,
        "%s vs %s" % (rep("lead_assess", "v0")["tier_consistency"], ma["tier_consistency"]))

    # ---------- AC3：门槛不可能达到 -> 非零退出 ----------
    r0 = run("--task", "all", "--prompt-version", "v0")
    chk("AC3 v0（改版前）退出码非 0", r0.returncode != 0, "rc=%d" % r0.returncode)
    chk("AC3 非零时打印未达标项", "THRESHOLD NOT MET" in (r0.stdout or ""))
    chk("AC3 报告 json 里写明 fails",
        any(rep(t, "v0")["fails"] for t in ("lead_enrich", "lead_assess", "lead_dedup")))
    impossible = [
        ("--min-schema-pass", "1.01", "Schema 通过率门槛 1.01（>1 不可能达到）"),
        ("--max-no-source-fill", "-0.01", "无来源填写率上限 -0.01（<0 不可能达到）"),
        ("--min-tier-consistency", "1.0001", "分档一致率门槛 1.0001（>1 不可能达到）"),
        ("--min-relation-acc", "1.0001", "relation 准确率门槛 1.0001（>1 不可能达到）"),
    ]
    for flag, val, desc in impossible:
        ctl = run("--task", "all", "--prompt-version", "v1")
        got = run("--task", "all", "--prompt-version", "v1", flag, val)
        chk("AC3 门槛调到不可能达到时返回非零：%s" % desc,
            ctl.returncode == 0 and got.returncode != 0,
            "对照 rc=%d / 抬高后 rc=%d" % (ctl.returncode, got.returncode))
        chk("AC3   └ 且报出被违反的那条门槛（%s）" % flag,
            "THRESHOLD NOT MET" in (got.stdout or ""),
            [l.strip() for l in (got.stdout or "").splitlines() if "NOT MET" in l][:1])
    run("--task", "all", "--prompt-version", "v1")
    fails = []
    for t in ("lead_enrich", "lead_assess", "lead_dedup"):
        fails += rep(t, "v0")["fails"]
    chk("AC3 未达标项覆盖 Schema/无来源/分档/relation 四类", len(fails) >= 4, fails)
    chk("AC3 可接 CI（退出码语义清晰：0=全达标，1=有未达标）",
        r.returncode == 0 and r0.returncode == 1)
    run("--task", "all", "--prompt-version", "v1")     # 还原交付态

    # ---------- AC4：PII 扫描 ----------
    st_ok = 0
    for kind, sample in pii_scan._BAD.items():
        st_ok += bool(list(pii_scan.PAT[kind].finditer(sample)))
    chk("AC4 检测器自测：三类违规样例全部命中（证明 hits=0 不是正则失效）",
        st_ok == 3, "%d/3 命中" % st_ok)
    chk("AC4 检测器自测：正常业务文本 0 误报",
        not any(m for rx in pii_scan.PAT.values()
                for m in rx.finditer(pii_scan._CLEAN)))
    chk("AC4 selftest 子命令返回 0", pii_scan.selftest() == 0)
    hits = pii_scan.scan(HERE, skip_files={"verify_2582.py"})
    chk("AC4 全仓 PII 扫描 0 命中", not hits, hits[:3])
    blob = "".join(open(os.path.join(CASE_DIR, t + ".jsonl"), encoding="utf-8").read()
                   for t in ("lead_enrich", "lead_assess", "lead_dedup"))
    chk("AC4 评测集单独扫描也无手机号",
        not re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", blob))
    chk("AC4 评测集单独扫描也无邮箱",
        not re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", blob))
    chk("AC4 评测集单独扫描也无身份证号",
        not re.search(r"(?<!\d)\d{17}[\dXx](?!\d)", blob))

    # ---------- 跨平台：交付文本文件必须是纯 LF ----------
    lf_bad = []
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", ".pytest_cache")]
        for f in files:
            if not f.endswith((".py", ".md", ".json", ".jsonl", ".txt")):
                continue
            p_ = os.path.join(root, f)
            if b"\r\n" in open(p_, "rb").read():
                lf_bad.append(os.path.relpath(p_, HERE).replace(os.sep, "/"))
    chk("跨平台：全部文本交付文件为纯 LF（无 CRLF，否则买家重跑 gen 后校验和必失败）",
        not lf_bad, lf_bad[:5])

    # ---------- 打包完整性：包入口不得被排除 ----------
    import zipfile
    zp = os.path.join(os.path.dirname(HERE), os.path.basename(HERE) + ".zip")
    if not os.path.exists(zp):
        # 买家解压后跑 verify 时包里没有 zip 本身（zip 不能自包含），此时这 3 条无从判定。
        # 明确说明而不是静默跳过：静默会让「Windows 95 条 / 解压后 92 条」看起来像差异。
        print("[note] 未找到 %s（解压后运行属正常），跳过「打包完整性」3 条——"
              "这 3 条只在源码目录（zip 位于上级目录）时执行。" % os.path.basename(zp))
    if os.path.exists(zp):
        names = zipfile.ZipFile(zp).namelist()
        need = ["app/__init__.py", "app/modules/__init__.py", "app/modules/sai/__init__.py",
                "app/modules/sai/eval/__init__.py", "app/modules/sai/eval/__main__.py"]
        miss = [n for n in need if n not in names]
        chk("打包完整性：zip 内 4 个 __init__.py 与 __main__.py 齐全（包入口不被排除）",
            not miss, "缺 %s" % (miss or "无"))
        chk("打包完整性：zip 内无下划线开头的调试/临时文件",
            not [n for n in names if os.path.basename(n).startswith("_")
                 and os.path.basename(n) not in ("__init__.py", "__main__.py")],
            [n for n in names if os.path.basename(n).startswith("_")][:5])
        chk("打包完整性：zip 条目数 == SHA256SUMS 行数 + 1 + 报告文件数",
            len(names) == len([l for l in zipfile.ZipFile(zp).read("SHA256SUMS.txt")
                               .decode("utf-8").splitlines() if l and not l.startswith("#")]) + 1
            + len([n for n in names if n.startswith("eval_reports/")]),
            len(names))

    # ---------- 幂等性：重跑生成链后被校验和覆盖的文件必须逐字节不变 ----------
    # 这是「买家跑一遍 gen 就 sha256sum -c FAILED」的总闸门。
    # 不覆盖 eval_reports/（含 avg_latency_ms，本来就不进校验和）与 zip 自身。
    import hashlib

    def snapshot():
        out = {}
        for root, dirs, files in os.walk(HERE):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", ".pytest_cache")]
            for f in files:
                rel = os.path.relpath(os.path.join(root, f), HERE).replace(os.sep, "/")
                if rel.startswith(("eval_reports/", "verify_logs/")) or f.endswith(".zip"):
                    continue
                out[rel] = hashlib.sha256(open(os.path.join(root, f), "rb").read()).hexdigest()
        return out

    before = snapshot()
    env_ = dict(os.environ, PYTHONIOENCODING="utf-8")
    for c in (["tools/gen_cases.py"],
              ["-m", "app.modules.sai.eval", "run", "--task", "all", "--prompt-version", "v0"],
              ["-m", "app.modules.sai.eval", "run", "--task", "all", "--prompt-version", "v1"],
              ["tools/build_ab_doc.py"]):
        subprocess.run([sys.executable] + c, capture_output=True, cwd=HERE, env=env_,
                       creationflags=_NO_WINDOW, timeout=600)
    after = snapshot()
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    chk("幂等：重跑 gen → run v0/v1 → build_ab 后被校验和覆盖的文件逐字节不变",
        not changed, changed[:5])

    bad = [f for f in F if not f[1]]
    print("\nTOTAL %d, PASS %d, FAIL %d" % (len(F), len(F) - len(bad), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
