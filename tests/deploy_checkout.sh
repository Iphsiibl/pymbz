#!/usr/bin/env bash
# 用临时 Git 仓库重放配置未变化的连续部署和失败后的重试。
set -euo pipefail
script="$PWD/scripts/deploy_checkout.sh"
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
cd "$sandbox"
git init -q -b main
git config user.name test
git config user.email test@example.invalid
git config core.autocrlf false
config=nginx/default.conf
mkdir nginx
echo keep > .env
git commit -qm base --allow-empty
base=$(git rev-parse HEAD)
echo original > "$config"
git add "$config"
git commit -qm config
first=$(git rev-parse HEAD)
git commit -qm unrelated --allow-empty
second=$(git rev-parse HEAD)
echo updated > "$config"
git commit -qam update
third=$(git rev-parse HEAD)
git rm -q "$config"
git commit -qm missing
missing=$(git rev-parse HEAD)

deploy() {
  bash "$script" "$1"
  test "$(git rev-parse HEAD)" = "$1"
  test "$(git rev-parse origin/main)" = "$1"
  git show "$1:$config" | cmp - "$config"
  git diff --exit-code HEAD -- "$config"
  grep -qx keep .env
}
reject() {
  if bash "$script" "$1" >failure.log 2>&1; then
    echo "错误地接受了不安全的配置路径或提交"
    exit 1
  fi
  grep -q '::error::' failure.log
}

git checkout -q -B main "$base"
mkdir -p "$config"
deploy "$first"
deploy "$second"
# 失败部署已经更新 HEAD，却留下了被删除的配置。下一次推送必须能自愈。
git checkout -q -B main "$first"
rm "$config"
deploy "$second"
rm "$config"
deploy "$second"
rm "$config"
mkdir "$config"
deploy "$second"
deploy "$third"
reject "$missing"
test "$(git rev-parse HEAD)" = "$third"
grep -qx updated "$config"

git checkout -q -B main "$base"
mkdir -p "$config"
echo keep > "$config/local"
reject "$first"
grep -qx keep "$config/local"
rm "$config/local"
rmdir "$config"
echo local > "$config"
reject "$first"
grep -qx local "$config"
echo original > "$config"
deploy "$first"
echo "Nginx 配置切换、缺失恢复、同版本重试与失败保护检查通过"
