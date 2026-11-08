#!/bin/bash


echo "
Running task ${1}..."

# 1. Run agent from root
uv run python -m agent_mbpp \
    --task-file "cache/mbpp_tasks/task_${1}.json" \
    --output "cache/mbpp_solution/task_${1}_solution.json" \
    --model-name "${2}" \
    --provider-url "https://api.groq.com/openai/v1"


# Run validation
cd moulinette
uv run moulinette_eval validate mbpp \
    "../cache/mbpp_tasks/task_${1}.json" \
    "../cache/mbpp_solution/task_${1}_solution.json"