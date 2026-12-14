#!/usr/bin/env bash
# 只模拟 SSH 边界，在临时目录中执行真实的 git bundle、拆包、校验和重组。
set -euo pipefail
script="$PWD/scripts/deploy_upload.sh"
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export sandbox
cd "$sandbox"
mkdir server runner
ssh-keygen -q -t ecdsa -N '' -f host
export SSH_HOST=localhost SSH_PORT=22 SSH_USER=test SSH_KEY=dummy
export SSH_FINGERPRINT
SSH_FINGERPRINT=$(ssh-keygen -lf host.pub | awk '{print $2}')
ssh-keyscan() {
  echo '# localhost:22 SSH-2.0-OpenSSH_9.9'
  echo
  echo 'localhost ssh-ed25519 invalid'
  echo "localhost $(cut -d' ' -f1,2 "$sandbox/host.pub")"
}
ssh() {
  local cmd=${!#}
  echo "$cmd" >> "$sandbox/log"
  if [[ "$cmd" == *'git rev-parse HEAD'* ]]; then
    echo "登录提示"
    echo "MBZ_HEAD=$base"
    echo "Successfully executed commands"
    return
  fi
  if [[ "$cmd" == *"cat > 'part-00000'"* ]]; then
    if [[ ${corrupt:-} == yes ]]; then
      # 模拟传输成功返回，但收到的文件被截断。
      bash -c "${cmd//\/opt\/mbz/$sandbox/server}" </dev/null
      return
    fi
    if mkdir "$sandbox/interrupt" 2>/dev/null; then return 1; fi
  fi
  bash -c "${cmd//\/opt\/mbz/$sandbox/server}"
}
export -f ssh-keyscan ssh

cd runner
git init -q
git config user.name test
git config user.email test@example.invalid
export base GITHUB_SHA GITHUB_RUN_ID=1 GITHUB_RUN_ATTEMPT=1
base=$(git commit-tree "$(git mktree </dev/null)" -m base)
echo change > code
git add code
GITHUB_SHA=$(git commit-tree "$(git write-tree)" -p "$base" -m target)
git update-ref HEAD "$GITHUB_SHA"
mkdir -p frontend/dist
head -c 5M /dev/urandom > frontend/dist/asset
(cd frontend/dist && sha256sum asset > ../dist.sha256)

bash "$script"
stage="$sandbox/server/.deploy-1-1"
git bundle list-heads "$stage/deploy.bundle" | grep -Fx "$GITHUB_SHA HEAD"
grep -aFq -- "-$base " "$stage/deploy.bundle"
(cd "$stage/frontend/dist" && sha256sum -c ../dist.sha256)
test "$(grep -c "cat > 'part-00000'" "$sandbox/log")" = 2
test "$(grep -c "cat > 'part-00001'" "$sandbox/log")" = 1

GITHUB_RUN_ATTEMPT=2 base=$GITHUB_SHA bash "$script"
test ! -e "$sandbox/server/.deploy-1-2/deploy.bundle"
test -s "$sandbox/server/.deploy-1-2/frontend/dist/asset"

export GITHUB_RUN_ATTEMPT=3
if SSH_FINGERPRINT=wrong bash "$script" >result; then exit 1; fi
grep -q '指纹不匹配' result
if base=invalid bash "$script" >result; then exit 1; fi
grep -q '无法确定服务器版本' result
test ! -e "$sandbox/server/.deploy-1-3"
if corrupt=yes bash "$script" >result 2>&1; then exit 1; fi
grep -q 'part-00000 第 3 次上传失败' result
test ! -e "$sandbox/server/.deploy-1-3"
test -s "$stage/frontend/dist/asset"
echo "SSH 增量上传及失败保护检查通过"
