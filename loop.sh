#!/bin/bash

ITERATIONS=100

# Create the log directory once before starting the loop
mkdir -p loop_dir

for ((i=1; i<=ITERATIONS; i++)); do
  echo "--- Running iteration $i / $ITERATIONS ---"
  
  # Corrected output redirection to capture both stdout and stderr into the log
  ./exams/exam_mbpp.sh --student-path . --moulinette-path moulinette --env-file .env --model-name "qwen/qwen3.8-27b" --provider-url "https://openrouter.ai/api/v1" > "loop_dir/test_$i.log" 2>&1
done