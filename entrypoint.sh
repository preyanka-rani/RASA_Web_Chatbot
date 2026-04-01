#!/bin/sh

set -eu

LATEST_MODEL_FILE="/tmp/latest_model_path"
RASA_PID=""

cleanup() {
  if [ -n "$RASA_PID" ] && kill -0 "$RASA_PID" 2>/dev/null; then
    kill "$RASA_PID"
    wait "$RASA_PID" 2>/dev/null || true
  fi
}

trap cleanup INT TERM

refresh_and_train_model() {
  echo "[$(date)] Starting data refresh and training"

  python3 actions/data_fetch.py

  mkdir -p models
  rasa train

  latest_model=$(ls -1t models/*.tar.gz 2>/dev/null | head -n 1 || true)
  if [ -z "$latest_model" ]; then
    echo "[$(date)] ERROR: No trained model found in models/"
    return 1
  fi

  latest_model_file=$(basename "$latest_model")
  # Keep only the newest model archive to avoid model folder bloat.
  find models -maxdepth 1 -type f -name '*.tar.gz' ! -name "$latest_model_file" -delete

  echo "$latest_model" > "$LATEST_MODEL_FILE"
  echo "[$(date)] Training complete. Latest model: $latest_model"
}

reload_model() {
  model_path="$1"
  echo "[$(date)] Reloading model in running Rasa server: $model_path"

  python3 - "$model_path" <<'PY'
import json
import sys

import requests

model_file = sys.argv[1]
url = "http://127.0.0.1:5005/model"
payload = {"model_file": model_file}

response = requests.put(url, json=payload, timeout=60)
if response.status_code >= 300:
    print(f"Model reload failed ({response.status_code}): {response.text}")
    sys.exit(1)

print(f"Model reload successful ({response.status_code})")
PY
}

refresh_and_train_model

initial_model=$(cat "$LATEST_MODEL_FILE")
echo "[$(date)] Starting Rasa with model: $initial_model"
rasa run --enable-api --model "$initial_model" -i 0.0.0.0 -p 5005 &
RASA_PID=$!

last_run_date=""

while kill -0 "$RASA_PID" 2>/dev/null; do
  dhaka_time=$(TZ="Asia/Dhaka" date +"%H:%M")
  dhaka_date=$(TZ="Asia/Dhaka" date +"%F")

  if [ "$dhaka_time" = "01:00" ] && [ "$dhaka_date" != "$last_run_date" ]; then
    echo "[$(date)] Scheduled model update at 01:00 Asia/Dhaka"

    if refresh_and_train_model; then
      new_model=$(cat "$LATEST_MODEL_FILE")
      if ! reload_model "$new_model"; then
        echo "[$(date)] WARNING: New model trained but live reload failed. Rasa keeps previous model."
      fi
    else
      echo "[$(date)] WARNING: Scheduled training failed. Rasa keeps previous model."
    fi

    last_run_date="$dhaka_date"
  fi

  sleep 30
done

wait "$RASA_PID"