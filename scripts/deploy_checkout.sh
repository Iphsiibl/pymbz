#!/usr/bin/env bash
# 在服务器仓库根目录执行。只修复 Nginx 的文件挂载点，保留其他本地文件。
set -euo pipefail
target=${1:?missing target commit}
config=nginx/default.conf

fail() { echo "::error::$*" >&2; exit 1; }

# 先检查目标提交，防止缺失、空文件或符号链接替换当前可用配置。
[[ $(git ls-tree "$target" -- "$config") == "100644 blob "* ]] &&
  [[ $(git cat-file -s "$target:$config") -gt 0 ]] ||
  fail "目标提交缺少有效的 $config，已停止部署"

[[ ! -L nginx && ! -L "$config" ]] || fail "配置路径是符号链接，已停止部署"
if [[ -d "$config" ]]; then
  # Docker 在源文件缺失时可能创建同名空目录，绝不递归删除。
  rmdir -- "$config" || fail "无法安全移除 $config 空目录"
fi

# checkout 在两个提交的配置相同时会保留工作区删除状态。
# 对手工补回的未跟踪文件，仅在内容与目标一致时接管。
if [[ -f "$config" ]] && ! git ls-files --error-unmatch -- "$config" >/dev/null 2>&1; then
  [[ $(git hash-object "$config") == "$(git rev-parse "$target:$config")" ]] ||
    fail "未跟踪的 $config 与目标不同，请先核对"
  git add -- "$config"
fi
git checkout -B main "$target"
if [[ ! -e "$config" ]]; then
  git restore --source=HEAD --staged --worktree -- "$config"
fi
[[ -f "$config" && -s "$config" ]] && git diff --quiet HEAD -- "$config" ||
  fail "服务器 $config 缺失或与目标提交不一致"

git update-ref refs/remotes/origin/main "$target"
echo "代码已更新到 $(git rev-parse --short HEAD)"
