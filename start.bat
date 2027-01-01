@echo off
cd /d "%~dp0backend"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
pip install -q -r requirements.txt || goto :fail
if not exist .env python -c "import secrets,pathlib;p=pathlib.Path(\".env.example\").read_text();pathlib.Path(\".env\").write_text(p.replace(\"CHANGE_ME_BEFORE_DEPLOYMENT\",secrets.token_urlsafe(48)))"
start "InternProof API" cmd /k uvicorn app.main:app --reload
cd /d "%~dp0frontend"
call npm install || goto :fail
start "" http://localhost:5173
call npm run dev
goto :eof
:fail
echo Setup failed. Copy the error above.
pause
