# -*- coding: utf-8 -*-
"""金标独立性自测：证明「金标不是被测公式的复制」这条断言本身有效。

为什么需要这个脚本：`verify_2582.py` 里有一条断言「金标与信号档位映射不同的处数 >= 5」。
如果这条断言永远为真（比如金标本来就是公式生成的、只是没人检查），它会一直绿。
变异测试里对应的 M14 会被 `tools/gen_cases.py` 自己的档位分布自检先拦住，
所以「独立性断言本身有没有判别力」没有被单独验证过 —— 本脚本补上这一步。

做法：在临时副本里把 lead_assess.jsonl 的六维 level 全部替换成「信号档位一一对应」的映射
（即模拟「金标就是被测公式生成的」），然后**直接跑 verify**（不跑 gen，以绕开 gen 的自检），
要求 verify 变红且报出的正是 D 段的独立性断言。

用法：python tools/check_gold_independence.py     # 退出码 0 = 断言确有判别力
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
MAP = {0: "D", 1: "C", 2: "B", 3: "A"}


def _rmtree(path):
    for root, dirs, files in os.walk(path, topdown=False):
        for f in files:
            try:
                os.remove(os.path.join(root, f))
            except OSError:
                pass
        for d in dirs:
            try:
                os.rmdir(os.path.join(root, d))
            except OSError:
                pass
    try:
        os.rmdir(path)
    except OSError:
        pass


def main():
    tmp = tempfile.mkdtemp(prefix="goldind_")
    work = os.path.join(tmp, "p")
    shutil.copytree(HERE, work, ignore=shutil.ignore_patterns(
        "__pycache__", "*.pyc", "*.zip", ".pytest_cache", "*.log"))
    p = os.path.join(work, "app", "modules", "sai", "eval", "cases", "lead_assess.jsonl")
    rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    before = sum(1 for r in rows for d in r["gold"]["dims"]
                 if r["gold"]["dims"][d]["level"] != MAP[r["input"]["features"][d]])
    for r in rows:                     # 把金标换成公式映射
        for d in r["gold"]["dims"]:
            r["gold"]["dims"][d]["level"] = MAP[r["input"]["features"][d]]
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    after = sum(1 for r in rows for d in r["gold"]["dims"]
                if r["gold"]["dims"][d]["level"] != MAP[r["input"]["features"][d]])

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    base = subprocess.run([sys.executable, "verify_2582.py"], cwd=work, capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          creationflags=NO_WINDOW, timeout=900, env=env)
    fails = [l for l in (base.stdout or "").splitlines() if l.startswith("[FAIL]")]
    hit = [l for l in fails if l.startswith("[FAIL] D 金标不是")]

    print("替换前「与映射不同的处数」= %d" % before)
    print("替换后「与映射不同的处数」= %d" % after)
    print("verify 退出码 = %d，FAIL %d 条" % (base.returncode, len(fails)))
    for l in fails[:5]:
        print("  " + l[:120])

    ok = (before >= 5 and after == 0 and base.returncode != 0 and hit)
    print("\nGOLD_INDEPENDENCE %s —— 独立性断言%s判别力"
          % ("PASS" if ok else "FAIL", "确有" if ok else "**没有**"))
    if ok:
        print("说明：把金标换成「信号档位一一对应」的公式结果后，verify 确实报出了")
        print("      「D 金标不是『信号档位一一对应』公式的复制」，因此该断言不是恒真。")
    _rmtree(tmp)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
