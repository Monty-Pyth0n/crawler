@echo off
coverage report -m >> test_logs.txt 2>&1
type test_logs.txt