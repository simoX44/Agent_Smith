#!/bin/bash

ITERATIONS=10

for ((i=1; i<=ITERATIONS; i++)); do
  echo "--- Running iteration $i / $ITERATIONS ---"
  ./exams/exam_mbpp.sh --student-path . --moulinette-path moulinette --env-file .env --model-name "qwen/qwen3.8-27b" --provider-url "https://openrouter.ai/api/v1"
done