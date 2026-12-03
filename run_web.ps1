# 一键启动本地 Web 服务
# 用法：在项目根目录执行  .\run_web.ps1
Set-Location $PSScriptRoot
& ".\.venv\Scripts\python.exe" -m uvicorn src.application:app --host 127.0.0.1 --port 8000
