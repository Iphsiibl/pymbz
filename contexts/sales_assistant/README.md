# sales_assistant · 智能营销领域

> 负责人：组员 2
> 需求依据：需求书 §8.1（FR-001 ~ FR-006）、§7.1、§9.1.1；验收 ACC-001~004、ACC-014；决策 D-11 / D-13 / D-14

## 1. 领域职责

把「想学编程」这类模糊咨询，通过多轮对话引导到二级分类，推荐**真实存在**的课程，收集留资，并把每轮对话落库：

1. **分类引导（FR-001）**：一级分类固定四个（人工智能 / 前端开发 / 后端开发 / 数据库开发），二级来自 `course.subject_level2` 去重；模糊意向主动追问，用户拿不定主意时引导找老师。
2. **课程推荐（FR-002）**：定位到二级后实时查 `course` 表，返回课程名 / 时长 / 简介；无匹配时返回空数组并如实告知，**不编造**（ACC-014）。
3. **报名就业 / 学习咨询（FR-003、FR-004）**：FAQ 向量检索（千问 embedding，阈值 0.60 + 关键词加分）
   取 top 候选，原文作为**唯一事实源**交给大模型改写成客服口吻。改写过五道闸门：禁词按原文放行、
   数字不得新增、承诺词（包就业/保证/免费…）不得新增、金额样式一律拦截、用户问到的数字必须保留；
   任一不过即回退原文。
   多轮追问（「那服务多久」）会按上文改写检索句。
4. **线索留资（FR-005）**：`phone` 与 `wechat` 至少一个，落 `lead` 表。
5. **会话记录（FR-006）**：每轮落 **两条** `conversation_message`（user + assistant，`source=sales`）。
   回答来源不细分角色（2026-12-12 起统一 `assistant`）。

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
| `ConversationAuditPort` | 跨会话回捞用户原话（缺口审计，只读） | `SqlConversationAudit` |

## 4. API

| 方法 | 路径（完整） | 说明 |
|---|---|---|
| POST | `/api/v1/sales/chat` | 契约 §2.2：`conversationId` / `message` / `userId` → `reply` / `intent` / `courses` / `needLead` / `recorded` |
| POST | `/api/v1/sales/leads` | 契约 §2.3：`phone` / `wechat` / `intentDirection` / `remark` / `conversationId` → `leadId` / `createdAt` |
| GET | `/api/v1/sales/leads` | 管理端：筛选（方向 / 来源 / VIP / 状态 / 关键词）+ 分页，联系方式**明文** |
| GET · PATCH | `/api/v1/sales/leads/{leadId}` | 管理端：详情 / 更新 `followStatus`、`remark` |
| GET | `/api/v1/sales/conversations` | 管理端：按 `conversationId` 聚合（条数 / 首末时间 / 首问） |
| GET | `/api/v1/sales/conversations/{id}` | 管理端：消息流 |
| GET | `/api/v1/sales/unmatched-queries` | 管理端：未命中问题清单（FAQ 缺口），同问法聚合、带出现次数与最近会话 |

`conversationId` **由前端在打开窗口时生成**，关窗重开视为新会话；后端不自造。

## 5. 业务红线（改代码前先看）

1. **不编造**：`courses` 只来自 `course` 表；无匹配返回 `[]`，`reply` 如实告知并引导留资。
2. **话术不得出现课时与价格**（D-11）：`courses[].durationSeconds` 照常返回，但 `reply` 文本里不能提；`reply.py` 有禁词校验，兜底话术也受同一约束。
   校验不通过时**先按句修剪**（只删违规句与承接它的转折句，保留模型措辞），修不动（单句/删完结构不达标）才整段降级——整段换模板一眼假。
3. **手机号展示必须脱敏**：招生侧（话术、日志、留资响应）统一用 `LeadDraft.masked_contact`（内部走 `string_util.mask_phone`）；
   **唯一例外**：管理端线索列表/详情返回明文（演示期业务要求，对 §12.3 的显式豁免，`LeadView.phone/wechat`）。
4. **多轮记忆与落库分离**：`MemoryPort` 只放运行期上下文，`conversation_message` 只用于落库/查询，不要互相顶替。
5. **不 import `teaching_assistant`**：会话记录是共用**表**，不是共用代码。

## 6. 依赖与已知限制

- 只依赖 `shared.common`、`shared.infrastructure`（db / llm / memory）与自身四层；`lint-imports` 强制。
- 课程数据按决策 D-14 **档位 A（数据快照）**：运行时只读本地 `course` 表，零上游依赖；上游响应报文齐备后换 HTTP 适配器即可，领域层不动。
- `course` 表**没有时长列**，`durationSeconds` 由该课程下 `video.duration_seconds` 求和推导；没有视频的课程记 0（不编造）。
- 会话记忆默认是**进程内** `InMemoryMemory`（没配 `REDIS_URL` 时与改造前完全一致）；
  配了则走 Redis（`shared/infrastructure/memory/redis_memory.py`）：多进程共享、TTL 2 小时、
  每会话保留最近 40 条，连不上自动熔断回进程内并告警，不影响对话主链路。
- **未命中问题清单是只读重算**，不新增表（`models.py` 由组长维护）：回捞最近 N 天 user 原话，
  用当前规则与知识库重新判定「现在也答不上」的问法。每条候选要跑一次检索，`scan` 有上限，
  别当实时接口轮询；重复问法由 `LocalFaqIndex` 的查询向量 LRU 兜住。
- 主应用挂载依赖组长在 `api/routes/sales.py` 取消注释聚合；聚合后 `frontend/src/api/sales.js`
  的 `USE_MOCK` 保持 `false`（已切换）。
- **时间口径（2026-12-12 起）**：库里存 **naive 北京时间**（`date_util.now_cn_naive()`），
  `to_cn()` 只补 `+08:00` 不再位移。
  历史 UTC 数据已于 2026-12-12 一次性 +8 迁移（脚本用完即删）；**新建/恢复的旧库若含 UTC 数据，需自行 +8 后再启动**。
- **前端入口**：营销咨询在首页右下角浮层（`frontend/src/components/SalesAssistant.vue`，固定定位）；
  对话页只保留助教答疑；管理端三页（管理员信息 / 用户对话 / 销售线索）为
  `frontend/src/views/chat/SalesAdmin.vue`，访问 `/chat?admin=1`。
  已删除独立原型页与其 `assistant-proto.data.json`，原 `/api/v1/sales/proto` 链接失效。

## 7. 本地验证

```bash
# 销售域全量（含缺口审计与 FAQ 评测集的离线校验；向量召回评测需 QWEN_API_KEY）
.\.venv\Scripts\python.exe -m pytest tests/test_sales_domain.py tests/test_sales_application.py ^
    tests/test_sales_infrastructure.py tests/test_sales_api.py ^
    tests/test_sales_unmatched.py tests/test_faq_eval.py
# 阈值校准 / 召回评测（手动跑，需要 .env 的 QWEN_*）
.\.venv\Scripts\python.exe -m scripts.eval_faq
.\.venv\Scripts\lint-imports.exe
npm --prefix frontend run build
```
