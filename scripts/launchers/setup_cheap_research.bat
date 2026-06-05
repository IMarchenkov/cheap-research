@echo off
title cheap-research setup

rem Path of this .bat is %~dp0. setup_keys.py lives one level up in scripts\.
set SCRIPT="%~dp0..\setup_keys.py"

rem Prefer the Windows py launcher (handles multiple Python installs); fall back to python.
where py >nul 2>nul
if %errorlevel% equ 0 (
    py -3 %SCRIPT%
) else (
    where python >nul 2>nul
    if %errorlevel% equ 0 (
        python %SCRIPT%
    ) else (
        echo.
        echo Python 3 is not installed or not on PATH.
        echo Install it from https://www.python.org/downloads/ and re-run this file.
        echo.
    )
)

echo.
pause
