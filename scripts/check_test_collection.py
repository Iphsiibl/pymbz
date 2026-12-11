"""CI 守卫：确认仓库里的每个测试文件都被 pytest 收集到了。

背景：pytest 的 `testpaths = ["tests"]` 只收集根 tests/ 目录。把测试放到
别处（典型如 `contexts/<领域>/tests/`）会被**静默忽略**——不报错、不提示，
只是这个领域在覆盖率报告里整片 0%，最后表现为「覆盖率不足」，完全看不出
「你的测试根本没跑」（PR #105 就是这样翻车的：197 条用例全过，总覆盖率
61.69% < 80% 门槛）。

这个脚本比对两件事：
  1. 仓库里跟踪的测试文件（`git ls-files` 里匹配 test_*.py 的）
  2. pytest 按当前配置实际收集到的测试文件
两者有差集就报错退出，并列出漏掉的文件。

跑法：python scripts/check_test_collection.py
退出码：0 = 全部收集到；1 = 有测试文件没被收集（CI 应红）。
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 仓库里任何位置的测试文件都算数（不限于 tests/），这样才能发现放错位置的测试
TEST_FILE_RE = re.compile(r"(^|/)test_[^/]*\.py$")
# pytest -q --collect-only 每行一个 node id，形如 tests/test_api.py::test_health
NODE_ID_RE = re.compile(r"^(\S+::)")
# 短报告里的状态行，形如 "SKIPPED [1] tests/test_x.py:7: 整模块跳过"
REPORT_RE = re.compile(r"^(SKIPPED|ERROR|FAILED|XFAIL|XPASS)\b\s*(?:\[\d+\]\s*)?(\S+)")


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """跑子进程并固定用 UTF-8 解码。

    Windows 上默认编码是 GBK，pytest 输出里的中文（跳过原因等）会让
    UnicodeDecodeError 把整个检查搞崩——那才是真正的「偶发红」。
    """
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )


def _git(*args: str) -> list[str]:
    proc = _run(["git", *args])
    if proc.returncode != 0:
        print(f"::warning::git {' '.join(args)} 失败：{proc.stderr.strip()}")
        return []
    return proc.stdout.splitlines()


def expected_test_files() -> set[str]:
    """仓库里应该被收集的测试文件：已跟踪的 + 未跟踪但没被 gitignore 的。"""
    files = {p for p in _git("ls-files") if TEST_FILE_RE.search(p)}
    untracked = _git("ls-files", "--others", "--exclude-standard")
    files |= {p for p in untracked if TEST_FILE_RE.search(p)}
    return files


def _pytest_cmd() -> list[str]:
    """用当前解释器跑 pytest。

    不走 PATH 上的 pytest：开发机上 PATH 里可能有另一个环境的 pytest（比如
    conda 的），它跑的是另一套 site-packages，收集结果不可比。CI 里
    sys.executable 就是 setup-python 装的 3.11，与 `run: pytest` 同一个环境。
    """
    return [sys.executable, "-m", "pytest"]


def _normalize(path: str) -> str:
    """统一成 posix 风格路径：node id 用 /，短报告在 Windows 上用 \\。"""
    return path.replace("\\", "/")


def _strip_location(token: str) -> str:
    """从 "tests/a.py::test_x" / "tests\\a.py:7:" 里取出文件路径。"""
    path = token.split("::", 1)[0]
    path = path.rstrip(":")
    path = re.sub(r":\d+$", "", path)
    return _normalize(path)


def collected_test_files() -> tuple[set[str], int, subprocess.CompletedProcess[str]]:
    """按当前 pytest 配置收集一次，返回 (文件集合, 用例数, 进程)。

    文件集合来自两处：
      1. node id（正常收集到用例的文件）
      2. 短报告里的 SKIPPED/ERROR 等状态行——整模块被 pytest.skip(allow_module_level=True)
         跳过时不会产生 node id，但它确实被 pytest 处理过，不能算「没被收集」。
    """
    cmd = [
        *_pytest_cmd(),
        "-o",
        "addopts=",  # 去掉 ini 里的 --cov 等附加参数，收集阶段不需要覆盖率报告
        "--collect-only",
        "-q",
        "-rA",
    ]
    proc = _run(cmd)
    files: set[str] = set()
    cases = 0
    for line in proc.stdout.splitlines():
        node = NODE_ID_RE.match(line)
        if node:
            cases += 1
            files.add(_strip_location(node.group(1)))
            continue
        report = REPORT_RE.match(line)
        if report:
            files.add(_strip_location(report.group(2)))
    return files, cases, proc


def main() -> int:
    expected = expected_test_files()
    files, cases, proc = collected_test_files()

    if proc.returncode != 0:
        # 收集阶段本身就报错（比如某个测试文件 import 失败）：那是 pytest 步骤要报的真问题，
        # 这里不重复报「没被收集」，避免掩盖真实报错。
        print("::warning::pytest 收集阶段本身有报错，跳过完整性检查（pytest 步骤会给出真实报错）")
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-15:]
        for line in tail:
            print(f"  {line}")
        return 0

    missing = sorted(expected - files)
    print(f"仓库内测试文件：{len(expected)} 个")
    print(f"pytest 实际收集：{len(files)} 个文件 / {cases} 个用例")
    if missing:
        print(
            "::error::以下测试文件不在 pytest 的收集范围内，永远不会被执行"
            "（pyproject.toml 的 testpaths 只收 tests/）："
        )
        for path in missing:
            print(f"  - {path}")
        return 1
    print("OK：所有测试文件都被 pytest 收集")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
