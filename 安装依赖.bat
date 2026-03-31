@echo off
chcp 65001
echo 安装依赖...
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
echo 安装完成！
pause
