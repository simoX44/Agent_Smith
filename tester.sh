#!/bin/bash

cd moulinette
for task_id in {1..200}; do

    if [ -f "../cache/mbpp_solution/task_${task_id}_solution.json" ]; then
        echo "
        Running task ${task_id}..."
        
        # # 1. Run agent from root
        # uv run python -m agent_mbpp \
        #     --task-file "cache/mbpp_tasks/task_${task_id}.json" \
        #     --output "cache/mbpp_solution/task_${task_id}_solution.json" \
        #     --model-name "qwen/qwen3.8-27b" \
        #     --provider-url "https://api.groq.com/openai/v1"
        
        
        # Run validation from the root using relative paths or pushd/popd
        uv run moulinette_eval validate mbpp \
            "../cache/mbpp_tasks/task_${task_id}.json" \
            "../cache/mbpp_solution/task_${task_id}_solution.json"
        sleep 5
    fi
done