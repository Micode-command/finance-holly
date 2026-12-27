#!/usr/bin/env bash
# commit 前的檢查：三項同時跑，任何一項沒過就擋下
cd "$(dirname "$0")/.." || exit 1
.venv/bin/python -m pytest tests -q & a=$!
(cd web && ./node_modules/.bin/tsc --noEmit) & b=$!
(cd web && ./node_modules/.bin/eslint .) & c=$!
ok=0; for p in $a $b $c; do wait "$p" || ok=1; done
[ $ok = 0 ] && echo "檢查全部通過" || echo "檢查沒過：照上面的訊息修正後再 commit"
exit $ok
