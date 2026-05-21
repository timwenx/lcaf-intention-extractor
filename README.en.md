# LCAF — Intention Extractor

[中文](./README.md)

The first core module of the **LongChain Agent Framework (LCAF)** — the Intention Extractor.

This module serves as the **sole entry point and first line of defense** of the entire LCAF system. All user tasks must pass through this module for requirement clarification and standardized modeling before entering subsequent planning (Planner) and execution (Executor) workflows.

> 📖 For the complete design document, see [Intention Extractor Complete Scheme Plan.md](./Intention%20Extractor%20Complete%20Scheme%20Plan.md)

---

## Why an Intention Extractor?

In ultra-long task chains, **80% of failures originate from requirement misunderstandings at the very beginning**. If the goal, success criteria, and constraints are incorrectly solidified at the starting point, all subsequent planning and execution work becomes ineffective.

The core mission of the Intention Extractor is to **transform vague, incomplete, or implicit user intentions into a rigorously structured, user-confirmed, standardized intent description** that the Planner can directly consume.

---

## ✨ Key Features

- **Multi-Round Clarification Dialogue** — Guides users through progressive intent refinement via card selection + custom response mechanisms
- **Dynamic Option Cards** — Each round generates 3 AI-crafted option cards + 1 custom input entry
- **Real-Time Understanding Summary** — Auto-generates a summary after each round; only advances upon explicit user confirmation
- **Confidence Assessment** — 6-dimension weighted scoring model; auto-completes clarification when confidence ≥ 95%
- **Anytime Interruption/Modification** — Supports user modifications at any point with automatic incremental updates
- **Standardized Output** — Produces a fixed-structure Intent object as the single source of truth for downstream modules

---

## Project Structure

```
long-agent/
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI application entry
│   │   ├── config.py                  # Global config (pydantic-settings)
│   │   ├── routers/
│   │   │   └── intent.py              # API routes (chat + config + intent query)
│   │   ├── services/
│   │   │   ├── intent_service.py      # Intent extraction business logic
│   │   │   └── session_service.py     # Session state management
│   │   ├── graph/
│   │   │   ├── state.py               # LangGraph state definition
│   │   │   └── intention_graph.py     # StateGraph main graph
│   │   ├── nodes/
│   │   │   ├── detect_intent.py       # Node: detect user input type
│   │   │   ├── update_draft.py        # Node: update intent draft
│   │   │   ├── evaluate_confidence.py # Node: confidence assessment
│   │   │   ├── generate_cards.py      # Node: generate option cards
│   │   │   ├── generate_summary.py    # Node: generate understanding summary
│   │   │   └── finalize_intent.py     # Node: finalize intent object
│   │   ├── schemas/
│   │   │   └── intent.py              # Pydantic data models
│   │   └── llm/
│   │       └── factory.py             # LLM factory (OpenAI / Anthropic)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── views/
│   │   │   ├── ChatView.vue           # Main chat interface
│   │   │   └── ConfigView.vue         # LLM configuration page
│   │   ├── components/
│   │   │   ├── IntentCard.vue         # Option card component
│   │   │   └── UnderstandingSummary.vue # Confidence panel
│   │   ├── stores/
│   │   │   └── intentStore.ts         # Pinia state management
│   │   ├── api/
│   │   │   └── intent.ts              # API request wrapper
│   │   └── types/
│   │       └── intent.ts              # TypeScript type definitions
│   ├── vite.config.ts
│   └── package.json
├── Intention Extractor Complete Scheme Plan.md   # Complete design document
└── README.md
```

---

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+
- OpenAI API Key or Anthropic API Key

### 1. Start the Backend

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# API Key is set via the frontend "⚙️ LLM Config" page — no need to edit .env manually

# Start the server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs available at: http://localhost:8000/docs

### 2. Start the Frontend

```bash
cd frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

Frontend available at: http://localhost:5173

### 3. Configure LLM

After opening the frontend, click **⚙️ LLM Config** in the top-right corner. Select a Provider (OpenAI / Anthropic), enter your API Key and optional Base URL, then save to start using.

---

## 🧠 Core Design

### State Machine (Scheme §6)

```
INIT ──► CLARIFYING ──► WAIT_CONFIRM ──► CONFIRMED ──► FINALIZED
              ▲               │
              └── MODIFYING ◄─┘  (User can modify intent at any time)
```

### LangGraph Node Flow

```
User Input
    ↓
detect_intent (classify: confirm / modify / new info)
    ├─ Confirm   → evaluate_confidence → [≥95%] → finalize_intent → END
    │                                     [<95%]  → generate_cards → generate_summary → END
    ├─ Modify    → update_draft → evaluate_confidence → ...
    └─ New Info  → update_draft → evaluate_confidence → ...
```

### Confidence Weighted Model (Scheme §5.1)

| Dimension | Weight | Description |
|-----------|--------|-------------|
| Goal Clarity `goal_clarity` | 30% | Is top_goal unambiguous and contradiction-free? |
| Criteria Specificity `criteria_spec` | 25% | Are success criteria verifiable? |
| Constraint Definition `constraint_def` | 20% | Do constraints cover necessary boundaries? |
| Context Adequacy `context_adequ` | 10% | Is background info sufficient for planning? |
| Preference Clarity `pref_clear` | 5% | Are format/style preferences defined? |
| Confirmation Signal `confirm_signal` | 10% | Did user explicitly confirm? |

### Standardized Intent Output

```json
{
  "top_goal": "Generate a 2025 market entry strategy report",
  "success_criteria": [
    {"criterion": "Report must contain at least 3 feasible entry modes", "validation": "Chapter count >= 3"}
  ],
  "constraints": ["Must use public financial data from the past 3 years"],
  "context": "The company is a B2B SaaS enterprise, main market in Asia-Pacific",
  "user_preferences": {"report_format": "PPT outline + detailed Word", "tone": "formal consulting style"},
  "confidence": 0.98
}
```

---

## 🔌 API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/intent/sessions` | Create a new session |
| POST | `/api/intent/sessions/{id}/chat` | Send a user message |
| GET | `/api/intent/sessions/{id}/intent` | Get the finalized intent object |
| GET | `/api/intent/config` | Get current LLM configuration |
| POST | `/api/intent/config` | Save LLM configuration |

---

## 🔗 Future Extension (Planner Integration)

After the intent is finalized in `finalize_intent.py`, it can be connected to the Planner via:

1. **Polling** — Planner reads intent via `GET /api/intent/sessions/{id}/intent`
2. **Event-Driven** — Publish an event to a message bus (Redis/Kafka) in `finalize_intent.py` to trigger the Planner

---

## 🛠 Tech Stack

| Layer | Technologies |
|-------|-------------|
| Backend | Python 3.11 · FastAPI · LangGraph · LangChain |
| LLM | OpenAI GPT-4o / Anthropic Claude |
| Frontend | Vue 3 · TypeScript · Vite · Pinia · Naive UI |

---

## 📄 License

MIT License
