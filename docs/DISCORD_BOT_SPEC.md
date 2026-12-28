# Discord bot — technical specification (Phase 2)

Status: approved for implementation planning.  
Foundation: Phase 1 (`agent/tools`, `db/crud`, staged parse → split → debt → commit).

---

## 1. Product decisions (locked)


| Topic                     | Decision                                                    |
| ------------------------- | ----------------------------------------------------------- |
| Bot scope                 | One application; **multi-guild** supported                  |
| Guild in schema           | `guild_id` **on guild-scoped data from day one**            |
| Session scope             | **One active split session per channel** (`channel_id`)     |
| Concurrent `/split start` | **Option B** — prompt to cancel existing; see §3            |
| Approvals                 | **Any linked participant** on the session                   |
| `People`                  | **Global** (not per-guild); link Discord user → `people_id` |
| Intake                    | **Slash commands + modals** (no ReAct chat on Discord)      |
| Database                  | **SQLite** first; schema portable to Postgres               |
| Hosting                   | **Local test first**; provider TBD                          |


---



## 2. Architecture

```
discord/
  bot.py                 # Application entry, extension load
  config.py              # DISCORD_TOKEN, paths, limits
  views.py               # Buttons: approve, revise, cancel, yes/no conflict
  modals.py              # Notes, re-parse hint, profile link
  cogs/
    profile.py             # /link, profile helpers
    group.py               # /group create, add, list
    split.py               # /split start, cancel, conflict flow
    balances.py            # /balances, /debts, /settle
  session_store.py         # Load/save BillSession by guild_id + channel_id
  workflow.py              # Stage runners (parse, split, debt, commit) — thin wrapper over Phase 1
  formatters.py            # Embeds for parse / split / debt
```

Shared logic (unchanged behavior):

- `agent.tools.bill_parser.parse_bill`
- `agent.tools.split_engine.calculate_split`
- `agent.tools.debt_simplifier.simplify_debts`
- `db.crud` — `insert_bill`, `insert_splits`, `compute_nets_with_pending_bill`, `compute_nets`, `insert_settlement`, groups

Library: **discord.py** 2.x (slash commands, views, modals) unless overridden at implementation time.

---



## 3. Concurrent session handling (Option B)

**Key:** `(guild_id, channel_id)` → at most one session with `status = active`.

### 3.1 `/split start` when no active session

1. Validate caller is **linked** (`discord_user_id` → `People`).
2. Collect intake via **follow-up slash options + modals** (attachment, group/participants, payer, notes).
3. Create `bill_sessions` row `status=active`, `stage=intake|parse` (after intake complete).



### 3.2 `/split start` when active session exists

Post an **ephemeral or channel message** (implementation choice: ephemeral to caller only vs channel-visible):

> A split is already in progress in this channel. Cancel it and start a new one?

Buttons: **[Yes, cancel and start new]** · **[No, continue existing]**


| Action  | Who may click                                       | Result                                                                                                                     |
| ------- | --------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| **Yes** | Session **initiator** or **any linked participant** | Mark current session `cancelled`; run `/split start` intake from step 3.1                                                  |
| **No**  | Anyone (typically the caller)                       | Dismiss prompt; **leave active session unchanged**; second start is **ignored** until user runs `/split start` again later |


No automatic start after **No** — user must invoke `/split start` again when ready.

### 3.3 `/split cancel`

- **Who:** initiator or any linked participant.
- **Effect:** `status=cancelled`, clear in-memory view cache; channel may start fresh with `/split start`.



### 3.4 Session expiry

- `updated_at` + TTL (5min) → auto-`cancelled` or `expired` so stuck sessions do not block channels forever.

---



## 4. Session state machine

Stages align with CLI `agent.workflow_state.Stage`:

```
bill + payer → roster select → roster confirm (table) → parse → split → debt → commit → done
                ↑ user approval gates: parse, split, debt
```


| Stage    | Stored fields (JSON blob or columns)                           | User-facing                                     |
| -------- | -------------------------------------------------------------- | ----------------------------------------------- |
| `intake` | `image_path`, `member_ids`, `paid_by_id`, `notes`, `group_id?` | Slash + modals                                  |
| `parse`  | `parsed_bill`                                                  | Approve / Revise / Cancel                       |
| `split`  | `split_result`                                                 | Approve / Revise / Cancel                       |
| `debt`   | `nets_preview`, `debt_preview`                                 | Approve / Cancel (revise → back to split notes) |
| `commit` | `committed_bill_id`                                            | Confirmation embed                              |
| terminal | `status`: `done` | `cancelled` | `expired`                     | —                                               |


**Approve** (parse / split / debt): advance stage and run next automated step.  
**Revise** (parse / split): modal → re-parse or re-split; stay on same stage until approve.  
**Cancel** at any approval gate: `status=cancelled`.

**Authorization for buttons:** `interaction.user.id` linked to `people_id` ∈ `session.member_ids`.

---



## 5. Slash commands (MVP)



### 5.1 Profile


| Command | Description                                                                                                                |
| ------- | -------------------------------------------------------------------------------------------------------------------------- |
| `/link` | Modal: display name (default Discord name), diet `veg`/`non_veg`, drinks yes/no → upsert global `People` + `discord_links` |




### 5.2 Groups (guild-scoped)


| Command         | Description                                       |
| --------------- | ------------------------------------------------- |
| `/group create` | `name` → `Groups` with `guild_id`                 |
| `/group add`    | `group`, user(s) → must be linked; `GroupMembers` |
| `/group list`   | Groups for this `guild_id`                        |


Group name unique per `(guild_id, name)`.

### 5.3 Split


| Command         | Description                                                                                                                       |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `/split start`  | Attachment (bill image), `group` **or** `participants` (multi-user), `paid_by` (user), optional `notes` string → conflict flow §3 |
| `/split cancel` | Cancel active session in this channel                                                                                             |


Participant resolution: Discord user → `discord_links` → `people_id`. Reject unlinked users with instruction to `/link`.

### 5.4 Balances


| Command     | Description                                                          |
| ----------- | -------------------------------------------------------------------- |
| `/balances` | Nets for linked members in guild (or filter: group) — `compute_nets` |
| `/debts`    | `simplify_debts` on same set                                         |
| `/settle`   | `from`, `to`, `amount` — same semantics as CLI                       |


---



## 6. Approval UI (buttons)

Persistent view bound to `session_id` (custom_id prefix includes session id).


| Stage | Buttons                                               |
| ----- | ----------------------------------------------------- |
| Parse | Approve · Revise (modal: optional hint) · Cancel      |
| Split | Approve · Revise (modal: notes) · Cancel              |
| Debt  | Approve · Revise (returns to split revision) · Cancel |


On **Approve (debt)** → `commit` → `insert_bill` + `insert_splits` → `status=done`.

Embeds: reuse field layout from `agent/cli_display.py` (items table, split breakdown, warnings, payments list).

---



## 7. Database schema (additions)

SQLite first; use `String` for Discord snowflakes.

### 7.1 `discord_links`


| Column            | Type             | Notes         |
| ----------------- | ---------------- | ------------- |
| `id`              | PK               |               |
| `discord_user_id` | String, unique   |               |
| `people_id`       | FK → `people.id` | global person |
| `linked_at`       | DateTime         |               |




### 7.2 `groups` (alter)


| Column     | Type                                           | Notes                                                  |
| ---------- | ---------------------------------------------- | ------------------------------------------------------ |
| `guild_id` | String, nullable → required for Discord groups |                                                        |
| Unique     | `(guild_id, name)`                             | CLI-created groups may use `guild_id=NULL` or sentinel |




### 7.3 `bill_sessions`


| Column                     | Type     | Notes                                                |
| -------------------------- | -------- | ---------------------------------------------------- |
| `id`                       | PK       |                                                      |
| `guild_id`                 | String   |                                                      |
| `channel_id`               | String   | session key with guild                               |
| `initiator_discord_id`     | String   |                                                      |
| `status`                   | Enum     | `active`, `done`, `cancelled`, `expired`             |
| `stage`                    | Enum     | `intake`, `parse`, `split`, `debt`, `commit`, `done` |
| `state_json`               | Text     | WorkflowState-compatible blob                        |
| `created_at`, `updated_at` | DateTime | TTL / expiry                                         |


**Constraint:** one `active` session per `(guild_id, channel_id)` (unique partial index where `status='active'`).

### 7.4 `bills` (optional audit)


| Column               | Type             | Notes                     |
| -------------------- | ---------------- | ------------------------- |
| `guild_id`           | String, nullable |                           |
| `channel_id`         | String, nullable |                           |
| `discord_message_id` | String, nullable | source attachment message |




### 7.5 `people`

No `guild_id` — remains global.

---



## 8. Attachments

1. Download Discord attachment to temp file under `data/bills/{guild_id}/`.
2. Pass path to `parse_bill`.
3. Store path or CDN URL in `Bills.image_url`.

Max size: enforce Discord limit; reject with clear error.

---



## 9. Environment variables


| Variable                 | Required | Description     |
| ------------------------ | -------- | --------------- |
| `DISCORD_TOKEN`          | Yes      | Bot token       |
| `DISCORD_APPLICATION_ID` | Yes      | For slash sync  |
| `ANTHROPIC_API_KEY`      | Yes      | Same as Phase 1 |
| `LLM_MODEL`              | Yes      |                 |
| `DATABASE_URL`           | Yes      | `sqlite:///...` |
| `OCR_MODEL`              | No       |                 |
| `BILL_SESSION_TTL_HOURS` | No       | Default 24      |


---



## 10. Intake flow detail (`/split start`)

1. Check link for initiator.
2. Conflict check §3.
3. **Attachment** — required image.
4. **Participants** — `group` xor multi-select users (all linked).
5. **Paid by** — one participant.
6. **Notes** — optional (modal if string too long for option).
7. Validate: `paid_by_id ∈ member_ids` (same as CLI).
8. Set `stage=parse`, run OCR+LLM, post parse embed + approval view.

No LLM intake agent on Discord for MVP.

---



## 11. Implementation phases


| Phase  | Deliverable                                        |
| ------ | -------------------------------------------------- |
| **2a** | Schema migration; `/link`; `discord` package boots |
| **2b** | `/group `*; session store; conflict UI §3          |
| **2c** | `/split start` through parse approve/revise        |
| **2d** | Split + debt stages + commit                       |
| **2e** | `/balances`, `/debts`, `/settle`; TTL; tests       |
| **2f** | README deployment section when provider chosen     |


---



## 12. Testing strategy


| Layer         | Approach                                                               |
| ------------- | ---------------------------------------------------------------------- |
| Workflow      | Unit test `workflow.py` with mocked parser/split (reuse Phase 1 tests) |
| Session store | SQLite in-memory; concurrent start yes/no/cancel                       |
| Discord       | Manual test guild; dev bot token                                       |


---



## 13. Out of scope (MVP)

- ReAct conversational intake on Discord
- Per-guild `People` profiles
- Postgres hosting (schema only prepared)
- Automatic settlement from debt approve (use `/settle`)

---



## Revision history


| Date       | Change                                                                               |
| ---------- | ------------------------------------------------------------------------------------ |
| 2025-12-27 | Initial spec: multi-guild, global people, Option B concurrent sessions, slash/modals |


