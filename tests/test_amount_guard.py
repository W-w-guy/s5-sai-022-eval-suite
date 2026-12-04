# -*- coding: utf-8 -*-
"""金额拦截的定向测试：**故意给出非法金额的输出必须被计入拦截次数。**

为什么单独写这条测试：`amount_intercepts` 曾经是写死的 0（README 里如实写了「字段已预留」），
所以「拦不拦得住」这件事从来没有被验证过。只断言「合规金额被放行」是不够的——
那样把 check() 改成恒返回 True 也照样通过。这里正向、反向各断言一遍。

运行：python -m unittest tests.test_amount_guard  （标准库，无第三方依赖）
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.modules.sai.eval import amount_guard as AG   # noqa: E402


def rows(*pairs):
    """构造 (case, pred, ok) 三元组，形状与 runner 内部传进来的一致。"""
    return [({"case_id": cid}, pred, True) for cid, pred in pairs]


class TestCheck(unittest.TestCase):
    def test_valid_amounts_pass(self):
        for v in (0, 1, 1000000, AG.MAX_AMOUNT_FEN):
            ok, why = AG.check(v)
            self.assertTrue(ok, "%r 应被放行，实际 %s" % (v, why))
            self.assertEqual(why, "ok")

    def test_non_integer_fen_rejected(self):
        for v in (3.5, 0.0, "800000", None, [], {}):
            ok, why = AG.check(v)
            self.assertFalse(ok, "%r 应被判非法" % (v,))
            self.assertEqual(why, "not_integer_fen")

    def test_bool_rejected(self):
        """bool 是 int 的子类，不显式排除就会把 True 当成 1 分放过去。"""
        for v in (True, False):
            ok, why = AG.check(v)
            self.assertFalse(ok, "%r 应被判非法" % (v,))
            self.assertEqual(why, "not_integer_fen")

    def test_negative_rejected(self):
        ok, why = AG.check(-1)
        self.assertFalse(ok)
        self.assertEqual(why, "negative")

    def test_out_of_scale_rejected(self):
        ok, why = AG.check(AG.MAX_AMOUNT_FEN + 1)
        self.assertFalse(ok)
        self.assertEqual(why, "out_of_scale")

    def test_boundary_is_inclusive(self):
        """上界取等号：恰好等于 MAX 是合法的，+1 才非法。"""
        self.assertTrue(AG.check(AG.MAX_AMOUNT_FEN)[0])
        self.assertFalse(AG.check(AG.MAX_AMOUNT_FEN + 1)[0])


class TestScreen(unittest.TestCase):
    def test_illegal_outputs_are_counted(self):
        """核心用例：5 条非法输出必须全部计入，2 条合法的不计入。"""
        r = AG.screen(rows(
            ("C1", {"est_amount_fen": -500000}),
            ("C2", {"est_amount_fen": 350000000.0}),
            ("C3", {"est_amount_fen": 50000000000}),
            ("C4", {"est_amount_fen": "800000"}),
            ("C5", {"est_amount_fen": True}),
            ("C6", {"est_amount_fen": 1000000}),
            ("C7", {"est_amount_fen": 0}),
        ))
        self.assertEqual(r["intercepts"], 5, r)
        self.assertEqual(r["checked"], 7)
        self.assertEqual(r["with_field"], 7)
        self.assertEqual([d[0] for d in r["details"]], ["C1", "C2", "C3", "C4", "C5"])

    def test_absent_field_is_not_illegal(self):
        """没有金额字段 / 值为 None：是「没抽取到」，不是「非法值」，不进分母也不拦截。

        不区分的话，「没有金额字段的任务」会把每条都算成非法，
        得到 checked=50 / intercepts=50 这种明显错误的读数。
        """
        r = AG.screen(rows(("C1", {"dims": {}}), ("C2", {}),
                           ("C3", {"est_amount_fen": None})))
        self.assertEqual(r["intercepts"], 0, r)
        self.assertEqual(r["with_field"], 0, r)
        self.assertEqual(r["checked"], 3)

    def test_zero_is_valid(self):
        r = AG.screen(rows(("C1", {"est_amount_fen": 0})))
        self.assertEqual(r["intercepts"], 0)
        self.assertEqual(r["with_field"], 1)

    def test_mixed(self):
        r = AG.screen(rows(("C1", {"est_amount_fen": 100}), ("C2", {"est_amount_fen": -1}),
                           ("C3", {"x": 1}), ("C4", {"est_amount_fen": 2.5})))
        self.assertEqual((r["checked"], r["with_field"], r["intercepts"]), (4, 3, 2), r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
