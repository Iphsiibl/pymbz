# learning_analytics · 学情分析领域

> 负责人：组员 4
> 需求依据：需求规格说明书 §8.4（FR-022 ~ FR-024）、§8.5.2（学情分析 Agent）、决策记录 D-09 / D-16 / P-11

## 1. 领域职责

作为自主练习与视频学习的**纯下游只读消费者**，严格遵循「**统计确定性，归因与诊断解释用 LLM**」原则：

1. **学习画像（FR-022）**：确定性聚合已购课程数、已完成/总视频数、**练习正确率（`practiceAccuracy`）**、**考试正确率（`examAccuracy`）**、**综合正确率（`overallAccuracy`）**、主观题（`essay` / `scenario`）**百分制平均分（单题统一折算为满分 100 分再求均值）**、最近活跃时间；无有效数据时对应统计字段返回 `null`（不填 `0`）。
2. **分维度统计（`breakdown`）**：按 `practice_session.session_type` 拆分为 `practice`（自主练习）、`exam`（章节考试）和 `overall`（综合 = 练习 + 考试）三个维度，各自输出作答数、答对数、正确率、主观题均分、掌握度趋势与薄弱点。
3. **掌握度趋势（FR-023）**：按「章节 × 中国时区自然日」聚合已判分且有章节归属作答的正确率，按日期升序输出（顶层 `trend` 等同于 `breakdown.overall.trend`）。
4. **薄弱点归因（FR-024）**：确定性筛选总正确率**严格低于 60%** 的 Top 3 章节后，并发调度 `WeakPointDiagnosisAgent` 生成一句话归因与改进建议；失败自动回退确定性兜底话术（顶层 `weakPoints` 等同于 `breakdown.overall.weakPoints`）。
5. **对话式学情诊断（`POST /api/v1/analytics/agent`）**：由 `LearningAnalyticsChatAgent` 结合实时学情事实（视频进度、练习正确率、考试正确率、综合正确率与薄弱点）与多轮运行期会话记忆，输出首屏综合诊断建议并支持学员持续追问复习策略；异常或走 `FakeLLM` 时自动回退确定性兜底回复。

## 2. 分层结构

严格遵循四层六边形架构 `interface → application → domain ← infrastructure`：

```text
contexts/learning_analytics/
├── domain/
│   ├── models.py               # 纯值对象（画像 / 趋势 / 薄弱点 / 诊断证据 / 对话上下文，不依赖 ORM）
│   ├── ports.py                # 端口协议：AnalyticsRepositoryPort / AdviceGeneratorPort / AnalyticsChatPort / ConversationMemoryPort
│   └── rules.py                # 纯确定性规则（正确率、主观均分、章节归属、趋势、薄弱点、证据裁剪、兜底话术与对话兜底）
├── application/
│   └── service.py              # 用例编排：画像 / 趋势 / 并发薄弱点归因 / 对话诊断追问 + 统一降级兜底
├── infrastructure/
│   ├── repository.py           # 只读 SQLAlchemy 仓储（只执行 SELECT，不写任何表）
│   ├── cache.py                # 线程安全状态指纹缓存（LRU + TTL）
│   ├── diagnosis_agent.py      # 薄弱点深度归因诊断 Agent（ToolRegistry + LLMPort + 缓存）
│   ├── chat_agent.py           # 学情对话与综合诊断 Agent（ToolRegistry + LLMPort + 缓存）
│   ├── memory_adapter.py       # 会话记忆适配器（包装 shared.infrastructure.memory.MemoryPort）
│   └── llm_advice_adapter.py   # 轻量单轮归因适配器（备用）
└── interface/
    ├── schemas.py              # Pydantic v2 camelCase 请求/响应模型与 +08:00 时间格式化
    ├── dependencies.py         # FastAPI 依赖注入组装与缓存管理
    └── routes.py               # 导出 router：GET /student/{student_id} + POST /agent，统一 ok() 信封
```

## 3. 端口定义

定义于 `contexts/learning_analytics/domain/ports.py`：

| 端口 | 职责 | 默认实现 |
|---|---|---|
| `AnalyticsRepositoryPort` | 只读加载学生的视频进度、视频目录、作答记录与章节标题 | `infrastructure/repository.py` (`SqlAlchemyAnalyticsRepository`) |
| `AdviceGeneratorPort` | 为单个薄弱章节生成一句话归因与改进建议 | `infrastructure/diagnosis_agent.py` (`WeakPointDiagnosisAgent`) |
| `AnalyticsChatPort` | 基于实时学情数据输出综合诊断与回答学员追问 | `infrastructure/chat_agent.py` (`LearningAnalyticsChatAgent`) |
| `ConversationMemoryPort` | 管理学情对话的多轮运行期上下文 | `infrastructure/memory_adapter.py` (`SharedMemoryAdapter`) |

## 4. API 端点

由 `api/routes/analytics.py` 挂载至 `/api/v1/analytics` 前缀下：

- `GET /api/v1/analytics/student/{studentId}`
  - 响应 `{code, message, data: {studentId, profile, trend, weakPoints, breakdown: {practice, exam, overall}}}`（保留全部原有顶层字段兼容既有调用方）。
- `POST /api/v1/analytics/agent`（学习分析 Agent 对话诊断输出接口）
  - 请求 `{studentId, message?, conversationId?, includeAnalytics?}`
  - 响应 `{code, message, data: {studentId, conversationId, reply, generatedBy, quickQuestions, analytics}}`
  - 路由层不写 `try/except`，异常统一由 `api/handlers.py` 处理。

## 5. 依赖关系与约束

- **只读共享表模型，不依赖 `self_practice`**：仅从 `shared/infrastructure/db/models.py` 读取 `course`、`chapter`、`video`、`student_video_progress`、`practice_session`、`practice_question`、`practice_answer` 共 7 张表，**严禁 `import contexts.self_practice` 或其它业务上下文**（决策 D-09，由 `import-linter` 强制守卫）。
- **只读不写**：仓储层仅执行 `SELECT` 查询，不修改任何数据库表。
- **LLM 依赖倒置**：均面向 `shared.infrastructure.llm.LLMPort.complete_json` 编程，测试态走 `FakeLLMAdapter`，`LLM_PROVIDER=real` 时无缝切换真实大模型。
- **测试验证**：
  - `.\.venv\Scripts\lint-imports.exe`（5 条依赖契约全部 `KEPT`）
  - `.\.venv\Scripts\python.exe -m pytest`（全量测试通过且覆盖率 ≥ 80%）
