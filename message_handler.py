"""消息处理模块"""
from loguru import logger
from agent_manager import AgentManager
from dingtalk_client import DingtalkClient
from db_manager import DBManager


class MessageHandler:
    def __init__(self, db: DBManager = None):
        self.db = db or DBManager()
        self.agent_manager = AgentManager(self.db)
        self.dingtalk = DingtalkClient()

    def handle_message(self, message_data):
        """处理钉钉消息"""
        try:
            msg = self.dingtalk.parse_message(message_data)

            if not msg['text']:
                logger.warning("收到空消息，跳过处理")
                return None

            logger.info(f"收到消息: {msg['senderNick']} - {msg['text']}")

            # 自动更新用户画像中的姓名
            if msg.get('senderId'):
                self.db.save_user_profile(
                    msg['senderId'], user_name=msg.get('senderNick', ''))

            # 路由分类 + Agent 回复（带用户上下文记忆）
            intent_id, intent_name, reply = self.agent_manager.get_reply(
                msg['text'], user_id=msg['senderId'])

            logger.info(f"路由结果: [{intent_id}] {intent_name}")

            if not reply:
                logger.error("Agent 返回空回复")
                return None

            # 保存对话记录（含分类信息）
            self.db.save_conversation(
                msg['senderId'],
                msg['senderNick'],
                msg['text'],
                reply,
                category=intent_name,
            )

            # 发送回复
            self.dingtalk.send_message(msg['sessionWebhook'], reply)

            logger.info(f"回复成功: {reply[:50]}...")
            return reply

        except Exception as e:
            logger.error(f"消息处理失败: {e}")
            return None
