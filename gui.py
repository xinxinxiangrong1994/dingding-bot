"""钉钉智能客服 - GUI 界面"""
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import time
import json
import os
import subprocess
import requests as http_requests
from pathlib import Path
from dotenv import set_key, load_dotenv
from loguru import logger
from config import Config
from codex_client import CodexClient
from db_manager import DBManager
from agent_manager import AgentManager


class DingtalkGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("HR智能客服管理系统")
        self.root.geometry("1200x750")
        self.root.minsize(1000, 650)

        # 状态变量
        self.is_running = False
        self.server_thread = None
        self.ngrok_process = None  # ngrok 子进程

        # 环境变量路径
        self.env_path = Path(__file__).parent / ".env"
        load_dotenv(self.env_path)

        # 数据库 + Agent 管理器
        self.db = DBManager()
        self.agent_manager = AgentManager(self.db)
        self.codex = self.agent_manager.codex

        # 当前页面
        self.current_page = None
        self.pages = {}
        self.nav_buttons = {}

        # 概览页对话记录自动刷新
        self.conv_refresh_job = None
        self.conv_refresh_interval_ms = 3000

        # Agent Prompt 编辑器引用
        self.agent_editors = {}

        # 意图列表数据
        self.intent_rows = []  # GUI 行引用
        self.next_intent_id = 1

        # 测试面板对话历史（用于上下文记忆）
        self.test_chat_history = []

        # 创建主界面
        self._create_main_layout()
        self._show_page("overview")

    def _create_main_layout(self):
        """创建主布局：左侧导航 + 右侧内容"""
        main_container = ttk.Frame(self.root)
        main_container.pack(fill="both", expand=True)

        # 左侧导航栏
        self.nav_frame = tk.Frame(main_container, bg="#1a5fb4", width=140)
        self.nav_frame.pack(side="left", fill="y")
        self.nav_frame.pack_propagate(False)

        # Logo
        logo_frame = tk.Frame(self.nav_frame, bg="#1a5fb4", height=60)
        logo_frame.pack(fill="x")
        logo_frame.pack_propagate(False)
        tk.Label(logo_frame, text="HR智能客服", font=("Microsoft YaHei", 13, "bold"),
                 fg="white", bg="#1a5fb4").pack(pady=15)

        # 分隔线
        tk.Frame(self.nav_frame, bg="#3a7fd4", height=1).pack(fill="x", padx=10)

        # 导航按钮
        self._create_nav_button("概览", "overview")
        self._create_nav_button("Agent配置", "agent_config")
        self._create_nav_button("变量管理", "variables")
        self._create_nav_button("会话管理", "session")
        self._create_nav_button("系统设置", "settings")

        # 右侧内容区
        self.content_frame = ttk.Frame(main_container)
        self.content_frame.pack(side="right", fill="both", expand=True)

        # 创建各页面
        self._create_overview_page()
        self._create_agent_config_page()
        self._create_variables_page()
        self._create_session_page()
        self._create_settings_page()

    def _create_nav_button(self, text, page_name):
        """创建导航按钮"""
        btn = tk.Button(
            self.nav_frame, text=text, font=("Microsoft YaHei", 10),
            fg="white", bg="#1a5fb4", activebackground="#2a6fc4", activeforeground="white",
            bd=0, pady=10, anchor="w", padx=15, cursor="hand2",
            command=lambda: self._show_page(page_name)
        )
        btn.pack(fill="x")
        self.nav_buttons[page_name] = btn

    def _show_page(self, page_name):
        """显示指定页面"""
        if self.current_page:
            self.pages[self.current_page].pack_forget()
        self.pages[page_name].pack(fill="both", expand=True)
        self.current_page = page_name
        for name, btn in self.nav_buttons.items():
            btn.config(bg="#2a6fc4" if name == page_name else "#1a5fb4")

        if page_name == "overview":
            self._sync_conversation_auto_refresh()
        else:
            self._stop_conversation_auto_refresh()

    # ==================== 概览页 ====================
    def _create_overview_page(self):
        page = ttk.Frame(self.content_frame)
        self.pages["overview"] = page

        # 顶部：启动/停止 + 状态
        top_frame = ttk.Frame(page)
        top_frame.pack(fill="x", padx=20, pady=(15, 10))

        self.start_btn = ttk.Button(top_frame, text="启动服务", command=self._start_server)
        self.start_btn.pack(side="left", padx=(0, 10))

        self.stop_btn = ttk.Button(top_frame, text="停止服务", command=self._stop_server, state="disabled")
        self.stop_btn.pack(side="left", padx=(0, 15))

        self.status_label = ttk.Label(top_frame, text="已停止", font=("Microsoft YaHei", 10, "bold"),
                                      foreground="red")
        self.status_label.pack(side="left")

        # 运行日志标题
        ttk.Label(page, text="运行日志", font=("Microsoft YaHei", 11, "bold")).pack(anchor="w", padx=20, pady=(10, 5))

        # Tab 切换：对话记录 / 系统日志
        log_tab_frame = ttk.Frame(page)
        log_tab_frame.pack(fill="x", padx=20)

        self.log_tab_conv_btn = tk.Button(
            log_tab_frame, text="对话记录", font=("Microsoft YaHei", 9),
            bg="white", fg="#333", bd=1, relief="sunken", padx=12, pady=2, cursor="hand2",
            command=lambda: self._switch_log_tab("conv"),
        )
        self.log_tab_conv_btn.pack(side="left", padx=(0, 2))

        self.log_tab_sys_btn = tk.Button(
            log_tab_frame, text="系统日志", font=("Microsoft YaHei", 9),
            bg="#d0d0d0", fg="#333", bd=1, relief="raised", padx=12, pady=2, cursor="hand2",
            command=lambda: self._switch_log_tab("sys"),
        )
        self.log_tab_sys_btn.pack(side="left", padx=(0, 10))

        ttk.Button(log_tab_frame, text="刷新", command=self._load_conversations).pack(side="left", padx=5)
        ttk.Button(log_tab_frame, text="导出Excel", command=self._export_conversations).pack(side="left", padx=5)
        ttk.Button(log_tab_frame, text="清空日志", command=self._clear_sys_log).pack(side="right")

        # 对话记录（Treeview）
        self.conv_frame = ttk.Frame(page)

        conv_scroll = ttk.Scrollbar(self.conv_frame)
        conv_scroll.pack(side="right", fill="y")

        self.conv_tree = ttk.Treeview(
            self.conv_frame,
            columns=("时间", "用户", "城市", "分类", "消息", "回复"),
            show="headings", yscrollcommand=conv_scroll.set,
        )
        conv_scroll.config(command=self.conv_tree.yview)

        self.conv_tree.heading("时间", text="时间")
        self.conv_tree.heading("用户", text="用户")
        self.conv_tree.heading("城市", text="城市")
        self.conv_tree.heading("分类", text="分类")
        self.conv_tree.heading("消息", text="消息")
        self.conv_tree.heading("回复", text="回复")
        self.conv_tree.column("时间", width=130)
        self.conv_tree.column("用户", width=80)
        self.conv_tree.column("城市", width=60)
        self.conv_tree.column("分类", width=70)
        self.conv_tree.column("消息", width=180)
        self.conv_tree.column("回复", width=230)
        self.conv_tree.pack(fill="both", expand=True)

        # 系统日志（ScrolledText）
        self.sys_log_frame = ttk.Frame(page)
        self.log_text = scrolledtext.ScrolledText(
            self.sys_log_frame, font=("Consolas", 9), state="disabled")
        self.log_text.pack(fill="both", expand=True)

        # 默认显示对话记录
        self.current_log_tab = None
        self._switch_log_tab("conv")

    def _switch_log_tab(self, tab):
        """切换对话记录/系统日志"""
        if tab == self.current_log_tab:
            return
        self.current_log_tab = tab

        self.conv_frame.pack_forget()
        self.sys_log_frame.pack_forget()

        if tab == "conv":
            self.conv_frame.pack(fill="both", expand=True, padx=20, pady=(5, 20))
            self.log_tab_conv_btn.config(bg="white", relief="sunken")
            self.log_tab_sys_btn.config(bg="#d0d0d0", relief="raised")
            self._load_conversations()
        else:
            self.sys_log_frame.pack(fill="both", expand=True, padx=20, pady=(5, 20))
            self.log_tab_sys_btn.config(bg="white", relief="sunken")
            self.log_tab_conv_btn.config(bg="#d0d0d0", relief="raised")

        self._sync_conversation_auto_refresh()

    def _clear_sys_log(self):
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    def _sync_conversation_auto_refresh(self):
        should_refresh = self.current_page == "overview" and self.current_log_tab == "conv"
        if should_refresh:
            self._start_conversation_auto_refresh()
        else:
            self._stop_conversation_auto_refresh()

    def _start_conversation_auto_refresh(self):
        if self.conv_refresh_job is None:
            self.conv_refresh_job = self.root.after(
                self.conv_refresh_interval_ms,
                self._auto_refresh_conversations,
            )

    def _stop_conversation_auto_refresh(self):
        if self.conv_refresh_job is not None:
            self.root.after_cancel(self.conv_refresh_job)
            self.conv_refresh_job = None

    def _auto_refresh_conversations(self):
        self.conv_refresh_job = None
        if self.current_page == "overview" and self.current_log_tab == "conv":
            self._load_conversations()
            self._start_conversation_auto_refresh()

    # ==================== Agent配置页 ====================
    def _create_agent_config_page(self):
        page = ttk.Frame(self.content_frame)
        self.pages["agent_config"] = page

        ttk.Label(page, text="Agent 配置", font=("Microsoft YaHei", 16, "bold")).pack(pady=10)

        # 左右分栏：右侧固定240px，左侧自适应
        main_frame = ttk.Frame(page)
        main_frame.pack(fill="both", expand=True, padx=20, pady=10)

        right_frame = ttk.LabelFrame(main_frame, text="测试对话", padding=10, width=450)
        right_frame.pack(side="right", fill="y")
        right_frame.pack_propagate(False)

        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side="left", fill="both", expand=True, padx=(0, 10))

        # 自定义 Tab 栏（普通 Frame + flow 布局按钮）
        self.tab_bar = tk.Frame(left_frame, bg="#e0e0e0", height=36)
        self.tab_bar.pack(fill="x")
        self.tab_bar.pack_propagate(False)
        self.tab_bar.bind("<Configure>", self._reflow_tab_buttons)

        # Tab 内容区
        self.tab_content = ttk.Frame(left_frame)
        self.tab_content.pack(fill="both", expand=True)

        # Tab 数据
        self.tab_items = []  # [{frame, button, text}, ...]
        self.current_tab_item = None

        self._create_router_tab()
        self._load_intents_from_db()
        self._create_fallback_tab()
        self._create_test_panel(right_frame)

        # 默认选中第一个 Tab
        if self.tab_items:
            self._select_tab(self.tab_items[0])

    def _create_router_tab(self):
        """路由配置 Tab：意图列表 + 兜底 + 系统提示词 + 保存按钮"""
        router_tab = ttk.Frame(self.tab_content, padding=10)
        self._add_tab(router_tab, "路由配置")

        # 意图匹配标题 + 添加按钮
        header = ttk.Frame(router_tab)
        header.pack(fill="x", pady=(0, 5))
        ttk.Label(header, text="意图匹配", font=("Microsoft YaHei", 11, "bold")).pack(side="left")
        ttk.Button(header, text="＋ 添加意图", command=self._add_intent_row).pack(side="right")

        # 意图列表容器（自然撑开，无滚动条）
        self.intent_list_frame = ttk.Frame(router_tab)
        self.intent_list_frame.pack(fill="x", pady=(0, 10))

        # 兜底意图
        fallback_frame = ttk.Frame(router_tab)
        fallback_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(fallback_frame, text="其他意图（兜底）：", font=("Microsoft YaHei", 9)).pack(side="left")
        self.fallback_entry = ttk.Entry(fallback_frame, font=("Microsoft YaHei", 9))
        self.fallback_entry.pack(side="left", fill="x", expand=True, padx=(5, 0))
        self.fallback_entry.insert(0, "抱歉，这个问题我暂时无法回答，建议您联系人力行政部咨询~")

        ttk.Separator(router_tab, orient="horizontal").pack(fill="x", pady=5)

        # 路由系统提示词
        ttk.Label(router_tab, text="路由系统提示词:", font=("Microsoft YaHei", 10)).pack(anchor="w", pady=(5, 3))
        self.router_prompt_editor = scrolledtext.ScrolledText(router_tab, height=8, font=("Consolas", 9))
        self.router_prompt_editor.pack(fill="both", expand=True, pady=(0, 10))
        self.router_prompt_editor.insert("1.0",
            "你是一个HR问题分类器。根据员工的问题，判断属于以下哪个分类，只返回数字编号。\n"
            "请只返回一个数字：")

        # 保存/重置
        btn_frame = ttk.Frame(router_tab)
        btn_frame.pack(fill="x")
        ttk.Button(btn_frame, text="保存路由配置", command=self._save_router_config).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="重置", command=self._reset_router_config).pack(side="left", padx=5)

    def _load_intents_from_db(self):
        """从数据库加载意图列表，填充 GUI"""
        intents = self.db.get_intents()
        if intents:
            for intent in intents:
                self._add_intent_row(
                    name=intent['name'],
                    keywords=intent.get('keywords', ''),
                    db_id=intent['id'],
                    agent_prompt=intent.get('agent_prompt', ''),
                    fallback=intent.get('fallback', ''),
                )
            # 加载路由提示词
            router_prompt = self.db.get_setting('router_system_prompt', '')
            if router_prompt:
                self.router_prompt_editor.delete("1.0", "end")
                self.router_prompt_editor.insert("1.0", router_prompt)
            # 加载兜底话术
            other_fallback = self.db.get_setting('router_other_fallback', '')
            if other_fallback:
                self.fallback_entry.delete(0, "end")
                self.fallback_entry.insert(0, other_fallback)
        else:
            # DB 为空，用默认值
            for name, desc in [
                ("考勤打卡", "上下班时间、打卡、补卡、迟到、加班、加班餐补"),
                ("假期休假", "年假、事假、病假、调休、离职年假折算"),
                ("薪酬社保", "工资发放、五险一金、社保卡、医疗报销"),
                ("入职转正", "试用期评估、转正流程、内推、转岗"),
                ("行政事务", "设备借用、办公用品、差旅报销、会议室、盖章"),
            ]:
                self._add_intent_row(name, desc)

    def _create_test_panel(self, parent):
        """右侧测试对话面板（钉钉风格气泡）"""
        chat_bg = "#f5f5f5"

        # 聊天区：Text + Scrollbar
        chat_frame = ttk.Frame(parent)
        chat_frame.pack(fill="both", expand=True)

        scrollbar = ttk.Scrollbar(chat_frame)
        scrollbar.pack(side="right", fill="y")

        self.chat_text = tk.Text(
            chat_frame, bg=chat_bg, bd=0, highlightthickness=0,
            state="disabled", cursor="arrow", wrap="word",
            yscrollcommand=scrollbar.set,
        )
        self.chat_text.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.chat_text.yview)

        # 右对齐 tag
        self.chat_text.tag_configure("right", justify="right")

        # 路由信息
        info_frame = ttk.Frame(parent)
        info_frame.pack(fill="x", pady=(10, 0))
        ttk.Label(info_frame, text="分类:").pack(side="left")
        self.agent_route_label = ttk.Label(info_frame, text="—", font=("Microsoft YaHei", 9, "bold"))
        self.agent_route_label.pack(side="left", padx=5)

        # 输入区
        input_frame = ttk.Frame(parent)
        input_frame.pack(fill="x", pady=(10, 0))
        self.agent_chat_input = ttk.Entry(input_frame, font=("Microsoft YaHei", 9))
        self.agent_chat_input.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.agent_chat_input.bind("<Return>", lambda e: self._send_agent_test())
        ttk.Button(input_frame, text="发送", command=self._send_agent_test).pack(side="left")
        ttk.Button(input_frame, text="清空", command=self._clear_agent_chat).pack(side="left", padx=(5, 0))

    def _create_avatar(self, parent, text, color):
        """方形纯色头像"""
        return tk.Label(parent, text=text, bg=color, fg="white",
                       font=("Microsoft YaHei", 10, "bold"), width=2, height=1)

    def _append_chat_bubble(self, sender, text, agent_name=""):
        """添加一条聊天气泡"""
        chat_bg = "#f5f5f5"
        self.chat_text.config(state="normal")

        msg_frame = tk.Frame(self.chat_text, bg=chat_bg)

        if sender == "user":
            # 用户消息：靠右
            inner = tk.Frame(msg_frame, bg=chat_bg)
            inner.pack(side="right", padx=8, pady=6)

            avatar = self._create_avatar(inner, "我", "#4caf50")
            avatar.pack(side="right", anchor="n")

            bubble = tk.Label(
                inner, text=text, bg="#95ec69", fg="#000000",
                font=("Microsoft YaHei", 9), wraplength=280,
                justify="left", padx=10, pady=8,
            )
            bubble.pack(side="right", padx=(0, 8))
        else:
            # 客服消息：靠左
            inner = tk.Frame(msg_frame, bg=chat_bg)
            inner.pack(side="left", padx=8, pady=6)

            avatar = self._create_avatar(inner, "客", "#1a5fb4")
            avatar.pack(side="left", anchor="n")

            bubble_wrapper = tk.Frame(inner, bg=chat_bg)
            bubble_wrapper.pack(side="left", padx=(8, 0))

            if agent_name:
                tk.Label(bubble_wrapper, text=agent_name, bg=chat_bg, fg="#888888",
                        font=("Microsoft YaHei", 8)).pack(anchor="w")

            bubble = tk.Label(
                bubble_wrapper, text=text, bg="#ffffff", fg="#000000",
                font=("Microsoft YaHei", 9), wraplength=280,
                justify="left", padx=10, pady=8,
                relief="solid", borderwidth=1,
            )
            bubble.pack(anchor="w")

        # 插入气泡并对齐
        self.chat_text.window_create("end", window=msg_frame)
        if sender == "user":
            line = self.chat_text.index("end-1c").split(".")[0]
            self.chat_text.tag_add("right", f"{line}.0", f"{line}.end")
        self.chat_text.insert("end", "\n")

        self.chat_text.config(state="disabled")
        self.chat_text.see("end")

    # ==================== 自定义 Tab 栏 ====================
    def _add_tab(self, frame, text, insert_before=None):
        """添加一个 Tab"""
        item = {"frame": frame, "button": None, "text": text}

        if insert_before is not None and 0 <= insert_before < len(self.tab_items):
            self.tab_items.insert(insert_before, item)
        else:
            self.tab_items.append(item)

        self._rebuild_tab_bar()

    def _remove_tab(self, frame):
        """删除一个 Tab"""
        for i, item in enumerate(self.tab_items):
            if item["frame"] is frame:
                item["frame"].destroy()
                self.tab_items.pop(i)
                if self.current_tab_item and self.current_tab_item["frame"] is frame:
                    self.current_tab_item = None
                    if self.tab_items:
                        self._select_tab(self.tab_items[0])
                self._rebuild_tab_bar()
                break

    def _select_tab_by_frame(self, frame):
        """通过 frame 选中 Tab"""
        for item in self.tab_items:
            if item["frame"] is frame:
                self._select_tab(item)
                break

    def _select_tab(self, item):
        """选中指定 Tab"""
        # 隐藏所有内容
        for t in self.tab_items:
            t["frame"].pack_forget()
            t["button"].config(bg="#d0d0d0", relief="raised")

        # 显示选中的
        item["frame"].pack(in_=self.tab_content, fill="both", expand=True)
        item["button"].config(bg="white", relief="sunken")
        self.current_tab_item = item

    def _rebuild_tab_bar(self):
        """重建 Tab 按钮（销毁旧按钮，创建新按钮放入 Frame）"""
        # 清除旧按钮
        for widget in self.tab_bar.winfo_children():
            widget.destroy()

        for item in self.tab_items:
            btn = tk.Button(
                self.tab_bar, text=item["text"], font=("Microsoft YaHei", 9),
                bg="#d0d0d0", fg="#333333", bd=1, relief="raised",
                padx=8, pady=3, cursor="hand2",
                command=lambda f=item["frame"]: self._select_tab_by_frame(f),
            )
            item["button"] = btn

        # 恢复选中状态高亮
        if self.current_tab_item:
            self.current_tab_item["button"].config(bg="white", relief="sunken")

        self.tab_bar.after(10, self._reflow_tab_buttons)

    def _reflow_tab_buttons(self, event=None):
        """Flow 布局：按钮放不下自动换行，并撑高容器"""
        pad = 4
        gap = 4
        container_width = self.tab_bar.winfo_width()
        if container_width <= 1:
            return

        x, y = pad, pad
        row_height = 0

        for item in self.tab_items:
            btn = item["button"]
            btn.update_idletasks()
            bw = btn.winfo_reqwidth()
            bh = btn.winfo_reqheight()

            # 放不下，换行
            if x + bw > container_width - pad and x > pad:
                x = pad
                y += row_height + gap
                row_height = 0

            btn.place(x=x, y=y)
            x += bw + gap
            row_height = max(row_height, bh)

        # 撑高容器
        total_height = y + row_height + pad + 2
        self.tab_bar.config(height=max(36, total_height))

    # ==================== 兜底 Agent Tab ====================
    def _create_fallback_tab(self):
        """创建 其他(兜底) Agent Tab"""
        tab = ttk.Frame(self.tab_content, padding=10)
        self._add_tab(tab, "其他(兜底)")

        ttk.Label(tab, text="当问题无法匹配任何意图时，使用此 Agent 回复：",
                  font=("Microsoft YaHei", 9)).pack(anchor="w", pady=(0, 5))

        ttk.Label(tab, text="System Prompt:").pack(anchor="w")
        self.fallback_agent_editor = scrolledtext.ScrolledText(tab, height=20, font=("Consolas", 9))
        self.fallback_agent_editor.pack(fill="both", expand=True, pady=(5, 10))

        # 从 DB 加载
        prompt = self.db.get_setting('router_other_agent_prompt', '')
        if prompt:
            self.fallback_agent_editor.insert("1.0", prompt)

        self.fallback_tab = tab  # 保存引用供测试面板使用

        btn_frame = ttk.Frame(tab)
        btn_frame.pack(fill="x")
        ttk.Button(btn_frame, text="保存", command=self._save_fallback_prompt).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="重置", command=self._reset_fallback_prompt).pack(side="left", padx=5)

    def _save_fallback_prompt(self):
        prompt = self.fallback_agent_editor.get("1.0", "end").strip()
        self.db.set_setting('router_other_agent_prompt', prompt)
        messagebox.showinfo("成功", "兜底 Agent Prompt 已保存")

    def _reset_fallback_prompt(self):
        prompt = self.db.get_setting('router_other_agent_prompt', '')
        self.fallback_agent_editor.delete("1.0", "end")
        if prompt:
            self.fallback_agent_editor.insert("1.0", prompt)
        messagebox.showinfo("提示", "兜底 Agent Prompt 已重置")

    # ==================== 意图列表操作 ====================
    def _add_intent_row(self, name="", keywords="", db_id=None, agent_prompt="", fallback=""):
        """添加一行意图，同时创建对应 Agent Tab"""
        intent_id = self.next_intent_id
        self.next_intent_id += 1

        # --- 意图行 UI（用 grid 让输入框顶满宽度）---
        row_frame = ttk.Frame(self.intent_list_frame)
        row_frame.pack(fill="x", pady=2)
        row_frame.columnconfigure(2, weight=1)

        # 序号
        seq_label = ttk.Label(row_frame, text=f"{len(self.intent_rows) + 1}.", width=3)
        seq_label.grid(row=0, column=0, sticky="nw")

        # 意图名称（纯文本标签）
        name_label = ttk.Label(row_frame, text=name if name else "新意图",
                              font=("Microsoft YaHei", 9), width=8, anchor="w")
        name_label.grid(row=0, column=1, sticky="nw", padx=(0, 5))

        # 描述/提示词（多行文本框，自动折行，随内容撑高，顶满宽度）
        desc_text = tk.Text(row_frame, font=("Microsoft YaHei", 9), height=1, wrap="word")
        desc_text.grid(row=0, column=2, sticky="nsew")
        if keywords:
            desc_text.insert("1.0", keywords)

        # 内容变化 / 窗口缩放时自动调整高度（按视觉行数）
        def _auto_resize(event=None, widget=desc_text):
            widget.update_idletasks()
            try:
                info = widget.count("1.0", "end-1c", "displaylines")
                new_height = max(1, info[0] + 1) if info else 1
            except (tk.TclError, TypeError):
                new_height = max(1, int(widget.index("end-1c").split(".")[0]))
            current = int(widget.cget("height"))
            if new_height != current:
                widget.config(height=new_height)

        desc_text.bind("<KeyRelease>", _auto_resize)
        desc_text.bind("<Configure>", _auto_resize)
        desc_text.after(100, _auto_resize)  # 初始化时调整

        # --- 创建对应 Agent Tab ---
        tab_label = f"Agent{intent_id}: {name}" if name else f"Agent{intent_id}: 新意图"
        agent_tab = ttk.Frame(self.tab_content, padding=10)
        # 插在"其他(兜底)"之前
        fallback_idx = None
        for i, t in enumerate(self.tab_items):
            if t["text"] == "其他(兜底)":
                fallback_idx = i
                break
        self._add_tab(agent_tab, tab_label, insert_before=fallback_idx)

        ttk.Label(agent_tab, text="System Prompt:").pack(anchor="w")
        editor = scrolledtext.ScrolledText(agent_tab, height=20, font=("Consolas", 9))
        editor.pack(fill="both", expand=True, pady=(5, 10))

        agent_key = f"agent_{intent_id}"
        self.agent_editors[agent_key] = editor

        # 预填充 Agent Prompt
        if agent_prompt:
            editor.insert("1.0", agent_prompt)

        btn_frame = ttk.Frame(agent_tab)
        btn_frame.pack(fill="x")
        ttk.Button(btn_frame, text="保存", command=lambda k=agent_key: self._save_agent_prompt(k)).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="重置", command=lambda k=agent_key: self._reset_agent_prompt(k)).pack(side="left", padx=5)

        # 名称是固定标签，无需 trace

        # 保存行引用
        row_data = {
            "id": intent_id,
            "db_id": db_id,  # 数据库中的 ID，新建时为 None
            "frame": row_frame,
            "name": name if name else "新意图",
            "name_label": name_label,
            "desc_text": desc_text,
            "seq_label": seq_label,
            "tab": agent_tab,
            "agent_key": agent_key,
            "fallback": fallback,
        }
        self.intent_rows.append(row_data)

    def _remove_intent_row(self, intent_id):
        """删除一行意图，同时删除对应 Agent Tab"""
        if len(self.intent_rows) <= 1:
            messagebox.showwarning("提示", "至少保留一个意图")
            return

        for i, row in enumerate(self.intent_rows):
            if row["id"] == intent_id:
                # 删除 Agent Tab
                self._remove_tab(row["tab"])

                # 删除编辑器引用
                self.agent_editors.pop(row["agent_key"], None)

                # 删除意图行 UI
                row["frame"].destroy()
                self.intent_rows.pop(i)

                # 重新编号
                for j, r in enumerate(self.intent_rows):
                    r["seq_label"].config(text=f"{j + 1}.")
                break

    def _save_router_config(self):
        """保存路由配置（意图列表 + 系统提示词 + 各 Agent Prompt）到数据库"""
        try:
            intents_data = []
            for row in self.intent_rows:
                editor = self.agent_editors.get(row["agent_key"])
                agent_prompt = editor.get("1.0", "end").strip() if editor else ""
                intents_data.append({
                    "name": row["name"],
                    "keywords": row["desc_text"].get("1.0", "end").strip(),
                    "fallback": row.get("fallback", ""),
                    "agent_prompt": agent_prompt,
                })

            # 批量保存意图
            self.db.save_all_intents(intents_data)

            # 保存路由提示词和兜底话术
            router_prompt = self.router_prompt_editor.get("1.0", "end").strip()
            fallback = self.fallback_entry.get().strip()
            self.db.set_setting('router_system_prompt', router_prompt)
            self.db.set_setting('router_other_fallback', fallback)

            # 同时保存兜底 Agent Prompt
            fallback_prompt = self.fallback_agent_editor.get("1.0", "end").strip()
            self.db.set_setting('router_other_agent_prompt', fallback_prompt)

            # 刷新 intent_rows 中的 db_id
            new_intents = self.db.get_intents()
            for i, row in enumerate(self.intent_rows):
                if i < len(new_intents):
                    row["db_id"] = new_intents[i]["id"]

            messagebox.showinfo("成功", f"路由配置已保存（{len(intents_data)} 个意图）")
        except Exception as e:
            messagebox.showerror("错误", f"保存失败: {e}")

    def _reset_router_config(self):
        """从数据库重置路由配置"""
        # 重置提示词
        router_prompt = self.db.get_setting('router_system_prompt', '')
        if router_prompt:
            self.router_prompt_editor.delete("1.0", "end")
            self.router_prompt_editor.insert("1.0", router_prompt)
        # 重置兜底
        other_fallback = self.db.get_setting('router_other_fallback', '')
        if other_fallback:
            self.fallback_entry.delete(0, "end")
            self.fallback_entry.insert(0, other_fallback)
        messagebox.showinfo("提示", "路由配置已重置为数据库中的版本")

    # ==================== 变量管理页 ====================
    def _create_variables_page(self):
        page = ttk.Frame(self.content_frame)
        self.pages["variables"] = page

        ttk.Label(page, text="变量管理", font=("Microsoft YaHei", 16, "bold")).pack(pady=10)
        ttk.Label(page, text="定义全局提示词变量，在 Agent Prompt 中用 {变量名} 引用",
                  font=("Microsoft YaHei", 9), foreground="#666666").pack(pady=(0, 10))

        # 工具栏
        toolbar = ttk.Frame(page)
        toolbar.pack(fill="x", padx=20)
        ttk.Button(toolbar, text="＋ 添加变量", command=self._add_variable_row).pack(side="left")
        ttk.Button(toolbar, text="保存全部", command=self._save_all_variables).pack(side="right", padx=5)

        # 变量列表容器（可滚动）
        list_frame = ttk.Frame(page)
        list_frame.pack(fill="both", expand=True, padx=20, pady=10)

        canvas = tk.Canvas(list_frame, highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
        self.var_scroll_frame = ttk.Frame(canvas)
        self.var_scroll_frame.bind("<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.var_scroll_frame, anchor="nw", tags="inner")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.var_canvas = canvas

        # 让内容宽度跟随画布宽度
        def _on_canvas_resize(event):
            canvas.itemconfig("inner", width=event.width)
        canvas.bind("<Configure>", _on_canvas_resize)

        # 鼠标滚轮
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # 变量行数据
        self.variable_rows = []  # [{frame, name_entry, content_editor}, ...]

        # 从 DB 加载
        self._load_variables_from_db()

    def _load_variables_from_db(self):
        """从 DB 加载变量到 GUI"""
        variables = self.db.get_variables()
        if variables:
            for v in variables:
                self._add_variable_row(v['name'], v.get('content', ''))

    def _add_variable_row(self, name="", content=""):
        """添加一行变量编辑器"""
        row_frame = ttk.LabelFrame(self.var_scroll_frame, padding=8)
        row_frame.pack(fill="x", pady=5, padx=5)

        # 第一行：变量名 + 删除按钮
        header = ttk.Frame(row_frame)
        header.pack(fill="x")
        ttk.Label(header, text="变量名:", font=("Microsoft YaHei", 9)).pack(side="left")
        name_entry = ttk.Entry(header, font=("Consolas", 10), width=20)
        name_entry.pack(side="left", padx=(5, 10))
        if name:
            name_entry.insert(0, name)

        # 引用提示
        ttk.Label(header, text=f"引用方式: {{{name or '变量名'}}}",
                  font=("Consolas", 8), foreground="#999999").pack(side="left", padx=5)

        ttk.Button(header, text="删除",
                   command=lambda: self._delete_variable_row(row_frame)).pack(side="right")

        # 第二行：内容编辑器（固定像素高度，可拖拽调整）
        editor_frame = tk.Frame(row_frame, height=400)
        editor_frame.pack(fill="x", pady=(8, 0))
        editor_frame.pack_propagate(False)

        content_editor = scrolledtext.ScrolledText(
            editor_frame, font=("Consolas", 9), wrap="word")
        content_editor.pack(fill="both", expand=True)
        if content:
            content_editor.insert("1.0", content)

        # 拖拽调整高度的手柄
        grip = tk.Frame(row_frame, height=6, cursor="sb_v_double_arrow",
                        bg="#d0d0d0", relief="flat")
        grip.pack(fill="x", pady=(2, 0))

        def _grip_enter(e):
            grip.config(bg="#999999")
        def _grip_leave(e):
            grip.config(bg="#d0d0d0")
        def _grip_start(e):
            grip._y0 = e.y_root
            grip._h0 = editor_frame.winfo_height()
        def _grip_drag(e):
            new_h = max(100, grip._h0 + (e.y_root - grip._y0))
            editor_frame.configure(height=new_h)

        grip.bind("<Enter>", _grip_enter)
        grip.bind("<Leave>", _grip_leave)
        grip.bind("<Button-1>", _grip_start)
        grip.bind("<B1-Motion>", _grip_drag)

        # 变量名变化时更新引用提示
        ref_label = header.winfo_children()[2]  # 引用提示 label
        def _update_ref(event=None):
            n = name_entry.get().strip()
            ref_label.config(text=f"引用方式: {{{n or '变量名'}}}")
        name_entry.bind("<KeyRelease>", _update_ref)

        row_data = {"frame": row_frame, "name_entry": name_entry, "content_editor": content_editor}
        self.variable_rows.append(row_data)

    def _delete_variable_row(self, frame):
        """删除一行变量"""
        for i, row in enumerate(self.variable_rows):
            if row["frame"] is frame:
                # 从 DB 也删除
                name = row["name_entry"].get().strip()
                if name:
                    self.db.delete_variable(name)
                row["frame"].destroy()
                self.variable_rows.pop(i)
                break

    def _save_all_variables(self):
        """保存所有变量到 DB"""
        # 先获取旧变量列表，删掉不存在的
        old_vars = {v['name'] for v in self.db.get_variables()}
        new_vars = set()
        saved = 0

        for row in self.variable_rows:
            name = row["name_entry"].get().strip()
            content = row["content_editor"].get("1.0", "end").strip()
            if not name:
                continue
            new_vars.add(name)
            self.db.save_variable(name, content)
            saved += 1

        # 删除已移除的变量
        for old_name in old_vars - new_vars:
            self.db.delete_variable(old_name)

        messagebox.showinfo("成功", f"已保存 {saved} 个变量")

    # ==================== 对话记录页 ====================
    # ==================== 会话管理页 ====================
    def _create_session_page(self):
        page = ttk.Frame(self.content_frame)
        self.pages["session"] = page

        ttk.Label(page, text="会话管理", font=("Microsoft YaHei", 16, "bold")).pack(pady=(20, 10))
        ttk.Label(page, text="查看和管理所有对话记录",
                  font=("Microsoft YaHei", 10), foreground="#666").pack(pady=(0, 20))

        # 统计信息
        stat_frame = ttk.LabelFrame(page, text="统计信息", padding=20)
        stat_frame.pack(fill="x", padx=40, pady=10)

        self.session_count_label = ttk.Label(
            stat_frame, text="对话记录总数：加载中...",
            font=("Microsoft YaHei", 12))
        self.session_count_label.pack(anchor="w")

        # 操作按钮
        btn_frame = ttk.Frame(page)
        btn_frame.pack(pady=30)

        ttk.Button(btn_frame, text="刷新统计",
                   command=self._refresh_session_stats).pack(side="left", padx=10)

        tk.Button(btn_frame, text="清空所有对话记录",
                  font=("Microsoft YaHei", 10), bg="#e74c3c", fg="white",
                  activebackground="#c0392b", activeforeground="white",
                  bd=0, padx=20, pady=8, cursor="hand2",
                  command=self._clear_all_conversations).pack(side="left", padx=10)

        self._refresh_session_stats()

    def _refresh_session_stats(self):
        """刷新会话统计"""
        try:
            count = self.db.get_conversation_count()
            self.session_count_label.config(text=f"对话记录总数：{count} 条")
        except Exception as e:
            self.session_count_label.config(text=f"获取失败: {e}")

    def _clear_all_conversations(self):
        """清空所有对话记录"""
        count = self.db.get_conversation_count()
        if count == 0:
            messagebox.showinfo("提示", "当前没有对话记录")
            return
        if messagebox.askyesno("确认清空",
                               f"确定要清空全部 {count} 条对话记录吗？\n\n此操作不可恢复！"):
            self.db.clear_conversations()
            self._refresh_session_stats()
            messagebox.showinfo("完成", "已清空所有对话记录")

    # ==================== 系统设置页 ====================
    def _create_settings_page(self):
        page = ttk.Frame(self.content_frame)
        self.pages["settings"] = page

        ttk.Label(page, text="系统设置", font=("Microsoft YaHei", 16, "bold")).pack(pady=10)

        # 滚动容器
        canvas = tk.Canvas(page)
        scrollbar = ttk.Scrollbar(page, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True, padx=20)
        scrollbar.pack(side="right", fill="y")

        # OpenAI 配置
        openai_frame = ttk.LabelFrame(scrollable_frame, text="Codex API 配置", padding=15)
        openai_frame.pack(fill="x", pady=10)

        ttk.Label(openai_frame, text="API Key:").grid(row=0, column=0, sticky="w", pady=5)
        self.openai_key_entry = ttk.Entry(openai_frame, width=50, show="*")
        self.openai_key_entry.grid(row=0, column=1, pady=5, padx=10)

        ttk.Label(openai_frame, text="Base URL:").grid(row=1, column=0, sticky="w", pady=5)
        self.openai_url_entry = ttk.Entry(openai_frame, width=50)
        self.openai_url_entry.grid(row=1, column=1, pady=5, padx=10)

        ttk.Label(openai_frame, text="模型:").grid(row=2, column=0, sticky="w", pady=5)
        self.openai_model_combo = ttk.Combobox(openai_frame, width=47, state="readonly", values=[
            "gpt-5.3-codex",
            "gpt-5.4",
            "gpt-5.2-codex",
            "gpt-5.1-codex-max",
            "gpt-5.2",
            "gpt-5.1-codex-mini",
        ])
        self.openai_model_combo.grid(row=2, column=1, pady=5, padx=10)

        ttk.Button(openai_frame, text="测试连接", command=self._test_openai).grid(row=3, column=0, pady=10)
        ttk.Button(openai_frame, text="保存", command=self._save_openai).grid(row=3, column=1, pady=10, sticky="w")

        # 钉钉配置
        dingtalk_frame = ttk.LabelFrame(scrollable_frame, text="钉钉机器人配置", padding=15)
        dingtalk_frame.pack(fill="x", pady=10)

        ttk.Label(dingtalk_frame, text="AgentId:").grid(row=0, column=0, sticky="w", pady=5)
        self.dingtalk_agent_id_entry = ttk.Entry(dingtalk_frame, width=50)
        self.dingtalk_agent_id_entry.grid(row=0, column=1, pady=5, padx=10)

        ttk.Label(dingtalk_frame, text="AppKey:").grid(row=1, column=0, sticky="w", pady=5)
        self.dingtalk_key_entry = ttk.Entry(dingtalk_frame, width=50)
        self.dingtalk_key_entry.grid(row=1, column=1, pady=5, padx=10)

        ttk.Label(dingtalk_frame, text="AppSecret:").grid(row=2, column=0, sticky="w", pady=5)
        self.dingtalk_secret_entry = ttk.Entry(dingtalk_frame, width=50, show="*")
        self.dingtalk_secret_entry.grid(row=2, column=1, pady=5, padx=10)

        ttk.Button(dingtalk_frame, text="测试连接", command=self._test_dingtalk).grid(row=3, column=0, pady=10)
        ttk.Button(dingtalk_frame, text="保存", command=self._save_dingtalk).grid(row=3, column=1, pady=10, sticky="w")

        # 数据库配置
        db_frame = ttk.LabelFrame(scrollable_frame, text="数据库配置", padding=15)
        db_frame.pack(fill="x", pady=10)

        ttk.Label(db_frame, text="主机:").grid(row=0, column=0, sticky="w", pady=5)
        self.db_host_entry = ttk.Entry(db_frame, width=20)
        self.db_host_entry.grid(row=0, column=1, pady=5, padx=10)

        ttk.Label(db_frame, text="端口:").grid(row=0, column=2, sticky="w", pady=5)
        self.db_port_entry = ttk.Entry(db_frame, width=10)
        self.db_port_entry.grid(row=0, column=3, pady=5, padx=10)

        ttk.Label(db_frame, text="用户名:").grid(row=1, column=0, sticky="w", pady=5)
        self.db_user_entry = ttk.Entry(db_frame, width=20)
        self.db_user_entry.grid(row=1, column=1, pady=5, padx=10)

        ttk.Label(db_frame, text="密码:").grid(row=1, column=2, sticky="w", pady=5)
        self.db_pass_entry = ttk.Entry(db_frame, width=20, show="*")
        self.db_pass_entry.grid(row=1, column=3, pady=5, padx=10)

        ttk.Label(db_frame, text="数据库名:").grid(row=2, column=0, sticky="w", pady=5)
        self.db_name_entry = ttk.Entry(db_frame, width=20)
        self.db_name_entry.grid(row=2, column=1, pady=5, padx=10)

        ttk.Button(db_frame, text="保存", command=self._save_db).grid(row=2, column=3, pady=5, sticky="w")
        ttk.Button(db_frame, text="测试连接", command=self._test_db).grid(row=2, column=2, pady=5, sticky="e")

        # 对话记忆配置
        memory_frame = ttk.LabelFrame(scrollable_frame, text="对话记忆配置", padding=15)
        memory_frame.pack(fill="x", pady=10)

        ttk.Label(memory_frame, text="记忆轮数:").grid(row=0, column=0, sticky="w", pady=5)
        self.memory_rounds_spin = ttk.Spinbox(
            memory_frame, from_=0, to=50, width=10, font=("Microsoft YaHei", 9))
        self.memory_rounds_spin.grid(row=0, column=1, pady=5, padx=10, sticky="w")

        ttk.Label(memory_frame, text="（每轮=1次问答，设为0则关闭记忆）",
                  foreground="#888").grid(row=0, column=2, sticky="w", pady=5)

        ttk.Button(memory_frame, text="保存", command=self._save_memory_settings).grid(
            row=1, column=0, pady=10)

        # ngrok 穿透配置
        ngrok_frame = ttk.LabelFrame(scrollable_frame, text="ngrok 穿透配置", padding=15)
        ngrok_frame.pack(fill="x", pady=10)

        ttk.Label(ngrok_frame, text="固定域名:").grid(row=0, column=0, sticky="w", pady=5)
        self.ngrok_domain_entry = ttk.Entry(ngrok_frame, width=50)
        self.ngrok_domain_entry.grid(row=0, column=1, pady=5, padx=10, columnspan=2)

        ttk.Label(ngrok_frame, text="（启动服务时自动启动 ngrok 穿透）",
                  foreground="#888").grid(row=1, column=1, sticky="w", pady=0, columnspan=2)

        ttk.Button(ngrok_frame, text="保存", command=self._save_ngrok_settings).grid(
            row=2, column=0, pady=10)

        # 回调地址展示（只读）
        ttk.Label(ngrok_frame, text="回调地址:").grid(row=3, column=0, sticky="w", pady=5)
        self.ngrok_callback_label = ttk.Label(ngrok_frame, text="—", foreground="#1a5fb4",
                                               font=("Consolas", 9))
        self.ngrok_callback_label.grid(row=3, column=1, sticky="w", padx=10, columnspan=2)

        # 调试设置
        debug_frame = ttk.LabelFrame(scrollable_frame, text="调试设置", padding=15)
        debug_frame.pack(fill="x", pady=10)

        self.prompt_log_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            debug_frame, text="记录完整提示词到日志",
            variable=self.prompt_log_var,
            command=self._toggle_prompt_log
        ).grid(row=0, column=0, sticky="w", pady=5)

        ttk.Label(debug_frame, text="（开启后控制台会输出发给大模型的完整 instructions + messages）",
                  foreground="#888").grid(row=0, column=1, sticky="w", pady=5, padx=10)

        # 加载当前配置
        self._load_settings()

    # ==================== 功能方法 ====================

    def _load_settings(self):
        """加载配置到输入框"""
        self.openai_key_entry.insert(0, Config.OPENAI_API_KEY)
        self.openai_url_entry.insert(0, Config.OPENAI_BASE_URL)
        self.openai_model_combo.set(Config.OPENAI_MODEL)
        self.dingtalk_key_entry.insert(0, Config.DINGTALK_APP_KEY)
        self.dingtalk_secret_entry.insert(0, Config.DINGTALK_APP_SECRET)
        self.dingtalk_agent_id_entry.insert(0, Config.DINGTALK_AGENT_ID)
        self.db_host_entry.insert(0, Config.DB_HOST)
        self.db_port_entry.insert(0, Config.DB_PORT)
        self.db_user_entry.insert(0, Config.DB_USER)
        self.db_pass_entry.insert(0, Config.DB_PASSWORD)
        self.db_name_entry.insert(0, Config.DB_NAME)
        # 记忆轮数（从数据库 settings 表读取）
        memory_rounds = self.db.get_setting('memory_rounds', '10')
        self.memory_rounds_spin.set(memory_rounds)
        # ngrok 固定域名
        ngrok_domain = self.db.get_setting('ngrok_domain', '')
        self.ngrok_domain_entry.insert(0, ngrok_domain)
        if ngrok_domain:
            self.ngrok_callback_label.config(
                text=f"https://{ngrok_domain}/api/dingtalk/callback")
        # 提示词日志开关
        prompt_log = self.db.get_setting('prompt_log_enabled', '0')
        self.prompt_log_var.set(prompt_log == '1')

    def _save_openai(self):
        set_key(self.env_path, "OPENAI_API_KEY", self.openai_key_entry.get())
        set_key(self.env_path, "OPENAI_BASE_URL", self.openai_url_entry.get())
        set_key(self.env_path, "OPENAI_MODEL", self.openai_model_combo.get())
        load_dotenv(self.env_path, override=True)
        messagebox.showinfo("成功", "OpenAI 配置已保存")

    def _test_openai(self):
        """测试 Codex API 连接"""
        import requests, json
        try:
            api_key = self.openai_key_entry.get()
            base_url = self.openai_url_entry.get()
            model = self.openai_model_combo.get()

            response = requests.post(
                f'{base_url}/responses',
                headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
                json={
                    'model': model,
                    'input': [{'role': 'user', 'content': 'test'}],
                    'instructions': '回复ok即可',
                },
                timeout=30
            )

            if response.status_code == 200:
                # 尝试 JSON 解析
                try:
                    data = response.json()
                    text = data['output'][0]['content'][0]['text']
                except (json.JSONDecodeError, KeyError, IndexError):
                    # SSE 流式响应，提取文本
                    text = ""
                    for line in response.text.split('\n'):
                        if line.startswith('data: '):
                            try:
                                d = json.loads(line[6:])
                                if d.get('type') == 'response.output_text.delta':
                                    text += d.get('delta', '')
                            except json.JSONDecodeError:
                                continue
                messagebox.showinfo("成功", f"Codex API 连接成功！\n回复: {text}")
            else:
                messagebox.showerror("失败", f"连接失败: {response.status_code}\n{response.text[:200]}")
        except Exception as e:
            messagebox.showerror("失败", f"连接失败: {e}")

    def _test_dingtalk(self):
        """测试钉钉 API 连接（获取 access_token）"""
        import requests
        try:
            app_key = self.dingtalk_key_entry.get().strip()
            app_secret = self.dingtalk_secret_entry.get().strip()
            if not app_key or not app_secret:
                messagebox.showwarning("提示", "请填写 App Key 和 App Secret")
                return

            resp = requests.get(
                "https://oapi.dingtalk.com/gettoken",
                params={"appkey": app_key, "appsecret": app_secret},
                timeout=10,
            )
            data = resp.json()
            if data.get("errcode") == 0:
                token = data.get("access_token", "")
                messagebox.showinfo("成功", f"钉钉连接成功！\nToken: {token[:20]}...")
            else:
                messagebox.showerror("失败", f"连接失败: {data.get('errmsg', resp.text)}")
        except Exception as e:
            messagebox.showerror("失败", f"连接失败: {e}")

    def _save_dingtalk(self):
        set_key(self.env_path, "DINGTALK_APP_KEY", self.dingtalk_key_entry.get())
        set_key(self.env_path, "DINGTALK_APP_SECRET", self.dingtalk_secret_entry.get())
        set_key(self.env_path, "DINGTALK_AGENT_ID", self.dingtalk_agent_id_entry.get())
        load_dotenv(self.env_path, override=True)
        messagebox.showinfo("成功", "钉钉配置已保存")

    def _save_db(self):
        set_key(self.env_path, "DB_HOST", self.db_host_entry.get())
        set_key(self.env_path, "DB_PORT", self.db_port_entry.get())
        set_key(self.env_path, "DB_USER", self.db_user_entry.get())
        set_key(self.env_path, "DB_PASSWORD", self.db_pass_entry.get())
        set_key(self.env_path, "DB_NAME", self.db_name_entry.get())
        load_dotenv(self.env_path, override=True)
        messagebox.showinfo("成功", "数据库配置已保存")

    def _save_memory_settings(self):
        """保存记忆轮数到数据库 settings 表"""
        rounds = self.memory_rounds_spin.get().strip()
        try:
            rounds = int(rounds)
            if rounds < 0:
                rounds = 0
            elif rounds > 50:
                rounds = 50
        except ValueError:
            messagebox.showwarning("提示", "请输入有效数字（0-50）")
            return
        self.db.set_setting('memory_rounds', str(rounds))
        self.memory_rounds_spin.set(str(rounds))
        messagebox.showinfo("成功", f"记忆轮数已保存为 {rounds}")
        logger.info(f"记忆轮数已更新为 {rounds}")

    def _toggle_prompt_log(self):
        """切换提示词日志开关"""
        enabled = '1' if self.prompt_log_var.get() else '0'
        self.db.set_setting('prompt_log_enabled', enabled)
        logger.info(f"提示词日志已{'开启' if enabled == '1' else '关闭'}")

    def _save_ngrok_settings(self):
        """保存 ngrok 域名到数据库"""
        domain = self.ngrok_domain_entry.get().strip()
        self.db.set_setting('ngrok_domain', domain)
        if domain:
            callback_url = f"https://{domain}/api/dingtalk/callback"
            self.ngrok_callback_label.config(text=callback_url)
            messagebox.showinfo("成功",
                f"ngrok 域名已保存！\n\n"
                f"请在钉钉开发者后台 → 消息接收地址 填入：\n{callback_url}\n\n"
                f"SSL证书校验选【禁用】\n"
                f"固定域名只需配置一次，以后启动服务会自动连接。")
        else:
            self.ngrok_callback_label.config(text="—")
            messagebox.showinfo("成功", "ngrok 域名已清空，启动服务时不会自动启动 ngrok。")

    def _test_db(self):
        """测试数据库连接"""
        import pymysql
        try:
            conn = pymysql.connect(
                host=self.db_host_entry.get(),
                port=int(self.db_port_entry.get()),
                user=self.db_user_entry.get(),
                password=self.db_pass_entry.get(),
                database=self.db_name_entry.get(),
                charset='utf8mb4',
                connect_timeout=5
            )
            conn.close()
            messagebox.showinfo("成功", "数据库连接成功！")
        except Exception as e:
            messagebox.showerror("失败", f"数据库连接失败: {e}")

    # --- Agent 配置页测试 ---
    def _send_agent_test(self):
        msg = self.agent_chat_input.get().strip()
        if not msg:
            return
        self.agent_chat_input.delete(0, "end")

        # 显示用户消息（气泡）
        self._append_chat_bubble("user", msg)
        self.agent_route_label.config(text="思考中...")

        # 获取当前选中标签页
        if not self.current_tab_item:
            return
        current_tab_widget = self.current_tab_item["frame"]
        tab_name = self.current_tab_item["text"]

        # 判断测试模式
        use_routing = (tab_name == "路由配置")

        # 查找对应的 system_prompt（非路由模式时用）
        system_prompt = ""
        if not use_routing:
            if tab_name == "其他(兜底)":
                system_prompt = self.fallback_agent_editor.get("1.0", "end").strip()
            else:
                for row in self.intent_rows:
                    if row["tab"] is current_tab_widget:
                        editor = self.agent_editors.get(row["agent_key"])
                        if editor:
                            system_prompt = editor.get("1.0", "end").strip()
                        break

        # 获取记忆轮数配置，裁剪测试面板历史
        memory_rounds = int(self.db.get_setting('memory_rounds', '10'))
        if memory_rounds > 0 and self.test_chat_history:
            history = self.test_chat_history[-memory_rounds:]
        else:
            history = None

        # 异步调用
        def do_call():
            start = time.time()

            if use_routing:
                # 走完整路由流程（带历史上下文）
                intent_id, intent_name, reply = self.agent_manager.get_reply(
                    msg, history=history)
                result_label = f"{intent_name}"
            else:
                # 直接用选中 Agent 的 prompt（替换变量 + 带历史）
                if system_prompt:
                    resolved = self.agent_manager._resolve_variables(system_prompt)
                    reply = self.codex.chat(msg, resolved, history=history)
                else:
                    reply = self.codex.chat(msg, history=history)
                result_label = tab_name

            if not reply:
                reply = "AI 回复失败，请检查 API 配置。"

            elapsed = round(time.time() - start, 1)
            self.root.after(0, lambda r=reply, rl=result_label, e=elapsed, m=msg:
                           self._update_chat_result(rl, r, e, m))

        threading.Thread(target=do_call, daemon=True).start()

    def _update_chat_result(self, agent_name, reply, elapsed, user_msg=None):
        """更新对话结果到界面（气泡）+ 记录历史"""
        self.agent_route_label.config(text=f"{agent_name} ({elapsed}s)")
        self._append_chat_bubble("bot", reply, agent_name=agent_name)

        # 记录到测试面板历史（用于上下文记忆）
        if user_msg and reply:
            self.test_chat_history.append({
                'message': user_msg,
                'reply': reply
            })

    def _clear_agent_chat(self):
        self.chat_text.config(state="normal")
        self.chat_text.delete("1.0", "end")
        self.chat_text.config(state="disabled")
        self.agent_route_label.config(text="—")
        self.test_chat_history.clear()  # 清空历史记忆

    # --- Agent 配置 ---
    def _save_agent_prompt(self, agent_key):
        """保存单个 Agent Prompt 到数据库"""
        editor = self.agent_editors.get(agent_key)
        if not editor:
            return
        prompt = editor.get("1.0", "end").strip()

        # 找到对应 intent 的 db_id
        for row in self.intent_rows:
            if row["agent_key"] == agent_key:
                db_id = row.get("db_id")
                if db_id:
                    self.db.update_intent(db_id, agent_prompt=prompt)
                    messagebox.showinfo("成功", f"{row['name']} Prompt 已保存")
                else:
                    messagebox.showwarning("提示", "请先在路由配置页保存全部配置")
                return
        messagebox.showwarning("提示", "未找到对应意图")

    def _reset_agent_prompt(self, agent_key):
        """从数据库重置 Agent Prompt"""
        for row in self.intent_rows:
            if row["agent_key"] == agent_key:
                db_id = row.get("db_id")
                if db_id:
                    intent = self.db.get_intent(db_id)
                    if intent:
                        editor = self.agent_editors.get(agent_key)
                        if editor:
                            editor.delete("1.0", "end")
                            editor.insert("1.0", intent.get('agent_prompt', ''))
                        messagebox.showinfo("提示", f"{row['name']} Prompt 已重置")
                        return
                messagebox.showwarning("提示", "数据库中无此意图数据")
                return

    # --- 对话记录 ---
    def _load_conversations(self):
        for item in self.conv_tree.get_children():
            self.conv_tree.delete(item)
        try:
            records = self.db.get_conversations(limit=200)
            # 批量查用户城市信息，避免逐条查询
            city_cache = {}
            for r in records:
                uid = r.get('user_id', '')
                if uid and uid not in city_cache:
                    profile = self.db.get_user_profile(uid)
                    city_cache[uid] = profile.get('city', '') if profile else ''
                city = city_cache.get(uid, '')
                self.conv_tree.insert("", "end", values=(
                    str(r.get('created_at', '')),
                    r.get('user_name', ''),
                    city,
                    r.get('category', ''),
                    r.get('message', '')[:80],
                    r.get('reply', '')[:80],
                ))
        except Exception as e:
            logger.error(f"加载对话记录失败: {e}")

    def _export_conversations(self):
        """导出对话记录到 Excel"""
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, Alignment, PatternFill
        except ImportError:
            messagebox.showerror("缺少依赖",
                                 "需要安装 openpyxl 库：\n\npip install openpyxl")
            return

        records = self.db.get_conversations(limit=10000)
        if not records:
            messagebox.showinfo("提示", "当前没有对话记录可导出")
            return

        from tkinter import filedialog
        import datetime
        default_name = f"对话记录_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        file_path = filedialog.asksaveasfilename(
            title="导出对话记录",
            defaultextension=".xlsx",
            filetypes=[("Excel 文件", "*.xlsx")],
            initialfile=default_name,
        )
        if not file_path:
            return

        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "对话记录"

            # 表头
            headers = ["时间", "用户ID", "用户", "分类", "用户消息", "机器人回复"]
            header_font = Font(name="Microsoft YaHei", bold=True, size=11)
            header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
            header_text_color = Font(name="Microsoft YaHei", bold=True, size=11, color="FFFFFF")

            for col_idx, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col_idx, value=header)
                cell.font = header_text_color
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center", vertical="center")

            # 数据行
            for row_idx, r in enumerate(records, 2):
                ws.cell(row=row_idx, column=1, value=str(r.get('created_at', '')))
                ws.cell(row=row_idx, column=2, value=r.get('user_id', ''))
                ws.cell(row=row_idx, column=3, value=r.get('user_name', ''))
                ws.cell(row=row_idx, column=4, value=r.get('category', ''))
                ws.cell(row=row_idx, column=5, value=r.get('message', ''))
                ws.cell(row=row_idx, column=6, value=r.get('reply', ''))

            # 列宽
            col_widths = [20, 15, 12, 12, 50, 50]
            for col_idx, width in enumerate(col_widths, 1):
                ws.column_dimensions[chr(64 + col_idx)].width = width

            # 冻结首行
            ws.freeze_panes = "A2"

            wb.save(file_path)
            messagebox.showinfo("导出成功",
                                f"已导出 {len(records)} 条记录\n\n{file_path}")
        except Exception as e:
            logger.error(f"导出对话记录失败: {e}")
            messagebox.showerror("导出失败", f"导出时出错：\n{e}")

    # --- 服务控制（HTTP 回调模式）---
    def _start_server(self):
        if self.is_running:
            return

        port = Config.SERVER_PORT

        def run_flask():
            try:
                from flask import Flask, request, jsonify
                from message_handler import MessageHandler

                self.flask_app = Flask(__name__)
                handler = MessageHandler(self.db)

                @self.flask_app.route('/api/dingtalk/callback', methods=['POST'])
                def dingtalk_callback():
                    try:
                        data = request.json
                        text = (data.get('text', {}).get('content', '') or '').strip()
                        sender = data.get('senderNick', '?')
                        self._log(f"收到消息: {sender} - {text}")
                        reply = handler.handle_message(data)
                        if reply:
                            self._log(f"回复成功: {reply[:50]}...")
                        return jsonify({'success': True})
                    except Exception as e:
                        self._log(f"处理失败: {e}")
                        return jsonify({'error': str(e)}), 500

                @self.flask_app.route('/health', methods=['GET'])
                def health():
                    return jsonify({'status': 'ok'})

                from werkzeug.serving import make_server
                self.flask_server = make_server('0.0.0.0', port, self.flask_app)
                self._log(f"HTTP 服务已启动，监听端口 {port}")
                self.flask_server.serve_forever()
            except Exception as e:
                self._log(f"服务启动失败: {e}")
                self.root.after(0, self._stop_server)

        self.is_running = True
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status_label.config(text="运行中", foreground="green")
        self.server_thread = threading.Thread(target=run_flask, daemon=True)
        self.server_thread.start()

        # 自动启动 ngrok 穿透
        self._start_ngrok(port)

    def _start_ngrok(self, port):
        """自动启动 ngrok 穿透"""
        ngrok_domain = self.db.get_setting('ngrok_domain', '')
        if not ngrok_domain:
            self._log("未配置 ngrok 域名，跳过穿透（请在系统设置中配置）")
            return

        def run_ngrok():
            try:
                # 先杀掉可能残留的 ngrok 进程
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/f', '/im', 'ngrok.exe'],
                                   capture_output=True, timeout=5)
                time.sleep(1)

                # 启动 ngrok
                cmd = ['ngrok', 'http', str(port), f'--domain={ngrok_domain}']
                self.ngrok_process = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)

                self._log(f"ngrok 正在启动...")

                # 等待 ngrok 就绪，轮询本地 API
                for i in range(15):
                    time.sleep(2)
                    try:
                        resp = http_requests.get(
                            'http://127.0.0.1:4040/api/tunnels', timeout=3)
                        tunnels = resp.json().get('tunnels', [])
                        if tunnels:
                            public_url = tunnels[0].get('public_url', '')
                            callback_url = f"{public_url}/api/dingtalk/callback"
                            self._log(f"ngrok 穿透已就绪")
                            self._log(f"公网地址: {public_url}")
                            self._log(f"回调地址: {callback_url}")
                            return
                    except Exception:
                        continue

                # 超时
                if self.ngrok_process and self.ngrok_process.poll() is not None:
                    stderr = self.ngrok_process.stderr.read().decode('utf-8', errors='ignore')
                    self._log(f"ngrok 启动失败: {stderr[:200]}")
                else:
                    self._log("ngrok 启动超时，请检查网络连接")

            except FileNotFoundError:
                self._log("未找到 ngrok，请确认已安装 ngrok 并加入 PATH")
            except Exception as e:
                self._log(f"ngrok 启动异常: {e}")

        threading.Thread(target=run_ngrok, daemon=True).start()

    def _stop_server(self):
        # 停止 Flask
        if hasattr(self, 'flask_server') and self.flask_server:
            self.flask_server.shutdown()
            self.flask_server = None
            self._log("HTTP 服务已停止")

        # 停止 ngrok
        if self.ngrok_process:
            try:
                self.ngrok_process.terminate()
                self.ngrok_process.wait(timeout=5)
            except Exception:
                self.ngrok_process.kill()
            self.ngrok_process = None
            self._log("ngrok 穿透已停止")

        self.is_running = False
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.status_label.config(text="已停止", foreground="red")

    def _log(self, msg):
        """写入概览页运行日志"""
        import datetime
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        def _write():
            self.log_text.config(state="normal")
            self.log_text.insert("end", f"[{ts}] {msg}\n")
            self.log_text.config(state="disabled")
            self.log_text.see("end")
        self.root.after(0, _write)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = DingtalkGUI()
    app.run()
