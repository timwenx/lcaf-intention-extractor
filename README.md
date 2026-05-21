# LCAF — Intention Extractor | 意图提取器

[English](./README.en.md)

**LongChain Agent Framework (LCAF)** 的第一个核心模块 —— 意图提取器（Intention Extractor）。

本模块是整个 LCAF 系统的**唯一入口和第一道防线**。所有用户任务在进入后续的规划（Planner）和执行（Executor）流程之前，必须先经过本模块进行需求澄清和标准化建模。

> 📖 完整设计方案请参阅 [Intention Extractor Complete Scheme Plan.md](./Intention%20Extractor%20Complete%20Scheme%20Plan.md)

---

## 为什么需要意图提取器？

在超长任务链中，**80% 的失败源于最初的需求理解偏差**。如果目标、成功标准和约束在起点就被错误固化，后续所有的规划和执行都将无效。

意图提取器的核心使命是将用户模糊、不完整的自然语言意图，转化为**结构化、用户确认过的、标准化的意图描述**，供 Planner 直接消费。

---

## ✨ 核心特性

- **多轮澄清对话** — 通过卡片选择 + 自定义回复机制，引导用户逐步完善意图
- **动态选项卡片** — 每轮 AI 生成 3 张高质量选项卡片 + 1 个自定义输入入口
- **实时理解摘要** — 每轮对话后自动生成理解摘要，用户确认后才进入下一阶段
- **置信度评估** — 6 维加权评分模型，置信度 ≥ 95% 可自动结束澄清
- **随时中断/修改** — 支持用户在任意时刻修改意图，自动触发增量更新
- **标准化输出** — 最终产出固定结构的 Intent 对象，作为下游唯一数据源

---

## 项目结构

```
long-agent/
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI 应用入口
│   │   ├── config.py                  # 全局配置（pydantic-settings）
│   │   ├── routers/intent.py          # API 路由
│   │   ├── services/
│   │   │   ├── intent_service.py      # 意图提取业务逻辑
│   │   │   └── session_service.py     # 会话状态管理
│   │   ├── graph/
│   │   │   ├── state.py               # LangGraph 状态定义
│   │   │   └── intention_graph.py     # StateGraph 主图
│   │   ├── nodes/
│   │   │   ├── detect_intent.py       # 节点：检测用户输入类型
│   │   │   ├── update_draft.py        # 节点：更新意图草稿
│   │   │   ├── evaluate_confidence.py # 节点：置信度评估
│   │   │   ├── generate_cards.py      # 节点：生成选项卡片
│   │   │   ├── generate_summary.py    # 节点：生成理解摘要
│   │   │   └── finalize_intent.py     # 节点：最终化意图对象
│   │   ├── schemas/
│   │   │   └── intent.py              # Pydantic 数据模型
│   │   └── llm/
│   │       └── factory.py             # LLM 工厂（OpenAI / Anthropic）
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── views/
│   │   │   ├── ChatView.vue           # 主聊天界面
│   │   │   └── ConfigView.vue         # LLM 配置页面
│   │   ├── components/
│   │   │   ├── IntentCard.vue         # 选项卡片组件
│   │   │   └── UnderstandingSummary.vue # 置信度面板
│   │   ├── stores/
│   │   │   └── intentStore.ts         # Pinia 状态管理
│   │   ├── api/
│   │   │   └── intent.ts              # API 请求封装
│   │   └── types/
│   │       └── intent.ts              # TypeScript 类型定义
│   ├── vite.config.ts
│   └── package.json
├── Intention Extractor Complete Scheme Plan.md   # 完整设计方案
└── README.md
```

---

## 🚀 快速启动

### 前置要求

- Python 3.11+
- Node.js 18+
- OpenAI API Key 或 Anthropic API Key

### 1. 启动后端

```bash
cd backend

# 创建虚拟环境
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# API Key 通过前端「⚙️ LLM 配置」页面设置，无需手动编辑 .env

# 启动服务
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

启动后访问 API 文档：http://localhost:8000/docs

### 2. 启动前端

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev
```

前端访问地址：http://localhost:5173

### 3. 配置 LLM

打开前端页面后，点击右上角 **⚙️ LLM 配置**，选择 Provider（OpenAI / Anthropic），填入 API Key 和可选的 Base URL，保存即可开始使用。

---

## 🧠 核心设计

### 状态机（方案第 6 章）

```
INIT ──► CLARIFYING ──► WAIT_CONFIRM ──► CONFIRMED ──► FINALIZED
              ▲               │
              └── MODIFYING ◄─┘  （用户随时修改意图）
```

### LangGraph 节点流程

```
用户输入
    ↓
detect_intent（判断：确认 / 修改 / 新信息）
    ├─ 确认  → evaluate_confidence → [≥95%] → finalize_intent → END
    │                                [<95%]  → generate_cards → generate_summary → END
    ├─ 修改  → update_draft → evaluate_confidence → ...
    └─ 新信息 → update_draft → evaluate_confidence → ...
```

### 置信度加权模型（方案第 5.1 章）

| 维度 | 权重 | 说明 |
|------|------|------|
| 目标清晰度 `goal_clarity` | 30% | top_goal 是否明确、无矛盾 |
| 标准明确性 `criteria_spec` | 25% | 成功标准是否可验证 |
| 约束完整性 `constraint_def` | 20% | 约束条件是否覆盖必要边界 |
| 背景充分性 `context_adequ` | 10% | 背景信息是否足以支撑规划 |
| 偏好清晰度 `pref_clear` | 5% | 格式/风格偏好是否定义 |
| 确认信号 `confirm_signal` | 10% | 用户是否显式确认 |

### 标准化意图输出

```json
{
  "top_goal": "生成一份 2025 年市场进入策略报告",
  "success_criteria": [
    {"criterion": "报告包含至少 3 种可行的进入模式", "validation": "章节数 >= 3"}
  ],
  "constraints": ["必须使用过去 3 年的公开财务数据"],
  "context": "公司是 B2B SaaS 企业，主要市场在亚太地区",
  "user_preferences": {"report_format": "PPT 大纲 + 详细 Word", "tone": "正式咨询风格"},
  "confidence": 0.98
}
```

---

## 🔌 API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/intent/sessions` | 创建新会话 |
| POST | `/api/intent/sessions/{id}/chat` | 发送用户消息 |
| GET | `/api/intent/sessions/{id}/intent` | 获取最终意图对象 |
| GET | `/api/intent/config` | 获取当前 LLM 配置 |
| POST | `/api/intent/config` | 保存 LLM 配置 |

---

## 🔗 后续扩展（接入 Planner）

`finalize_intent.py` 节点在意图最终化后，可通过以下方式对接 Planner：

1. **轮询模式** — Planner 通过 `GET /api/intent/sessions/{id}/intent` 获取意图
2. **事件驱动** — 在 `finalize_intent.py` 中发布事件到消息总线（Redis/Kafka），触发 Planner 启动

---

## 🛠 技术栈

| 层 | 技术 |
|----|------|
| 后端 | Python 3.11 · FastAPI · LangGraph · LangChain |
| LLM | OpenAI GPT-4o / Anthropic Claude |
| 前端 | Vue 3 · TypeScript · Vite · Pinia · Naive UI |

---

## 📄 许可证

MIT License
