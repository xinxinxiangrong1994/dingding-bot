"""Codex API 客户端"""
import re
import requests
import json
from loguru import logger
from config import Config


class CodexClient:
    def __init__(self):
        self.api_key = Config.OPENAI_API_KEY
        self.base_url = Config.OPENAI_BASE_URL
        self.model = Config.OPENAI_MODEL

    def reload_config(self):
        """重新加载配置"""
        self.api_key = Config.OPENAI_API_KEY
        self.base_url = Config.OPENAI_BASE_URL
        self.model = Config.OPENAI_MODEL

    def chat(self, prompt, system_prompt="你是一个企业内部智能客服助手。", history=None, log_prompt=False):
        """调用 Codex Responses API

        Args:
            prompt: 当前用户消息
            system_prompt: 系统提示词
            history: 历史对话列表，每项为 {'message': ..., 'reply': ...}
        """
        try:
            # 构建消息数组：历史 + 当前问题
            input_messages = []
            if history:
                for h in history:
                    input_messages.append({'role': 'user', 'content': h['message']})
                    input_messages.append({'role': 'assistant', 'content': h['reply']})
            input_messages.append({'role': 'user', 'content': prompt})

            if log_prompt:
                logger.info(f"[Prompt日志] === instructions ===\n{system_prompt}")
                logger.info(f"[Prompt日志] === input_messages ===")
                for msg in input_messages:
                    logger.info(f"  [{msg['role']}] {msg['content']}")

            response = requests.post(
                f'{self.base_url}/responses',
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': self.model,
                    'instructions': system_prompt,
                    'input': input_messages,
                    'temperature': 0.3,
                },
                timeout=60
            )

            if response.status_code == 200:
                return self._parse_response(response)
            else:
                logger.error(f"Codex API 错误: {response.status_code} {response.text}")
                return None

        except Exception as e:
            logger.error(f"Codex API 调用失败: {e}")
            return None

    def _parse_response(self, response):
        """解析响应（兼容 JSON 和 SSE 格式）"""
        response.encoding = 'utf-8'
        try:
            data = response.json()
            text = data['output'][0]['content'][0]['text'].strip()
            return self._clean_reply(text)
        except (json.JSONDecodeError, KeyError, IndexError):
            pass

        # SSE 流式响应
        text = ""
        for line in response.text.split('\n'):
            if line.startswith('data: '):
                try:
                    d = json.loads(line[6:])
                    if d.get('type') == 'response.output_text.delta':
                        text += d.get('delta', '')
                except json.JSONDecodeError:
                    continue
        return self._clean_reply(text.strip()) if text else None

    def _clean_reply(self, text):
        """清洗模型回复：去掉末尾乱标点、多余符号"""
        if not text:
            return text
        # 去掉末尾孤立的括号、方括号、点号等垃圾字符
        text = re.sub(r'[\[【\(（]\s*[.。,，;；\s]*$', '', text)
        text = re.sub(r'[.。]{2,}$', '', text)
        # 去掉末尾句号（用户要求禁止句号结尾）
        text = text.rstrip('。.')
        # 去掉首尾空白
        return text.strip()

    def test_connection(self):
        """测试 API 连接"""
        try:
            result = self.chat("test", "回复ok即可")
            return result is not None and len(result) > 0
        except Exception:
            return False
