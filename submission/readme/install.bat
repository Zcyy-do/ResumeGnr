@echo off
setlocal

set "ROOT=%~dp0..\project"
cd /d "%ROOT%"

python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

if not exist .env copy .env.example .env >nul

echo 安装完成。启动命令：
echo   cd project ^&^& .venv\Scripts\activate ^&^& python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

rem 可选能力，按需取消注释：
rem pip install pytesseract pdf2image
rem pip install psycopg[binary]

endlocal
