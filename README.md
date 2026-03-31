# 钉钉智能客服系统

基于 Python + Tkinter + OpenAI Codex + MySQL 的企业内部智能客服系统。

## 功能特性

- 可视化 GUI 管理界面
- 钉钉机器人自动回复
- 多意图路由分类 + Agent 智能回复
- 对话历史记录 & Excel 导出
- 提示词变量管理
- 在线配置管理

## 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/你的用户名/dingding-xin.git
cd dingding-xin
```

### 2. 安装依赖

双击运行 `安装依赖.bat`，或手动执行：

```bash
pip install -r requirements.txt
```

### 3. 配置环境变量

复制模板文件并填入你的配置：

```bash
cp .env.example .env
```

然后编辑 `.env`，填写以下内容：

| 配置项 | 说明 |
|--------|------|
| `OPENAI_API_KEY` | OpenAI / Codex API 密钥 |
| `OPENAI_BASE_URL` | API 地址（如使用代理需修改） |
| `OPENAI_MODEL` | 模型名称 |
| `DINGTALK_APP_KEY` | 钉钉应用 AppKey |
| `DINGTALK_APP_SECRET` | 钉钉应用 AppSecret |
| `DINGTALK_AGENT_ID` | 钉钉 AgentID |
| `DB_HOST` / `DB_PORT` | MySQL 地址和端口 |
| `DB_USER` / `DB_PASSWORD` | MySQL 用户名和密码 |
| `DB_NAME` | 数据库名 |
| `SERVER_PORT` | 回调服务端口（默认 3002） |

### 4. 配置数据库

创建 MySQL 数据库（程序会自动建表）：

```sql
CREATE DATABASE dingtalk_ai CHARACTER SET utf8mb4;
```

如果有导出的 SQL 文件，直接导入即可。

### 5. 启动系统

双击运行 `启动.bat`，或手动执行：

```bash
python main.py
```

## 使用指南

### 配置 API Key

启动后在 GUI 界面的"系统设置"页面可以修改 API Key、钉钉配置、数据库连接等。

### 启动服务

在"概览"页面点击"启动服务"按钮，系统会启动 Flask 回调服务器。

### 配置钉钉机器人

1. 登录钉钉开放平台
2. 创建企业内部应用
3. 配置回调地址：`http://你的服务器IP:3002/api/dingtalk/callback`
4. 将 AppKey、AppSecret 填入 `.env` 或 GUI 系统设置

## 项目结构

```
dingding-xin/
├── main.py             # 启动入口
├── gui.py              # GUI 界面（Tkinter）
├── server.py           # Flask 回调服务器
├── config.py           # 配置管理（读取 .env）
├── codex_client.py     # Codex / OpenAI API 客户端
├── dingtalk_client.py  # 钉钉 API 客户端
├── db_manager.py       # MySQL 数据库管理
├── message_handler.py  # 消息处理调度
├── agent_manager.py    # 意图路由 + Agent 调用
├── agent_prompts.json  # 初始种子提示词
├── .env.example        # 环境变量模板
├── requirements.txt    # Python 依赖
├── 启动.bat            # Windows 启动脚本
└── 安装依赖.bat         # Windows 依赖安装脚本
```
