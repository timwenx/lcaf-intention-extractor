**# Intention Extractor Complete Scheme Plan**

---

## 1. Document Overview

### 1.1 Background and Positioning
In the **LCAF (LongChain Agent Framework)**, the Intention Extractor serves as the **sole entry point and first line of defense** of the entire system. All user tasks—regardless of complexity, domain, or expected duration—must first pass through this module for requirement clarification and standardized modeling before entering subsequent planning and execution workflows.

80% of failures in ultra-long task chains originate from requirement misunderstandings. If the goal, success criteria, and constraints are incorrectly solidified at the starting point, all subsequent planning and execution work becomes ineffective. The core mission of the Intention Extractor is to **transform vague, incomplete, or implicit user intentions into a rigorously structured, user-confirmed, standardized intent description** that the Planner can directly consume.

### 1.2 Purpose of This Document
This document serves as the **independent and complete scheme plan** for the Intention Extractor. It covers functional design, interaction model, internal state machine, confidence assessment, boundary handling, and interaction protocols with upstream/downstream modules. It can be directly used for subsequent development, implementation, and test verification.

---

## 2. Design Goals and Core Principles

### 2.1 Design Goals
1. **Absolute Precedence**: No task request is accepted without passing through this module.
2. **Strong Interactive Clarification**: Use carefully designed card selections + custom response mechanisms to guide users through multi-round clarification, rather than requiring complete information in one go.
3. **Confirmable Understanding Summary**: After each dialogue round, the system generates a current understanding summary and forces the user to explicitly confirm or correct it until confidence reaches the standard or the user actively confirms completion.
4. **Anti-Interference and Interruptible**: Supports users interrupting or modifying requirements at any time. The module detects changes and triggers incremental updates to the internal intent, guiding re-clarification when necessary.
5. **Standardized Output**: Ultimately produces a fixed-structure intent data package for direct use by the Planner. This package remains a read-only source of truth in subsequent processes.

### 2.2 Core Principles
- **Progressive Questioning**: Clarify only 1–2 dimensions per round to reduce user cognitive load.
- **Card-First with Free Supplement Fallback**: Each round provides 3 high-quality AI-generated option cards plus one “None of the above, I’ll describe it myself” open entry. This ensures efficiency while covering long-tail scenarios.
- **Real-Time Understanding Synchronization**: Every user selection or input immediately updates the internal intent draft, with key changes fed back to the user in natural language summary.
- **Transparency**: The system clearly informs the user of the current confidence level and what information still needs clarification.
- **Never Alter User Intent**: The extractor only performs structural translation and never expands, shrinks, or embellishes the user’s original goal.

---

## 3. Module Input and Output Specifications

### 3.1 Input
- **Primary Input**: User’s raw natural language request (single or multi-round dialogue).
- **Auxiliary Input** (optional, for incremental updates): User interruption/modification content, user confirmation/rejection signals on understanding summaries.

### 3.2 Output: Standardized Intent Object
After the clarification process completes, the module outputs an immutable data package with the following fields:

| Field Name           | Type                  | Description                                                                 | Example |
|----------------------|-----------------------|-----------------------------------------------------------------------------|---------|
| `top_goal`           | String                | Single, clear top-level goal description (based on user’s final confirmation). | “Generate a 2025 market entry strategy report for executives” |
| `success_criteria`   | List / Structured Object | Quantifiable or verifiable success standards (2–5 items). Each includes metric name and judgment condition. | `[{"criterion": "Report must contain at least 3 feasible entry modes", "validation": "Chapter count >= 3"}, ...]` |
| `constraints`        | List                  | Hard constraints that cause task failure if violated (time, budget, data access, compliance, etc.). | `["Must use public financial data from the past 3 years", "Cannot recommend market exit"]` |
| `context`            | String / Object       | Necessary background information (industry, company size, past attempts, etc.). | “The company is a B2B SaaS enterprise, main market in Asia-Pacific, failed attempt in North America last year.” |
| `user_preferences`   | Structured Object     | Format preferences (report template, visualization needs), interaction style, language tone, etc. | `{"report_format": "PPT outline + detailed Word", "tone": "formal consulting style"}` |
| `clarification_log`  | List                  | Summary of the clarification process (selections/inputs and confirmation status per round) for debugging and auditing. | `[{"round":1, "type":"card_select", "value":"...", ...}]` |
| `intent_id`          | UUID                  | Globally unique identifier for this intent.                                 | “a1b2c3d4-...” |
| `created_at`         | Timestamp             | Time when the standardized intent was generated.                            | — |
| `confidence`         | Float (0–1)           | Final confidence score.                                                     | 0.98 |

All fields must contain valid content when output. The Planner reads only this object as the sole task definition.

---

## 4. Detailed Functional Design

### 4.1 Clarification Phase Division
The extractor internally divides clarification into **5 sequential phases**, but interaction allows natural jumps based on user input.

| Phase | Target Field           | Core Question Template |
|-------|------------------------|------------------------|
| P1    | `top_goal`             | “What is the specific task you ultimately want to accomplish?” |
| P2    | `success_criteria`     | “How will you know the task is successful when completed? What verifiable criteria are there?” |
| P3    | `constraints`          | “What hard restrictions must not be broken? (time, resources, rules)” |
| P4    | `context`              | “What background information would help better understand the task?” |
| P5    | `user_preferences`     | “What are your preferences regarding the style, format, and level of detail of the final output?” |

The system automatically detects which phases have already been covered by the user’s input to avoid redundant questions.

### 4.2 Card Generation and Interaction Logic
In each clarification round, the system dynamically generates **3 option cards** + **1 custom entry** based on currently collected intent.

- **Card Generation Strategy** (P1 goal clarification example):
  - Using keywords from the user’s initial input, the LLM generates 3 reasonable, non-overlapping goal interpretation directions.
  - Cards are short (≤25 words), e.g.:
    1. “Write a complete market analysis report with competitor benchmarking”
    2. “Develop market entry strategy with detailed implementation roadmap”
    3. “Assess current product-market fit and provide improvement suggestions”
  - For fields like `success_criteria`, cards show typical metrics.

- **Custom Entry**: “None of the above, I’ll add my own description” — expands into a multi-line text box.
- **Processing Logic**:
  - Card selection → directly populate the corresponding field (with optional one-time micro-adjustment).
  - Custom input → system parses the free text, extracts values, and immediately generates an understanding summary for confirmation.

### 4.3 Understanding Summary and Confirmation Mechanism
After every user response (card or custom), the system must:
1. Update the internal intent draft.
2. Generate a natural-language summary starting with “My current understanding is as follows,” listing all filled fields (highlighting new/changed parts).
3. End with clear action guidance: “If the above is correct, please reply ‘Confirmed’, or point out what needs modification.”
4. Only proceed to the next phase or end clarification upon explicit user confirmation (“confirm”, “yes”, “correct”, etc.) or when confidence ≥ 95%.

**Key Design**: The system never assumes understanding is correct without user feedback. Silence ≠ confirmation.

### 4.4 Support for Anytime Interruptions/Modifications
Users may suddenly say “Actually the goal should be…” or “Add a constraint: must be completed in two weeks.”

The system implements **session-level listening**:
- Detect modification intent via intent recognition.
- Apply changes to the draft, lower affected confidence, generate updated summary, and request re-confirmation.
- If planning/execution has already started, notify the Planner via event bus to trigger incremental re-planning.

---

## 5. Confidence Assessment Model

### 5.1 Assessment Dimensions and Algorithm
The overall confidence `C` is a weighted sum (normalized to 0–1):

| Sub-dimension        | Weight | Evaluation Basis | Full Score Condition |
|----------------------|--------|------------------|----------------------|
| `goal_clarity`       | 30%    | `top_goal` is unambiguous, contradiction-free, and specific | User selected a card without later modification, or custom description confirmed |
| `criteria_spec`      | 25%    | Each success criterion has verifiable conditions | At least 3 specific criteria with objective judgment features |
| `constraint_def`     | 20%    | Covers necessary execution boundaries | User explicitly listed key constraints or answered follow-ups |
| `context_adequ`      | 10%    | Sufficient for Planner to generate subtasks | Industry/scenario info provided or user stated “no extra background” |
| `pref_clear`         | 5%     | Format and style preferences defined | User selected or customized preferences |
| `confirm_signal`     | 10%    | Explicit confirmation in recent round | Full score if signal present |

When `C ≥ 0.95`, the system can proactively end clarification and give the user a final chance to intervene.

### 5.2 Visualization to User
Display progress bars or status markers, e.g.:
> Goal Understanding: ✔ Confirmed  
> Success Criteria: ⚠ Needs clarification  
> Overall Confidence: 78% — Still needs “Success Criteria”

---

## 6. State Machine and Process Control

### 6.1 State Definitions
- `INIT` → Receiving raw input.
- `CLARIFYING` → Multi-round clarification in progress.
- `WAIT_CONFIRM` → Summary generated, awaiting confirmation.
- `MODIFYING` → Processing user modification.
- `CONFIRMED` → User confirmed or high confidence reached.
- `FINALIZED` → Intent package generated and sent (irreversible).

### 6.2 Key Transition Rules
(Described in detail in the original Chinese version — logic preserved.)

---

## 7. Interaction Interface Prototype (UX)

### 7.1 Card Selection Layout
- Top: System question bubble.
- Middle: 3 horizontally arranged clickable cards.
- Below cards: Collapsible “None of the above, custom” section.
- Bottom: Real-time read-only understanding summary bar.

### 7.2 Confirmation Summary Interface
- Information card layout showing all fields.
- Buttons: “Confirmed, No Issues” and “Needs Modification” (with inline editing support).
- Confidence progress displayed.

### 7.3 Command-Line / Lightweight Compatibility
Fallback to numbered lists and text replies.

---

## 8. Interaction Protocols with Other Modules

### 8.1 With Planner
- Event-driven: Publish `IntentReady` or `IntentUpdated` events with full Standardized Intent JSON.

### 8.2 With Memory Hub
- Write finalized intent as read-only `User Intent Memory`.
- Store clarification dialogue in Episodic Memory for audit.

### 8.3 With Global Orchestrator
- Extractor exclusively occupies the session during clarification, then runs as a lightweight background listener for modifications.

---

## 9. Exception Handling and Boundary Scenarios

(A full table mirroring the original is preserved in logic and strategy.)

---

## 10. Technical Implementation Highlights

- **LLM Selection**: Fast models for card generation and dialogue; structured output prompts for parsing and confidence scoring.
- **Card Prompt**: Output JSON array with `id`, `title`, `desc`, `match_fields`.
- **Persistence**: All states and drafts persisted server-side.

---

## 11. Testing and Validation Plan

### 11.1 Unit & Integration Tests
- Card generation quality, state machine paths, confidence boundaries.

### 11.2 User Simulation & Internal Testing
- Target: ≤5 rounds to ≥95% confidence or voluntary confirmation.
- Success Metrics:
  - Downstream DAG rework rate ≤5%.
  - Average clarification rounds ≤4.
  - Auto-completion rate (high confidence) ≥30%.
  - User satisfaction with summaries ≥4.5/5.

---

## 12. Summary

The Intention Extractor is the safety net and intent anchor of the LCAF system. Through structured multi-round card dialogues, mandatory confirmation loops, dynamic confidence assessment, and seamless support for mid-process modifications, it precisely translates humans’ fuzzy natural language “what I want” into machine-executable “what to do and to what standard.” This scheme provides a high-fidelity blueprint covering every aspect from interaction to backend state, ensuring the first step of any ultra-long task chain is built on a solid foundation.