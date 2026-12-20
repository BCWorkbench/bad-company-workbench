@echo off
rem Double-click to publish the newest Bad Company Workbench version on GitHub.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Publish Release.ps1"
