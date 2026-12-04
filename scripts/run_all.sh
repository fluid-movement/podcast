#!/usr/bin/env bash
# Render the sample text with every model in scripts/compare_models.py, one process per model.
# Resumable: finished files are skipped. Log: out/run_all.log
set -uo pipefail
# Keep the Mac awake for exactly as long as this script runs.
[ -z "${AWAKE_ID:-}" ] && command -v awake >/dev/null && exec awake run "$(basename "$0" .sh)" -- "$0" "$@"
# hf-xet downloads stall silently on this connection; plain HTTP times out and retries instead.
export HF_HUB_DISABLE_XET=1
cd "$(dirname "$0")/.."
TEXT="${1:-samples/elasticsearch.txt}"
MODELS=(qwen3-voicedesign qwen3-customvoice breeze-tts-2 voxcpm2
        vibevoice-realtime vibevoice-1.5b higgs-audio-v3 dia chatterbox-turbo chatterbox)
for m in "${MODELS[@]}"; do
  echo "######## $m  $(date +%H:%M:%S)"
  if uv run python scripts/compare_models.py "$m" "$TEXT" 2>&1 | grep --line-buffered -vE 'Fetching|it/s\]|FutureWarning|warnings.warn'; then :; fi
  echo "######## $m finished with status ${PIPESTATUS[0]}  $(date +%H:%M:%S)"
done
echo; echo "SUMMARY"; for d in out/*/; do echo "$(ls "$d"*.wav 2>/dev/null | wc -l | tr -d ' ') files  $d"; done
