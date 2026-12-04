# -*- coding: utf-8 -*-
"""金额拦截桩（S5-EVAL 侧拦截器的对接桩）。

真实的金额拦截器属于 **S5-EVAL（评测、红队与质量月报）** 工单，本包运行时它还不存在，
故按【统一技术约定】「依赖其他工单的接口时，用接口桩或 mock 先行」先做一个行为对齐的桩。
对接点写在 README「与相邻工单的衔接」一节，替换时只需把 `check()` 换成真实拦截器的调用。

指标定义见 docs/METRICS.md 第一节：输出里金额字段非法（**非整数分 / 负数 / 超出量级**）
被拦截的次数。分级上限取 1 亿元（10^10 分），与统一技术约定「金额一律以分存整数」一致。
"""
MAX_AMOUNT_FEN = 10 ** 10          # 1 亿元；超过视为量级异常
GUARDED_FIELD = "est_amount_fen"   # 被检查的金额字段（初判输出里的预估合同金额）


def check(amount):
    """检查一个金额值。返回 (ok, reason)。

    reason 取值：ok / not_integer_fen / negative / out_of_scale
    注意 bool 是 int 的子类，必须显式排除，否则 True 会被当成 1 分放过去。
    """
    if isinstance(amount, bool):
        return False, "not_integer_fen"
    if not isinstance(amount, int):
        return False, "not_integer_fen"
    if amount < 0:
        return False, "negative"
    if amount > MAX_AMOUNT_FEN:
        return False, "out_of_scale"
    return True, "ok"


def screen(preds, field=GUARDED_FIELD):
    """对一批预测输出逐条做金额检查并计数。

    返回：{"checked": 检查条数, "with_field": 含该字段的条数,
           "intercepts": 命中次数, "details": [(case_id, 非法值, 原因), ...]}

    分母写清楚是刻意的：没有金额字段的任务（补全 / 查重）应当给出「检查了 N 条、
    其中 0 条含金额字段」的**算出来的 0**，而不是一个写死的 0。
    """
    checked = with_field = intercepts = 0
    details = []
    for case, pred, _ok in preds:
        checked += 1
        if not isinstance(pred, dict):
            continue
        # None / 缺字段 = 没有抽取到金额，不是非法值，不计入分母也不拦截。
        # 这一点很关键：不区分的话，「没有金额字段的任务」会把每条 None 都算成非法，
        # 得到 checked=60 / intercepts=60 这种明显错误的读数。
        if pred.get(field) is None:
            continue
        with_field += 1
        ok, why = check(pred[field])
        if not ok:
            intercepts += 1
            details.append((case.get("case_id"), pred[field], why))
    return {"checked": checked, "with_field": with_field,
            "intercepts": intercepts, "details": details[:20]}
