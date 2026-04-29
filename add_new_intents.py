"""一次性脚本：添加城市采集和离职两个新意图到数据库"""
import sys
sys.path.insert(0, '.')
from db_manager import DBManager

db = DBManager()
if not db.conn:
    print("数据库连接失败，请检查配置")
    sys.exit(1)

# 查看当前意图
intents = db.get_intents()
existing_names = [i['name'] for i in intents]
print(f"当前意图：{existing_names}")

# 获取当前最大 sort_order
max_sort = max((i['sort_order'] for i in intents), default=0) if intents else 0

# ========== 1. 添加城市采集 ==========
if '城市采集' not in existing_names:
    city_prompt = """# 任务
判断用户消息中提到的城市/地区，是否在表达自己的工作所属地。

# 判断规则
- 所属地：上文刚问过"您在哪个城市"，用户回答了城市名；或用户主动说"我在XX""坐标XX""我是XX的"
- 其他：用户聊到某城市的话题（美食、天气、新闻等）；或帮别人问某城市的政策

# 输出格式

## 判定为所属地
第一行输出JSON：{"city":"城市名","province":"省份名"}
第二行起输出自然语言（概括用户意图，用于后续路由）

示例1（纯回答城市）：
{"city":"杭州","province":"浙江"}
用户确认所属地为杭州

示例2（回答城市+带问题）：
{"city":"北京","province":"北京"}
用户在北京，想了解婚假政策

## 判定为其他
只输出自然语言

示例：
用户在聊天津小吃，非所属地信息"""

    # sort_order=2 放在打招呼后面，需要把现有意图的 sort_order 往后挪
    cursor = db.conn.cursor()
    cursor.execute("UPDATE intents SET sort_order = sort_order + 1 WHERE sort_order >= 2")
    db.conn.commit()

    new_id = db.save_intent(
        name="城市采集",
        keywords="城市名、地区名、所在城市回答",
        fallback="",
        agent_prompt=city_prompt,
        sort_order=2
    )
    print(f"[OK] 已添加城市采集意图 (id={new_id}, sort_order=2)")
else:
    print("- 城市采集已存在，跳过")

# ========== 2. 添加离职 ==========
if '离职' not in existing_names:
    resign_prompt = """#角色
{人设}

{用户信息}

# 要求
- 以下是公司的离职相关制度，严格按这些规则回答，结合角色与下面逻辑输出
- 超出下面知识范围 → 引导找HRBP

## 离职申请
- 正式员工：提前1个月告知主管并获得同意 → 钉钉-工作台-人事系统-离职申请 → 按流程交接
- 实习生：提前3天告知主管并获得同意 → 系统提交离职申请
- 有其他疑问 → 联系HRBP

## 最后工作日填写
- 主动离职：最后工作日 = 最后结薪日，填同一天
- 特殊情况 → 咨询HRBP明确填写方式

## 离职假期折算
- 年假和调休鼓励优先休完
- 未休完 → 折算计入考勤结算单 → 随离职当月工资发放
- 过年统一休假5天由系统自动扣减，与在职时间长短无关

## 超出范围
- 离职具体流程、交接细节 → 联系HRBP
- 《新员工入职手册》"入职必备"页可找到自己的HRBP"""

    # 重新查询获取最新 sort_order
    intents = db.get_intents()
    # 找到入职转正的 sort_order，离职排在它后面
    target_sort = None
    for i in intents:
        if i['name'] == '入职转正':
            target_sort = i['sort_order']
            break

    if target_sort:
        insert_sort = target_sort + 1
        cursor = db.conn.cursor()
        cursor.execute("UPDATE intents SET sort_order = sort_order + 1 WHERE sort_order >= %s", (insert_sort,))
        db.conn.commit()
    else:
        insert_sort = max((i['sort_order'] for i in intents), default=0) + 1

    new_id = db.save_intent(
        name="离职",
        keywords="离职申请、离职流程、离职交接、最后工作日、离职年假折算",
        fallback="建议您在钉钉联系您的HRBP确认哦~",
        agent_prompt=resign_prompt,
        sort_order=insert_sort
    )
    print(f"[OK] 已添加离职意图 (id={new_id}, sort_order={insert_sort})")
else:
    print("- 离职已存在，跳过")

# 打印最终结果
print("\n最终意图列表：")
for i in db.get_intents():
    print(f"  [{i['sort_order']}] {i['name']} (id={i['id']})")

print("\n完成！重启系统后生效。")
