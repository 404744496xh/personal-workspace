@echo off
rem Local MinIO for personal-workspace attachments.
rem Data directory: server\data\minio; S3 API 127.0.0.1:9000, console 127.0.0.1:9001.
rem Keep this file ASCII and CRLF: cmd.exe reads batch files as GBK.
setlocal
set MINIO_ROOT_USER=minioadmin
set MINIO_ROOT_PASSWORD=minioadmin123
set DATA_DIR=%~dp0..\data\minio
if not exist "%DATA_DIR%" mkdir "%DATA_DIR%"
"D:\DevEnv\FlyEnv-Data\env\minio\minio.exe" server "%DATA_DIR%" --address 127.0.0.1:9000 --console-address 127.0.0.1:9001
