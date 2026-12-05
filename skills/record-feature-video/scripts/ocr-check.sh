#!/usr/bin/env bash
# Usage: ocr-check.sh <names.json> <clip.mp4>...
# Reads a frame every 0.5 s with tesseract and lists the frames that still show a real name,
# using the "ocr" regex of the name map. Exits nonzero on any hit or incomplete scan.
set -euo pipefail
if [ "$#" -lt 2 ]; then
  echo "Usage: ocr-check.sh <names.json> <clip.mp4>..." >&2
  exit 2
fi
PATTERN=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["ocr"])' "$1"); shift
WORK=$(mktemp -d "${TMPDIR:-/tmp}/ocr-check.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
leaks=0
for clip in "$@"; do
  name=$(basename "$clip" .mp4); dir=$(mktemp -d "$WORK/clip.XXXXXX")
  ffmpeg -v error -xerror -i "$clip" -vf "fps=2,scale=2880:-1" "$dir/f%05d.png"
  if [ ! -f "$dir/f00001.png" ]; then
    echo "No frames extracted from $clip" >&2
    exit 1
  fi
  hits=0
  frames=("$dir"/f*.png)
  for f in "${frames[@]}"; do
    if ! ocr_text=$(tesseract "$f" - --psm 11 2>"$dir/tesseract.log"); then
      cat "$dir/tesseract.log" >&2
      exit 1
    fi
    if grep -i -q -E -- "$PATTERN" <<< "$ocr_text"; then
      hits=$((hits + 1)); echo "  leak: $name at $(( (10#$(basename "$f" .png | tr -d f) - 1) / 2 )) s"
    elif [ "$?" -ne 1 ]; then
      exit 2
    fi
  done
  echo "$name: ${#frames[@]} frames, $hits with a real name"
  leaks=$((leaks + hits))
done
[ "$leaks" -eq 0 ]
