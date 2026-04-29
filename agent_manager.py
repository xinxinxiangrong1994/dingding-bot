"""Agent 管理器 - 动态路由分类 + Agent 调用"""
import json as json_mod
import re
from loguru import logger
from codex_client import CodexClient
from db_manager import DBManager

# 默认路由提示词模板（DB 中无配置时使用）
DEFAULT_ROUTER_PROMPT = (
    "你是一个HR问题分类器。根据员工的问题，判断属于以下哪个分类，只返回数字编号。\n"
    "请只返回一个数字："
)

DEFAULT_OTHER_FALLBACK = "抱歉，这个问题我暂时无法回答，建议您在钉钉联系人力行政部或您的HRBP咨询~"


class AgentManager:
    def __init__(self, db: DBManager = None):
        self.codex = CodexClient()
        self.db = db or DBManager()

    def reload(self):
        """重新加载 Codex 配置"""
        self.codex.reload_config()

    def _resolve_variables(self, text, user_id=None):
        """替换 prompt 中的 {变量名} 为实际内容，包括动态 {用户信息}"""
        if not text or '{' not in text:
            return text
        variables = self.db.get_variables_dict()
        # 注入动态用户信息变量
        variables['用户信息'] = self._build_user_info(user_id)
        for name, content in variables.items():
            text = text.replace(f'{{{name}}}', content)
        return text

    def _build_user_info(self, user_id):
        """从 user_profiles 构建 {用户信息} 动态变量"""
        if not user_id:
            return "该用户已知信息：暂无"
        profile = self.db.get_user_profile(user_id)
        if not profile:
            return "该用户已知信息：暂无"
        lines = ["该用户已知信息："]
        if profile.get('city'):
            lines.append(f"- 城市：{profile['city']}")
        if profile.get('province'):
            lines.append(f"- 省份：{profile['province']}")
        if profile.get('department'):
            lines.append(f"- 部门：{profile['department']}")
        return "\n".join(lines) if len(lines) > 1 else "该用户已知信息：暂无"

    def _get_intents(self):
        """从 DB 获取意图列表"""
        return self.db.get_intents()

    def _get_router_prompt(self):
        """从 DB 获取路由系统提示词"""
        return self.db.get_setting('router_system_prompt', DEFAULT_ROUTER_PROMPT)

    def _get_other_fallback(self):
        """从 DB 获取兜底话术"""
        return self.db.get_setting('router_other_fallback', DEFAULT_OTHER_FALLBACK)

    def _build_classify_prompt(self, question, history=None, user_id=None, skip_city=False):
        """根据意图列表自动拼接分类 prompt，使用顺序编号（非 DB ID）"""
        intents = self._get_intents()
        if not intents:
            return None, [], {}

        # 城市采集已处理过时，从路由选项中排除，避免二次触发
        if skip_city:
            intents = [i for i in intents if i['name'] != '城市采集']

        # 顺序编号 1, 2, 3... → 映射到实际 intent
        index_map = {}  # {1: intent_dict, 2: intent_dict, ...}
        lines = []
        for idx, intent in enumerate(intents, start=1):
            index_map[idx] = intent
            kw = f"（{intent['keywords']}）" if intent.get('keywords') else ""
            lines.append(f"{idx} - {intent['name']}{kw}")
        lines.append("0 - 无法判断或不属于以上任何分类")

        options_text = "\n".join(lines)
        router_prompt = self._get_router_prompt()

        # 拼接历史上下文（帮助分类器理解指代和追问）
        context_text = ""
        if history:
            context_lines = []
            for h in history[-3:]:  # 分类器只用最近3轮，避免太长
                context_lines.append(f"用户: {h['message']}")
                context_lines.append(f"客服: {h['reply'][:100]}")
            context_text = "\n\n员工最近对话：\n" + "\n".join(context_lines) + "\n"

        full_prompt = f"{router_prompt}\n\n分类：\n{options_text}{context_text}\n\n员工当前问题：{question}"
        return self._resolve_variables(full_prompt, user_id=user_id), intents, index_map

    def _is_prompt_log_enabled(self):
        return self.db.get_setting('prompt_log_enabled', '0') == '1'

    def classify(self, question, history=None, user_id=None, skip_city=False):
        """路由分类：返回 (intent_id, intent_name) 或 (0, '其他')"""
        result = self._build_classify_prompt(question, history, user_id=user_id, skip_city=skip_city)
        if result[0] is None:
            return 0, "其他"
        prompt, intents, index_map = result

        logger.debug(f"[路由] prompt 末尾:\n...{prompt[-200:]}")

        log_prompt = self._is_prompt_log_enabled()
        reply = self.codex.chat(prompt, "你是一个分类器，只返回一个数字。", log_prompt=log_prompt)

        logger.info(f"[路由] 模型返回: '{reply}'")

        if reply:
            numbers = re.findall(r'\d+', reply.strip())
            logger.info(f"[路由] 提取数字: {numbers}, index_map keys: {list(index_map.keys())}")
            if numbers:
                num = int(numbers[0])
                if num in index_map:
                    intent = index_map[num]
                    logger.info(f"[路由] 命中: {num} → {intent['name']}")
                    return intent['id'], intent['name']

        return 0, "其他"

    def get_reply(self, question, user_id=None, history=None, _city_processed=False):
        """完整流程：路由 + Agent 回复。返回 (intent_id, intent_name, reply)

        Args:
            question: 用户当前问题
            user_id: 用户ID，用于从DB获取历史（钉钉场景）
            history: 直接传入的历史列表（测试面板场景），优先级高于 user_id
            _city_processed: 内部标记，城市采集已处理过则跳过
        """
        # 获取记忆轮数配置
        memory_rounds = int(self.db.get_setting('memory_rounds', '10'))

        # 获取对话历史
        if history is None and user_id and memory_rounds > 0:
            history = self.db.get_chat_history(user_id, memory_rounds)

        if not history:
            history = None  # 统一为 None，后续判断更简洁

        # 1. 路由分类（带上下文）
        intent_id, intent_name = self.classify(
            question, history, user_id=user_id, skip_city=_city_processed)

        # 2. 城市采集Agent特殊处理
        if intent_name == '城市采集' and not _city_processed:
            intent = self.db.get_intent(intent_id)
            if intent and intent.get('agent_prompt'):
                return self._handle_city_collection(
                    question, user_id, history, intent_id, intent)

        # 3. 无法匹配具体意图 → 走兜底 Agent
        if intent_id == 0:
            fallback_prompt = self.db.get_setting('router_other_agent_prompt', '')
            if fallback_prompt:
                log_prompt = self._is_prompt_log_enabled()
                reply = self.codex.chat(
                    question, self._resolve_variables(fallback_prompt, user_id=user_id),
                    history=history, log_prompt=log_prompt)
                if reply:
                    return 0, "其他", reply
            return 0, "其他", self._get_other_fallback()

        # 4. 获取对应 Agent Prompt
        intent = self.db.get_intent(intent_id)
        if not intent or not intent.get('agent_prompt'):
            fallback = intent.get('fallback', '') if intent else ''
            return intent_id, intent_name, fallback or self._get_other_fallback()

        # 5. 调用 Agent（替换变量 + 带历史上下文）
        agent_prompt = self._resolve_variables(intent['agent_prompt'], user_id=user_id)
        log_prompt = self._is_prompt_log_enabled()
        reply = self.codex.chat(question, agent_prompt, history=history, log_prompt=log_prompt)

        if not reply:
            fallback = intent.get('fallback', '') or self._get_other_fallback()
            return intent_id, intent_name, fallback

        return intent_id, intent_name, reply

    def _handle_city_collection(self, question, user_id, history, intent_id, intent):
        """处理城市采集Agent：解析JSON存库，自然语言回路由"""
        agent_prompt = self._resolve_variables(intent['agent_prompt'], user_id=user_id)
        log_prompt = self._is_prompt_log_enabled()
        reply = self.codex.chat(question, agent_prompt, history=history, log_prompt=log_prompt)

        if not reply:
            # 城市采集失败，跳过城市采集重新路由
            return self.get_reply(question, user_id, history, _city_processed=True)

        # 尝试从第一行解析JSON（所属地判定）
        lines = reply.strip().split('\n', 1)
        first_line = lines[0].strip()

        try:
            city_data = json_mod.loads(first_line)
            if city_data.get('city') and user_id:
                # 存入用户画像
                self.db.save_user_profile(
                    user_id,
                    city=city_data.get('city', ''),
                    province=city_data.get('province', '')
                )
                logger.info(f"[城市采集] 保存用户城市: {city_data}")

            # 取自然语言部分回路由
            natural_text = lines[1].strip() if len(lines) > 1 else ''
            if natural_text:
                return self.get_reply(natural_text, user_id, history, _city_processed=True)
            else:
                return intent_id, "城市采集", "好的，已记录~"

        except (json_mod.JSONDecodeError, IndexError, KeyError):
            pass

        # 无JSON（判定为其他），原始问题跳过城市采集重新路由
        return self.get_reply(question, user_id, history, _city_processed=True)
