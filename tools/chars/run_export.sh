#!/bin/bash
# Xuất GLB cho từng nhân vật, lần lượt từng cái (một Blender một lúc, ưu tiên thấp).
#   bash tools/chars/run_export.sh            # tất cả
#   bash tools/chars/run_export.sh eira odin  # chỉ vài nhân vật
HERE="$(cygpath -m "$(cd "$(dirname "$0")" && pwd)")"
ROOT="$(cygpath -m "$(cd "$HERE/../../.." && pwd)")"
BL="/c/Program Files/Blender Foundation/Blender 5.1/blender.exe"
LOG="$HERE/logs"; mkdir -p "$LOG"
keys="$@"
[ -z "$keys" ] && keys=$(python -c "import json;print(' '.join(c['key'] for c in json.load(open(r'$HERE/characters.json',encoding='utf8'))['characters']))")
for k in $keys; do
  src=$(python -c "import json;print(next(c['src'] for c in json.load(open(r'$HERE/characters.json',encoding='utf8'))['characters'] if c['key']=='$k'))")
  echo "== $k  $(date +%T)  $src"
  "$BL" -b --factory-startup -t 6 "$ROOT/$src" -P "$HERE/export_char.py" -- "$k" > "$LOG/$k.log" 2>&1
  grep -E "\[char\] (XONG|tam giác)|Error|Traceback" "$LOG/$k.log" | head -5
done
