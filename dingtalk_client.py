"""钉钉客户端"""
import os
import requests
import hmac
import hashlib
import base64
from loguru import logger
from config import Config


class DingtalkClient:
    def __init__(self):
        self.app_key = Config.DINGTALK_APP_KEY
        self.app_secret = Config.DINGTALK_APP_SECRET
        self.agent_id = Config.DINGTALK_AGENT_ID
        self.webhook = os.getenv("DINGTALK_WEBHOOK", "")

    def reload_config(self):
        """重新加载配置"""
        self.app_key = Config.DINGTALK_APP_KEY
        self.app_secret = Config.DINGTALK_APP_SECRET
        self.agent_id = Config.DINGTALK_AGENT_ID
        self.webhook = os.getenv("DINGTALK_WEBHOOK", "")

    def verify_sign(self, timestamp, sign):
        """验证钉钉回调签名"""
        if not self.app_secret:
            return True

        string_to_sign = f"{timestamp}\n{self.app_secret}"
        hmac_code = hmac.new(
            self.app_secret.encode('utf-8'),
            string_to_sign.encode('utf-8'),
            digestmod=hashlib.sha256
        ).digest()
        computed_sign = base64.b64encode(hmac_code).decode('utf-8')
        return computed_sign == sign

    def send_message(self, webhook_url, content):
        """发送消息到钉钉"""
        try:
            url = webhook_url or self.webhook
            data = {
                'msgtype': 'text',
                'text': {
                    'content': content
                }
            }
            response = requests.post(url, json=data, timeout=10)
            if response.status_code == 200:
                logger.info("钉钉消息发送成功")
                return True
            else:
                logger.error(f"钉钉消息发送失败: {response.text}")
                return False
        except Exception as e:
            logger.error(f"钉钉消息发送异常: {e}")
            return False

    def parse_message(self, body):
        """解析钉钉回调消息"""
        return {
            'msgId': body.get('msgId', ''),
            'text': (body.get('text', {}).get('content', '') or '').strip(),
            'senderId': body.get('senderStaffId', ''),
            'senderNick': body.get('senderNick', ''),
            'conversationId': body.get('conversationId', ''),
            'isGroup': body.get('conversationType') == '2',
            'sessionWebhook': body.get('sessionWebhook', '')
        }
