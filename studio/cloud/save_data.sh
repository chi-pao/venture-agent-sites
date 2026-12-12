#!/usr/bin/env bash
# データ用の非公開リポジトリに、今の記録を保存して送る。何も変わっていなければ何もしない。
# 使い方: save_data.sh <データのフォルダー> "<ひとこと>"
set -u
dir="$1"; msg="${2:-スタジオの記録}"
cd "$dir" || exit 0
git add -A >/dev/null 2>&1
if git diff --cached --quiet; then
  exit 0
fi
# 取り込み直し（rebase）でもコミットを作り直すので、名前はここで全部に効かせる。
# 2026-12-12：commit だけに名前を付けていたため、ぶつかった時の取り込み直しが「名前がない」で毎回失敗していた。
export GIT_AUTHOR_NAME=venture-studio GIT_AUTHOR_EMAIL=venture-studio@users.noreply.github.com
export GIT_COMMITTER_NAME=venture-studio GIT_COMMITTER_EMAIL=venture-studio@users.noreply.github.com
git commit -q -m "$msg $(TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M')" || exit 0
# 2026-12-10・12-11 の21時：パソコンが ROOM の記録を1分おきに送っていて、3回ではぶつかり負けた。
# 間をあけながら8回まで送り直す（合わせて約2分半）。
for i in 1 2 3 4 5 6 7 8; do
  if git push -q origin HEAD:main 2>/dev/null; then exit 0; fi
  sleep $((i * 5))
  # 手元（オーナーの判断など）で先に変わっていたら、取り込んでから送り直す（同じ所がぶつかったらクラウド側を優先）
  git pull -q --rebase --autostash -X theirs origin main 2>/dev/null || { git rebase --abort 2>/dev/null; break; }
done
echo "データの保存に失敗しました（次の保存でもう一度送ります）"
exit 0
