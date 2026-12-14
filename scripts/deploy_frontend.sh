#!/usr/bin/env bash
# 在 compose 项目根目录执行。暂存目录和线上目录必须位于同一文件系统。
set -euo pipefail
src=${1:?missing staged dist}
live=${2:?missing live dist}
base="http://127.0.0.1:${MBZ_HTTP_PORT:-8081}"
test -s "$src/index.html"
mapfile -t assets < <(grep -oE '/assets/[a-zA-Z0-9_.-]+\.(js|css)"' "$src/index.html" | tr -d '"')
(( ${#assets[@]} > 0 )) || { echo "首页没有入口资源"; exit 1; }
for path in "${assets[@]}"; do
  test -s "$src$path" || { echo "缺少资源 $path"; exit 1; }
done

# 保留挂载目录和旧页面引用的资源，最后原子替换入口。
chmod -R a+rX "$src"
mkdir -p "$live"
chmod a+rx "$live"
mv "$src/index.html" "$src/../index.html"
cp -R "$src/." "$live/"
mv -f "$src/../index.html" "$live/index.html"

# 重新解析 backend 地址，并修复旧部署遗留的无效挂载。
docker compose up -d --no-deps --force-recreate nginx
fetch() {
  curl -fsS --max-time 4 "$base$1"
}
for i in {1..30}; do
  if fetch /api/v1/health >/dev/null && fetch / | cmp -s - "$live/index.html"; then
    for path in "${assets[@]}"; do
      fetch "$path" | cmp -s - "$src$path" || { echo "线上资源校验失败 $path"; exit 1; }
    done
    echo "首页、入口资源与 API 检查通过"
    exit 0
  fi
  echo "等待服务就绪 ($i/30)"
  sleep 5
done
echo "::error::首页或 API 检查失败"
exit 1
