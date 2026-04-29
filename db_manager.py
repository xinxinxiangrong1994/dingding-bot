"""数据库管理模块"""
import json
from pathlib import Path
import pymysql
from loguru import logger
from config import Config


class DBManager:
    def __init__(self):
        self.conn = None
        self.connect()
        if self.conn:
            self.init_tables()
            self._seed_if_empty()

    def connect(self):
        """连接数据库"""
        try:
            self.conn = pymysql.connect(
                host=Config.DB_HOST,
                port=int(Config.DB_PORT),
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                database=Config.DB_NAME,
                charset='utf8mb4',
                autocommit=False,
            )
            logger.info("数据库连接成功")
        except Exception as e:
            logger.error(f"数据库连接失败: {e}")

    def _ensure_conn(self):
        """确保数据库连接可用"""
        if self.conn is None:
            self.connect()
        else:
            try:
                self.conn.ping(reconnect=True)
            except Exception:
                self.connect()

    def init_tables(self):
        """初始化数据库表"""
        try:
            cursor = self.conn.cursor()

            # 对话记录表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id VARCHAR(100),
                    user_name VARCHAR(100),
                    message TEXT,
                    reply TEXT,
                    category VARCHAR(50) DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            # 配置表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    `key` VARCHAR(50) UNIQUE,
                    value TEXT
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            # 意图表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS intents (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(50) NOT NULL,
                    keywords VARCHAR(500) DEFAULT '',
                    fallback VARCHAR(500) DEFAULT '',
                    agent_prompt TEXT,
                    sort_order INT DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            # 用户画像表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_profiles (
                    user_id VARCHAR(100) PRIMARY KEY,
                    user_name VARCHAR(100),
                    city VARCHAR(50),
                    province VARCHAR(50),
                    department VARCHAR(100),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            # 提示词变量表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS prompt_variables (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(50) NOT NULL UNIQUE,
                    content TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            self.conn.commit()
            logger.info("数据库表初始化完成")
        except Exception as e:
            logger.error(f"数据库表初始化失败: {e}")

    # ==================== 种子数据迁移 ====================

    def _seed_if_empty(self):
        """首次启动时从 agent_prompts.json 导入种子数据"""
        try:
            if self.get_intents():
                return  # 已有数据，跳过

            json_path = Path(__file__).parent / "agent_prompts.json"
            if not json_path.exists():
                return

            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # 路由提示词（只存前导说明，分类列表由 agent_manager 自动拼接）
            self.set_setting('router_system_prompt',
                            '你是一个HR问题分类器。根据员工的问题，判断属于以下哪个分类，只返回数字编号。\n请只返回一个数字：')

            agents = data.get('agents', {})
            seed_intents = [
                ("考勤打卡", "上下班时间、打卡、补卡、迟到、加班、加班餐补、加班打车、晚走晚来、出差打卡",
                 "建议您在钉钉联系考勤负责人张筱确认哦~", agents.get('agent_2', '')),
                ("假期休假", "年假、事假、病假、调休、离职年假折算、带薪病假",
                 "建议您在钉钉联系HRBP确认哦~", agents.get('agent_3', '')),
                ("薪酬社保", "工资发放、工资条、五险一金、社保卡、医疗报销、生育津贴、产检报销、工资卡",
                 "建议您在钉钉联系人力行政部-双言（张筱）确认哦~", agents.get('agent_4', '')),
                ("入职转正", "试用期评估、转正流程、内推、转岗、党组织关系、工作居住证、离职手续",
                 "建议您在钉钉联系HRBP确认哦~", agents.get('agent_5', '')),
                ("行政事务", "电脑采购、设备借用/报修/退还、办公用品、采购申请、差旅、报销、会议室、盖章、软件申请、邮箱、手机号、合同",
                 "建议您在钉钉联系人力行政部确认哦~", ''),
            ]

            for i, (name, kw, fb, prompt) in enumerate(seed_intents):
                self.save_intent(name=name, keywords=kw, fallback=fb,
                                agent_prompt=prompt, sort_order=i + 1)

            self.set_setting('router_other_fallback',
                            '抱歉，这个问题我暂时无法回答，建议您在钉钉联系人力行政部或您的HRBP咨询~')

            logger.info("从 agent_prompts.json 导入种子数据完成")
        except Exception as e:
            logger.error(f"种子数据导入失败: {e}")

    # ==================== Settings CRUD ====================

    def get_setting(self, key, default=''):
        """获取配置值"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute("SELECT value FROM settings WHERE `key` = %s", (key,))
            row = cursor.fetchone()
            return row[0] if row else default
        except Exception as e:
            logger.error(f"获取配置失败 [{key}]: {e}")
            return default

    def set_setting(self, key, value):
        """设置配置值（upsert）"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute(
                "INSERT INTO settings (`key`, value) VALUES (%s, %s) "
                "ON DUPLICATE KEY UPDATE value = VALUES(value)",
                (key, value)
            )
            self.conn.commit()
        except Exception as e:
            logger.error(f"保存配置失败 [{key}]: {e}")

    # ==================== Intents CRUD ====================

    def get_intents(self):
        """获取所有意图，按 sort_order 排序"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT * FROM intents ORDER BY sort_order, id")
            return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取意图列表失败: {e}")
            return []

    def get_intent(self, intent_id):
        """获取单个意图"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT * FROM intents WHERE id = %s", (intent_id,))
            return cursor.fetchone()
        except Exception as e:
            logger.error(f"获取意图失败 [id={intent_id}]: {e}")
            return None

    def save_intent(self, name, keywords='', fallback='', agent_prompt='', sort_order=0):
        """新增意图，返回新 ID"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute(
                "INSERT INTO intents (name, keywords, fallback, agent_prompt, sort_order) "
                "VALUES (%s, %s, %s, %s, %s)",
                (name, keywords, fallback, agent_prompt, sort_order)
            )
            self.conn.commit()
            return cursor.lastrowid
        except Exception as e:
            logger.error(f"保存意图失败: {e}")
            return None

    def update_intent(self, intent_id, **kwargs):
        """更新意图字段"""
        if not kwargs:
            return
        try:
            self._ensure_conn()
            fields = ', '.join(f"{k} = %s" for k in kwargs)
            values = list(kwargs.values()) + [intent_id]
            cursor = self.conn.cursor()
            cursor.execute(f"UPDATE intents SET {fields} WHERE id = %s", values)
            self.conn.commit()
        except Exception as e:
            logger.error(f"更新意图失败 [id={intent_id}]: {e}")

    def delete_intent(self, intent_id):
        """删除意图"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute("DELETE FROM intents WHERE id = %s", (intent_id,))
            self.conn.commit()
        except Exception as e:
            logger.error(f"删除意图失败 [id={intent_id}]: {e}")

    def save_all_intents(self, intents_data):
        """批量保存意图（先清空再插入）"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute("DELETE FROM intents")
            for i, intent in enumerate(intents_data):
                cursor.execute(
                    "INSERT INTO intents (name, keywords, fallback, agent_prompt, sort_order) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (intent['name'], intent.get('keywords', ''),
                     intent.get('fallback', ''), intent.get('agent_prompt', ''), i + 1)
                )
            self.conn.commit()
            logger.info(f"批量保存 {len(intents_data)} 个意图完成")
        except Exception as e:
            logger.error(f"批量保存意图失败: {e}")
            self.conn.rollback()

    # ==================== Conversations ====================

    def save_conversation(self, user_id, user_name, message, reply, category=''):
        """保存对话记录"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute(
                "INSERT INTO conversations (user_id, user_name, message, reply, category) "
                "VALUES (%s, %s, %s, %s, %s)",
                (user_id, user_name, message, reply, category)
            )
            self.conn.commit()
        except Exception as e:
            logger.error(f"保存对话记录失败: {e}")

    def get_conversation_count(self):
        """获取对话记录总数"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM conversations")
            return cursor.fetchone()[0]
        except Exception as e:
            logger.error(f"获取对话记录总数失败: {e}")
            return 0

    def clear_conversations(self):
        """清空所有对话记录"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute("DELETE FROM conversations")
            self.conn.commit()
            logger.info("已清空所有对话记录")
        except Exception as e:
            logger.error(f"清空对话记录失败: {e}")

    def get_conversations(self, limit=100):
        """获取对话记录"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT * FROM conversations ORDER BY id DESC LIMIT %s", (limit,))
            return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取对话记录失败: {e}")
            return []

    def get_chat_history(self, user_id, limit=10):
        """获取指定用户最近N轮对话（用于上下文记忆）

        返回时间正序的列表，每项包含 message 和 reply 字段。
        """
        if not user_id or limit <= 0:
            return []
        try:
            self._ensure_conn()
            cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute(
                "SELECT message, reply FROM conversations "
                "WHERE user_id = %s ORDER BY id DESC LIMIT %s",
                (user_id, limit)
            )
            rows = cursor.fetchall()
            rows.reverse()  # 倒序查询后反转为时间正序
            return rows
        except Exception as e:
            logger.error(f"获取对话历史失败 [user_id={user_id}]: {e}")
            return []

    # ==================== User Profiles ====================

    def get_user_profile(self, user_id):
        """获取用户画像"""
        if not user_id:
            return None
        try:
            self._ensure_conn()
            cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT * FROM user_profiles WHERE user_id = %s", (user_id,))
            return cursor.fetchone()
        except Exception as e:
            logger.error(f"获取用户画像失败 [user_id={user_id}]: {e}")
            return None

    def save_user_profile(self, user_id, **kwargs):
        """保存/更新用户画像（upsert），只更新传入的字段"""
        if not user_id or not kwargs:
            return
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            kwargs['user_id'] = user_id
            cols = ', '.join(kwargs.keys())
            placeholders = ', '.join(['%s'] * len(kwargs))
            update_clause = ', '.join(
                f"{k} = VALUES({k})" for k in kwargs if k != 'user_id'
            )
            cursor.execute(
                f"INSERT INTO user_profiles ({cols}) VALUES ({placeholders}) "
                f"ON DUPLICATE KEY UPDATE {update_clause}",
                list(kwargs.values())
            )
            self.conn.commit()
        except Exception as e:
            logger.error(f"保存用户画像失败 [user_id={user_id}]: {e}")

    # ==================== Prompt Variables ====================

    def get_variables(self):
        """获取所有提示词变量"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT * FROM prompt_variables ORDER BY name")
            return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取变量列表失败: {e}")
            return []

    def get_variable(self, name):
        """按名称获取变量内容"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT * FROM prompt_variables WHERE name = %s", (name,))
            return cursor.fetchone()
        except Exception as e:
            logger.error(f"获取变量失败 [{name}]: {e}")
            return None

    def save_variable(self, name, content):
        """保存变量（upsert）"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute(
                "INSERT INTO prompt_variables (name, content) VALUES (%s, %s) "
                "ON DUPLICATE KEY UPDATE content = VALUES(content)",
                (name, content)
            )
            self.conn.commit()
            return cursor.lastrowid
        except Exception as e:
            logger.error(f"保存变量失败 [{name}]: {e}")
            return None

    def delete_variable(self, name):
        """删除变量"""
        try:
            self._ensure_conn()
            cursor = self.conn.cursor()
            cursor.execute("DELETE FROM prompt_variables WHERE name = %s", (name,))
            self.conn.commit()
        except Exception as e:
            logger.error(f"删除变量失败 [{name}]: {e}")

    def get_variables_dict(self):
        """获取变量名→内容的字典，用于替换"""
        variables = self.get_variables()
        return {v['name']: v['content'] for v in variables}
