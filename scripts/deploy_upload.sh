#!/usr/bin/env bash
# 在 runner 的仓库根目录执行。服务器只需 SSH、Git 和常规 Linux 工具。
set -euo pipefail
[[ "$GITHUB_RUN_ID" =~ ^[0-9]+$ && "$GITHUB_RUN_ATTEMPT" =~ ^[0-9]+$ ]]
stage="/opt/mbz/.deploy-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
printf '%s\n' "$SSH_KEY" | tr -d '\r' > "$tmp/key"
unset SSH_KEY
chmod 600 "$tmp/key"

# 只信任与仓库指纹匹配的那一把公钥，兼容服务器同时提供 ECDSA 和 Ed25519。
ssh-keyscan -T 15 -p "$SSH_PORT" -t ecdsa,ed25519,rsa "$SSH_HOST" > "$tmp/keys"
while read -r host type key _; do
  # 部分 OpenSSH 版本会把服务端版本注释写到标准输出。只处理可解析的公钥。
  case "$type" in
    ssh-ed25519|ecdsa-sha2-*|ssh-rsa) ;;
    *) continue ;;
  esac
  printf '%s %s\n' "$type" "$key" > "$tmp/candidate.pub"
  if ! fingerprint=$(ssh-keygen -E sha256 -lf "$tmp/candidate.pub" 2>/dev/null | awk '{print $2}'); then
    continue
  fi
  if [[ "$fingerprint" == "$SSH_FINGERPRINT" ]]; then
    printf '%s %s %s\n' "$host" "$type" "$key" > "$tmp/known_hosts"
    break
  fi
done < "$tmp/keys"
test -s "$tmp/known_hosts" || { echo "::error::SSH 主机指纹不匹配"; exit 1; }

remote() {
  ssh -F /dev/null -T -p "$SSH_PORT" -i "$tmp/key" -o IdentitiesOnly=yes \
    -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
    -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null \
    -o UserKnownHostsFile="$tmp/known_hosts" "$SSH_USER@$SSH_HOST" "$@"
}

# 只解析带标记的版本行，避免登录提示导致误传完整历史。
reply=$(remote '
  set -e
  cd /opt/mbz
  if test -s frontend/dist/index.html && ! curl -fsS --max-time 5 http://127.0.0.1:8081/ >/dev/null; then
    # 预检只是兜底，不能挡住本次部署：缺配置或重建失败时继续上传，由服务器步骤
    # 更新代码后统一重建（缺配置时 Docker 会把 bind mount 源路径建成同名目录）。
    if test -f nginx/default.conf; then
      docker compose up -d --no-deps --force-recreate nginx >&2 || true
    fi
  fi
  git rev-parse HEAD | sed "s/^/MBZ_HEAD=/"
')
base=$(printf '%s\n' "$reply" | sed -nE 's/^MBZ_HEAD=([0-9a-f]{40})$/\1/p')
[[ "$base" =~ ^[0-9a-f]{40}$ ]] || { echo "::error::无法确定服务器版本"; exit 1; }
git merge-base --is-ancestor "$base" HEAD || {
  echo "::error::服务器版本 $base 不在目标提交历史中，停止上传"
  exit 1
}
files=(frontend/dist frontend/dist.sha256)
if [[ "$base" != "$GITHUB_SHA" ]]; then
  git bundle create "$tmp/deploy.bundle" HEAD "^$base"
  git bundle verify "$tmp/deploy.bundle"
  files+=(-C "$tmp" deploy.bundle)
else
  echo "服务器已在目标提交，跳过代码包"
fi

# 大课件分块走独立的 SSH 连接。失败只重传该块，校验全部通过后才解包。
tar -czf - "${files[@]}" | split -b 4M -d -a 5 - "$tmp/part-"
parts=("$tmp"/part-*)
du -ch "${parts[@]}" | tail -1
echo "共 ${#parts[@]} 块，最多并发 4 块"
remote "mkdir -m 700 '$stage'"
upload_part() {
  local file=$1 name=${1##*/} digest attempt
  digest=$(sha256sum "$file" | cut -d' ' -f1)
  for attempt in 1 2 3; do
    if remote "cd '$stage' && cat > '$name' && echo '$digest  $name' | sha256sum --quiet -c -" < "$file"; then
      echo "$name 上传并校验通过"
      return 0
    fi
    echo "$name 第 $attempt 次上传失败" >&2
  done
  return 1
}
export tmp stage
export -f remote upload_part
if ! printf '%s\0' "${parts[@]}" | xargs -0 -n1 -P4 bash -euo pipefail -c 'upload_part "$1"' _ ||
   ! remote "cd '$stage' && cat part-* | tar -xzf - && rm -- part-*"; then
  # 本次运行独占刚创建的目录。断线时清理也可能失败，不掩盖上传错误。
  remote "rm -rf -- '$stage'" || echo "::warning::未能清理 $stage"
  exit 1
fi
