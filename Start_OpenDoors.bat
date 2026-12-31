@echo off
title OpenDoors Django Server

cd /d C:\Users\hp\OpenDoors

call venv\Scripts\activate.bat

echo.
echo ====================================
echo       OpenDoors Django Server
echo ====================================
echo.
echo Server URL: http://127.0.0.1:8000/
echo.
echo Press CTRL+C to stop the server.
echo.

python manage.py runserver

pause