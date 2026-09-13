#!/bin/sh
# Waits for the ollama server (a separate container, reached via OLLAMA_HOST)
# to come up, then pulls the configured model. Run as a one-shot init
# container in docker-compose.yml — gateway waits on this completing
# successfully before it starts.
set -e

MODEL="${OLLAMA_MODEL:-llama3.1:8b}"

echo "Waiting for Ollama server at ${OLLAMA_HOST:-localhost:11434}..."
until ollama list >/dev/null 2>&1; do
  sleep 2
done

echo "Pulling model: $MODEL"
ollama pull "$MODEL"
echo "Model $MODEL is ready."
