"""一次性脚本：修复城市感知提示词，去掉硬编码问句"""
import sys
sys.path.insert(0, '.')
from db_manager import DBManager

db = DBManager()
if not db.conn:
    print("数据库连接失败")
    sys.exit(1)

intents = db.get_intents()

for intent in intents:
    name = intent['name']
    prompt = intent.get('agent_prompt', '')
    if not prompt:
        continue

    old = '先问"请问您的工作省份是哪里呢？"，等回答后再回答'
    new = '先询问用户工作省份，等回答后再回答'

    old2 = '先问工作城市'
    new2 = '先询问用户工作城市，等回答后再回答'

    changed = False
    if old in prompt:
        prompt = prompt.replace(old, new)
        changed = True
    if old2 in prompt:
        prompt = prompt.replace(old2, new2)
        changed = True

    if changed:
        db.update_intent(intent['id'], agent_prompt=prompt)
        print(f"[OK] {name} 已修复")

print("done")
