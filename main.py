"""主启动入口"""
from gui import DingtalkGUI
from loguru import logger

if __name__ == '__main__':
    logger.info("启动钉钉智能客服系统")
    app = DingtalkGUI()
    app.run()
