@echo off
title SmartRoomMatch Backend — 30%%
echo ==========================================
echo   SmartRoomMatch Backend  (30%% Milestone)
echo   http://127.0.0.1:8000
echo   API Docs: http://127.0.0.1:8000/docs
echo ==========================================
echo.

:: Activate virtual environment
call venv\Scripts\activate

:: Copy .env.example to .env if it doesn't exist yet
if not exist .env (
    copy .env.example .env
    echo Created .env from .env.example — add your GEMINI_API_KEY if needed.
    echo.
)

:: Run the server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
