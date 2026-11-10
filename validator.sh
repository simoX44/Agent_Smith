#!/bin/bash


echo "
Running task ${1}..."

TASK_ID="${1}"

MODEL_NAME="qwen/qwen3.8-27b"
if [ -n "${2}" ]; then
    MODEL_NAME="${2}"
fi

PROVIDER_URL="https://api.groq.com/openai/v1"
if [ -n "${3}" ]; then
    PROVIDER_URL="${3}"
fi


# 1. Run agent from root
uv run python -m agent_mbpp \
    --task-file "cache/mbpp_tasks/task_${TASK_ID}.json" \
    --output "cache/mbpp_solution/task_${TASK_ID}_solution.json" \
    --model-name "${MODEL_NAME}" \
    --provider-url "${PROVIDER_URL}"


# Run validation
cd moulinette
uv run moulinette_eval validate mbpp \
    "../cache/mbpp_tasks/task_${TASK_ID}.json" \
    "../cache/mbpp_solution/task_${TASK_ID}_solution.json"