#!/bin/bash

ITERATIONS=${1:-5}  # Default to 5 iterations if not provided

for ((i=1; i<=ITERATIONS; i++)); do
  echo "--- Running iteration $i / $ITERATIONS ---"
  
  # Corrected output redirection to capture both stdout and stderr into the log
  ./exams/exam_mbpp.sh --student-path . --moulinette-path moulinette --env-file .env --model-name "qwen/qwen3.8-27b" --provider-url "https://api.groq.com/openai/v1"
done