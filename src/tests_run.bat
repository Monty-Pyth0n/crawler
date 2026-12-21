@echo off
python -m pytest --cov=src  -v >> test_logs.txt 2>&1
type test_logs.txt