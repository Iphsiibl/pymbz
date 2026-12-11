# sales_assistant · 智能营销领域

> 负责人：组员 2
> 需求依据：需求书 §8.1（FR-001 ~ FR-006）、§7.1、§9.1.1；验收 ACC-001~004、ACC-014；决策 D-11 / D-13 / D-14

## 1. 领域职责

把「想学编程」这类模糊咨询，通过多轮对话引导到二级分类，推荐**真实存在**的课程，收集留资，并把每轮对话落库：

1. **分类引导（FR-001）**：一级分类固定四个（人工智能 / 前端开发 / 后端开发 / 数据库开发），二级来自 `course.subject_level2` 去重；模糊意向主动追问，用户拿不定主意时引导找老师。
2. **课程推荐（FR-002）**：定位到二级后实时查 `course` 表，返回课程名 / 时长 / 简介；无匹配时返回空数组并如实告知，**不编造**（ACC-014）。
3. **报名就业 / 学习咨询（FR-003、FR-004）**：按关键词识别后走 FAQ 分支回答。
4. **线索留资（FR-005）**：`phone` 与 `wechat` 至少一个，落 `lead` 表。
5. **会话记录（FR-006）**：每轮落 **两条** `conversation_message`（user + assistant，`source=sales`）。

## 2. 分层结构

```text
contexts/sales_assistant/
├── domain/
│   ├── value_objects.py   # Intent / Course / CategoryTree / 意图与动作枚举、一级分类常量
│   ├── intent.py          # 意图识别与分类引导状态机（纯函数，支持按历史重放）
│   ├── course_match.py    # 分类树构建、按一级+二级筛课程（无匹配返回 []）
│   ├── lead.py            # 留资校验与脱敏（LeadDraft.masked_contact）
│   ├── errors.py          # SalesLeadInvalidError(50002) / SalesCourseNotFoundError(50001)
│   └── ports.py           # 5 个端口 + DialogueTurn / ReplyRequest / ReplyResult / LeadRecord
├── application/
│   ├── chat.py            # SalesChatUseCase：历史重放→意图→查课→话术→写记忆→落两条
│   └── lead.py            # SubmitLeadUseCase：校验→落库→输出 +08:00 时间
├── infrastructure/
│   ├── catalog.py         # SqlCourseCatalog（一级条件下推 SQL）+ CategoryTreeCache（会话内 + TTL 快照）
│   ├── repository.py      # SqlConversationRepository / SqlLeadRepository
│   ├── memory.py          # MemoryStoreAdapter（包装 shared InMemoryMemory）
│   └── reply.py           # LLMReplyComposer：LLM + 禁词/编造校验 + 重试一次 + 确定性兜底
└── interface/
    ├── schemas.py         # Pydantic v2 请求模型（camelCase）
    ├── dependencies.py    # 依赖注入（进程内缓存与记忆单例 + reset_sales_state）
    └── routes.py          # POST /chat、POST /leads，统一 ok() 信封
```

## 3. 端口与实现

| 端口 | 职责 | 实现 |
|---|---|---|
| `CourseCatalogPort` | 分类树（会话内缓存）、按一级查课程 | `SqlCourseCatalog` |
| `ConversationRepositoryPort` | 一次写两条 `conversation_message` | `SqlConversationRepository` |
| `LeadRepositoryPort` | 写 `lead`，返回 leadId + created_at | `SqlLeadRepository` |
| `ReplyComposerPort` | 生成话术，内部消化 LLM 异常 | `LLMReplyComposer` |
| `DialogueMemoryPort` | 运行期多轮上下文（不入库） | `MemoryStoreAdapter` |

## 4. API

| 方法 | 路径（完整） | 说明 |
|---|---|---|
| POST | `/api/v1/sales/chat` | 契约 §2.2：`conversationId` / `message` / `userId` → `reply` / `intent` / `courses` / `needLead` / `recorded` |
| POST | `/api/v1/sales/leads` | 契约 §2.3：`phone` / `wechat` / `intentDirection` / `remark` / `conversationId` → `leadId` / `createdAt` |

`conversationId` **由前端在打开窗口时生成**，关窗重开视为新会话；后端不自造。

## 5. 业务红线（改代码前先看）

1. **不编造**：`courses` 只来自 `course` 表；无匹配返回 `[]`，`reply` 如实告知并引导留资。
2. **话术不得出现课时与价格**（D-11）：`courses[].durationSeconds` 照常返回，但 `reply` 文本里不能提；`reply.py` 有禁词校验，兜底话术也受同一约束。
3. **手机号展示必须脱敏**：日志统一用 `LeadDraft.masked_contact`（内部走 `string_util.mask_phone`）。
4. **多轮记忆与落库分离**：`MemoryPort` 只放运行期上下文，`conversation_message` 只用于落库/查询，不要互相顶替。
5. **不 import `teaching_assistant`**：会话记录是共用**表**，不是共用代码。

## 6. 依赖与已知限制

- 只依赖 `shared.common`、`shared.infrastructure`（db / llm / memory）与自身四层；`lint-imports` 强制。
- 课程数据按决策 D-14 **档位 A（数据快照）**：运行时只读本地 `course` 表，零上游依赖；上游响应报文齐备后换 HTTP 适配器即可，领域层不动。
- `course` 表**没有时长列**，`durationSeconds` 由该课程下 `video.duration_seconds` 求和推导；没有视频的课程记 0（不编造）。
- 会话记忆是**进程内** `InMemoryMemory`：多 worker / 重启后上下文丢失，会退化为「重新引导分类」，但不会报错（`tests/test_sales_application.py::test_lost_memory_degrades_to_first_turn_without_crashing`）。
- 主应用挂载依赖组长在 `api/routes/sales.py` 取消注释聚合；聚合前 `USE_MOCK` 保持 `true`。

## 7. 本地验证

```bash
.\.venv\Scripts\python.exe -m pytest tests/test_sales_domain.py tests/test_sales_application.py ^
    tests/test_sales_infrastructure.py tests/test_sales_api.py
.\.venv\Scripts\lint-imports.exe
npm --prefix frontend run build
```
