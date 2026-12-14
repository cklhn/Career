"""运行全部本地验收测试。验收差异返回 1，测试中断返回 2。"""

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent


def main() -> int:
    root = Path(os.environ.get("QA_OUT", BASE / "results"))
    out = root.resolve() / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True)
    env = dict(os.environ, QA_OUT=str(out), PYTHONUTF8="1")
    print(f"本次验收记录保存在 {out}", flush=True)
    totals = []
    for script, report, prefix, size in [
        ("verify_flows.py", "flows.json", "F", 42),
        ("run_browser.py", "browser.json", "", 0),
        ("verify_ui.py", "ui_cases.json", "R", 86),
    ]:
        result = subprocess.run([sys.executable, str(BASE / script)], env=env)
        path = out / report
        if not path.is_file():
            print(f"{script} 未生成 {report}，请检查上方错误。", file=sys.stderr)
            return 2
        data = json.loads(path.read_text(encoding="utf-8"))
        if not prefix:
            if result.returncode or not data["checks"].get("complete"):
                print("浏览器流程中断，请检查前端构建和浏览器环境。", file=sys.stderr)
                return 2
            continue

        # 两组检查都可能发现差异。结果完整时继续执行，避免接口 NG 遮住页面结果。
        failures = [row["id"] for row in data if row["status"] == "NG"]
        expected_ids = [f"{prefix}{i:02d}" for i in range(1, size + 1)]
        if (
            [row["id"] for row in data] != expected_ids
            or any(row["status"] not in {"OK", "NG"} for row in data)
            or result.returncode != int(bool(failures))
        ):
            print(f"{script} 未正常完成，当前记录不能作为完整验收结果。", file=sys.stderr)
            return 2
        totals.append((prefix, size, len(failures)))

    total = sum(size for _, size, _ in totals)
    failed = sum(count for _, _, count in totals)
    for prefix, size, count in totals:
        print(f"{prefix} 组共 {size} 项，OK {size - count} 项，NG {count} 项。")
    print(f"合计 {total} 项，OK {total - failed} 项，NG {failed} 项。结果目录 {out}")
    return int(bool(failed))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"验收未完成，{exc}", file=sys.stderr)
        sys.exit(2)
