#!/usr/bin/env bash
# Render a text file with every English Kokoro voice into out/kokoro/<voice>.wav
set -euo pipefail
# Keep the Mac awake for exactly as long as this script runs.
[ -z "${AWAKE_ID:-}" ] && command -v awake >/dev/null && exec awake run "$(basename "$0" .sh)" -- "$0" "$@"
cd "$(dirname "$0")/.."
TEXT_FILE="${1:-samples/elasticsearch.txt}"
OUT=out/kokoro
mkdir -p "$OUT"
VOICES=(af_alloy af_aoede af_bella af_heart af_jessica af_kore af_nicole af_nova af_river af_sarah af_sky
        am_adam am_echo am_eric am_fenrir am_liam am_michael am_onyx am_puck am_santa
        bf_alice bf_emma bf_isabella bf_lily bm_daniel bm_fable bm_george bm_lewis)
for v in "${VOICES[@]}"; do
  lang="${v:0:1}"   # a = American, b = British
  echo "== $v"
  uv run python -m mlx_audio.tts.generate --model mlx-community/Kokoro-82M-bf16 \
    --voice "$v" --lang_code "$lang" --text "$(cat "$TEXT_FILE")" \
    --output_path "$OUT" --file_prefix "$v" --join_audio >/dev/null 2>&1 || echo "FAILED $v"
done
echo "done: $(ls "$OUT" | wc -l) files in $OUT"
