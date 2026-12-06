@echo off
powershell -NoProfile -Command "Start-Process cmd -ArgumentList '/k', 'title Crawler && python -m src.main' -WindowStyle Normal"