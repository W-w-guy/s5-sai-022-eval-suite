# -*- coding: utf-8 -*-
"""AC4：全仓扫描手机号/邮箱/身份证号格式。宽松正则，宁可误报。

用法：
    python tools/pii_scan.py            # 扫描交付树，命中即非零退出
    python tools/pii_scan.py --selftest # 只跑检测器自测

自测为什么必须有：hits=0 有两种可能——数据真的干净，或正则写错了恒不命中。
后者是假绿，而且看起来和成功一模一样。所以每条模式都配一条违规样例，
断言它必须被命中；再配一条正常业务文本，断言必须 0 命中。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAT = {"手机号": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
       "邮箱": re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
       "身份证": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")}
SKIP_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".pyc", ".zip", ".xlsx"}
# 自测脚本自身要跳过：它按设计就含违规样例，不跳过会永远报命中，
# 而且命中的是「检查器自己的测试用例」而不是业务数据。
SKIP_FILES = {"pii_scan.py", "selftest_pii.py", "SHA256SUMS.txt"}
SKIP_DIRS = {"__pycache__", ".git", ".pytest_cache", ".hypothesis", ".mypy_cache"}


def _iter_files(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            if fn in SKIP_FILES or os.path.splitext(fn)[1].lower() in SKIP_EXT:
                continue
            yield os.path.join(dp, fn)


def scan(root=HERE, skip_files=None):
    skip = set(SKIP_FILES) | set(skip_files or ())
    hits = []
    for p in _iter_files(root):
        if os.path.basename(p) in skip:
            continue
        try:
            t = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for k, rx in PAT.items():
            for m in rx.finditer(t):
                hits.append({"file": os.path.relpath(p, root), "kind": k,
                             "value": m.group(0)[:32]})
    return hits


# ---- 自测：违规样例用拼接构造，避免本文件被自己的扫描当成真数据 ----
_PHONE = "13" + "9" + "0000" + "1111"
_MAIL = "someone" + "@" + "example" + "." + "com"
_IDCARD = "110101" + "19900307" + "001" + "2"
_BAD = {"手机号": "联系电话 " + _PHONE + " 请勿外传",
        "邮箱": "邮件至 " + _MAIL + " 索取",
        "身份证": "证件号码 " + _IDCARD + " 已登记"}
_CLEAN = ("该企业主营企业数字化服务，团队规模 21-50人，位于示例市，"
          "联系人 张某 为CTO，融资情况：天使轮，注册资金 500 万元。")


def selftest():
    ok = fail = 0
    for kind, sample in _BAD.items():
        got = [m.group(0) for m in PAT[kind].finditer(sample)]
        if got:
            print("[PASS] 检测器能命中 %s 违规样例" % kind)
            ok += 1
        else:
            print("[FAIL] 检测器漏掉 %s 违规样例 —— 正则失效，hits=0 不可信" % kind)
            fail += 1
    clean_hits = [m.group(0) for rx in PAT.values() for m in rx.finditer(_CLEAN)]
    if clean_hits:
        print("[FAIL] 正常业务文本被误报：%s" % clean_hits)
        fail += 1
    else:
        print("[PASS] 正常业务文本 0 误报")
        ok += 1
    print("SELFTEST %d/%d 命中 | 误报 %d" % (ok, ok + fail, fail))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    root = sys.argv[1] if len(sys.argv) > 1 else HERE
    h = scan(root)
    for x in h:
        print("HIT", x)
    print("scanned=%d hits=%d" % (sum(1 for _ in _iter_files(root)), len(h)))
    sys.exit(1 if h else 0)
