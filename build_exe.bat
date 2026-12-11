@echo off
chcp 65001 >nul
title PDF连续编号转换器 - 打包
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --clean --windowed --onefile --name PDF连续编号转换器 app.py
echo.
echo 打包完成。EXE 位于 dist 文件夹。
pause
