import re, json

with open('HR智能客服Agent方案.md', 'r', encoding='utf-8') as f:
    content = f.read()

blocks = re.findall(r'```\n(.*?)```', content, re.DOTALL)

router = blocks[0].strip() if blocks else ''

agents = {}
for i in range(1, 6):
    if i < len(blocks):
        agents[f'agent_{i}'] = blocks[i].strip()

data = {'router': router, 'agents': agents}

with open('agent_prompts.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print('OK')
for k, v in agents.items():
    print(f'{k}: {len(v)} chars')
