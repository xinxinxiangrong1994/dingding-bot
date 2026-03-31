"""配置管理模块"""
import os
from pathlib import Path
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

class Config:
    """系统配置"""

    # OpenAI Codex API 配置
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo")

    # 钉钉配置
    DINGTALK_APP_KEY: str = os.getenv("DINGTALK_APP_KEY", "")
    DINGTALK_APP_SECRET: str = os.getenv("DINGTALK_APP_SECRET", "")
    DINGTALK_AGENT_ID: str = os.getenv("DINGTALK_AGENT_ID", "")

    # MySQL数据库配置
    DB_HOST: str = os.getenv("DB_HOST", "localhost")
    DB_PORT: str = os.getenv("DB_PORT", "3306")
    DB_USER: str = os.getenv("DB_USER", "root")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
    DB_NAME: str = os.getenv("DB_NAME", "dingtalk_ai")

    # 服务器配置
    SERVER_PORT: int = int(os.getenv("SERVER_PORT", "3002"))

    @classmethod
    def validate(cls) -> bool:
        """验证必要配置是否完整"""
        if not cls.OPENAI_API_KEY:
            logger.error("错误: 请设置 OPENAI_API_KEY")
            return False
        return True
