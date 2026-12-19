# self_practice · 自主练习 / 章节考试（组员 1）

把「学生勾选视频 → 出题 → 作答 → 判分 → 回顾」串成一条闭环，并额外支持固定 20/5/1/1 的章节考试。
出题与批改分别委托给两个生产者上下文，本模块只做编排、落库与接口。

| | |
|---|---|
| 后端范围 | `contexts/self_practice/`（四层）+ `contexts/exam_paper_generation/`（两层）+ `contexts/exam_grading/`（两层） |
| 需求依据 | FR-010~FR-021、FR-036~FR-040、§15.1.1~§15.1.4 |
| 验收 | ACC-007~ACC-010、ACC-011~ACC-013、ACC-015~ACC-017 |
| 冻结契约 | `domain/ports.py`（签名不改）、`docs/契约/API契约.md` §2.7~§2.11 |

## 1. 范围

**做**

- 7 个 REST 接口：`generate` / `chapter-exam` / `grade` / `history` / `draft` / `retry` / `{practiceId}`（`history` 已于 2026-12-12 补齐）
- LangGraph 状态机：出题与判分共用一张图，`generate` 用 `interrupt()` 等作答，`grade` 断点恢复，`grade_existing` 用于复用旧卷的新会话
- 三张表的读写：`practice_session` / `practice_question` / `practice_answer`（`practice_session` 于 D-25 新增复用/归档/草稿 4 列，D-26 新增出题状态/失败原因/警告 3 列）
- 后台继续出题（决策 D-26）：接口预占 `generating` 会话后立即返回，后台线程池执行并落库；`GET /{practiceId}` / `history` 透出 `generationStatus` / `generationError`；启动时把残留 `generating` 置为 `failed` 释放次数
- 练习暂存（仅自主练习手动作答草稿）与复用旧卷再次练习 / 考试（不调用 LLM）
- 每日限额、防作弊脱敏、批改异常转人工

**不做（已裁量）**

| 项 | 原因 |
|---|---|
| `GET /practice/available-videos` | 平台已有课程列表接口（规划 §1.2） |
| ~~`GET /practice/history`~~ | **已实现（2026-12-12）**；统计字段由 `practice_answer` 聚合，不改表 |
| 真实鉴权 | v1.0 学员端无鉴权，仅预留 `token` / `studentId`（决策 P-04） |
| 前端页面 | `frontend/src/views/practice|exam/` 仍为占位，未接入 |
| 每日限额之外的频率控制 | 仅按自然日计数（FR-040） |

## 2. 分层结构

```text
contexts/self_practice/
  domain/                 # 纯规则，不依赖任何 infrastructure
    ports.py              # ★ 冻结：QuestionGenerationPort / GradingPort + 值对象
    repositories.py       # PracticeRepository Protocol + SessionRecord / QuestionRecord / AnswerRecord
  application/            # 编排，只依赖 domain + shared.common
    state.py              # PracticeState（TypedDict）
    graph.py              # PracticeGraph：9 节点 + 条件边 + 中断/恢复/grade_existing
    limits.py             # 每日次数限额默认值与环境变量覆盖
    sessions.py           # PracticeSessionService：暂存草稿 + 复用旧卷 retry
    generation.py         # PracticeGenerationService + execute_generation_job（D-26 后台出题）
  infrastructure/         # 技术实现
    practice_repository.py# SQLAlchemy 实现三张表读写
  interface/              # 对外入口
    auth.py               # token 预留（不校验）
    dependencies.py       # 唯一装配点：注入两个生产者 + checkpointer + 后台线程池 runner
    schemas.py            # Pydantic 请求模型（camelCase）
    routes.py             # 7 个接口，一律 return ok(...)
    dev_app.py            # 独立 FastAPI（8001），不 import api/

contexts/exam_paper_generation/   # 生产者（两层）
  domain/  planning.py / blanking.py / prompts.py
  infrastructure/ generator.py    # 并行出题 + 失败隔离 + 补题 + 非 JSON 丢弃

contexts/exam_grading/            # 生产者（两层）
  domain/  grading.py / prompts.py
  infrastructure/ grader.py       # 确定性判分 + LLM 批改 + 转人工
```

**依赖方向**（`.importlinter` 强制，5 条契约）

```text
interface → (application, infrastructure) → domain
生产者 infrastructure → 生产者 domain
生产者只允许额外依赖 shared + contexts.self_practice.domain.ports
self_practice 不得 import 生产者；装配只在 interface/dependencies.py
```

## 3. 端口

| 端口 | 定义位置 | 实现 | 要点 |
|---|---|---|---|
| `QuestionGenerationPort` | `domain/ports.py`（冻结） | `exam_paper_generation.infrastructure.generator.LLMQuestionGenerator` | 按视频并行、失败隔离、缺额补题、每道题 `video_id` 指来源视频 |
| `GradingPort` | `domain/ports.py`（冻结） | `exam_grading.infrastructure.grader.LLMAnswerGrader` | 不定项/代码填空不调 LLM；论述/场景走 LLM；异常抛 `LLMUnavailableError` |
| `PracticeRepository` | `domain/repositories.py` | `infrastructure.practice_repository.SqlPracticeRepository` | 三表读写 + 中国自然日限额 + `commit()` 事务提交 |

`generate_chapter_exam` 复用并行出题实现，章节考试题的 `video_id` 统一为 `None`。

## 4. API 端点

前缀 `/api/v1/practice`，响应统一 `{code, message, data}`，字段 camelCase。

| 方法 | 路径 | 说明 | 主要错误码 |
|---|---|---|---|
| POST | `/generate` | 发起自主练习（D-26：预占后立即返回 `practiceId` + `generationStatus`，通常 `generating` + 空 `questions`；后台完成置 `ready`） | 10001、20001、20004、20008 |
| POST | `/chapter-exam` | 发起章节考试（固定 20/5/1/1；D-26 同样后台出题） | 10001、20001、20005、20008 |
| POST | `/grade` | 提交作答，返回汇总 + `results`（含答案与解析）；章节考试不允许交白卷；复用会话判分前再校验限额；生成中 / 失败拒绝 | 10001、20001、20002、20003、20006、409 |
| GET | `/history` | 未归档已提交记录 + 已暂存练习草稿 + 新流程出题中/待作答/出题失败会话，按时间倒序 | — |
| PUT | `/{practiceId}/draft` | 暂存自主练习草稿（不判分、不扣次、不调 LLM；考试拒绝；生成中 / 失败拒绝） | 20002、20003、20006、10001、409 |
| POST | `/{practiceId}/retry` | 复用旧卷再次练习/考试（复制题目、不调 LLM；开始时预检查次数） | 20001、20002、409 |
| GET | `/{practiceId}` | 回顾；未提交回填草稿 `myAnswer`，不返回答案与解析；`generating` / `failed` 返回空题目与原因 | 20002 |

**错误细分**（2026-12-12 起）

| code | HTTP | 语义 | 前端建议 |
|---|---|---|---|
| `20001` | 429 | 今日出题次数用完 | 提示明日再来 |
| `20008` | 503 | 生成 0 道题（**未扣次数**），message 含失败原因分布 | 可立即重试 |
| `30001` | 503 | LLM 服务不可用 | 稍后重试 |
| `30002` | 502 | LLM 输出非 JSON | 稍后重试 |
| `30003` | 504 | LLM 响应超时 | 稍后重试 |
| `30004` | 429 | 上游限流 | 稍后重试 |

`30003` / `30004` 继承 `LLMUnavailableError`，既有 `except` 分支不受影响。

错误码定义在 `shared/common/exception/codes.py`，本模块只用既有编号。

## 5. 数据表（只读模型，不改）

| 表 | 写入时机 | 关键字段 |
|---|---|---|
| `practice_session` | 接口预占建 1 条（`generation_state=generating`）；`persist_questions` 落题并置 `ready`；后台失败置 `failed`；`persist_answers` 更新；`save_draft` / `retry` / `archive_session` 更新 | `practice_id`、`student_id`、`session_type`、`video_ids`、`status`、`total_score`、`full_score`、`submitted_at`、`reused_from`、`archived_at`、`draft_answers`、`draft_saved_at`、`generation_state`、`generation_error`、`generation_warnings` |
| `practice_question` | `persist_questions` 批量插入 | `question_id`、`practice_id`、`video_id`、`question_type`、`content`、`reference_answer`、`explanation` |
| `practice_answer` | `persist_answers` 批量插入 | `answer_id`、`practice_id`、`question_id`、`answer_content`、`is_correct`、`score`、`feedback` |

表模型在 `shared/infrastructure/db/models.py`，本模块不修改。

## 6. 关键规则

| 规则 | 口径 | 依据 |
|---|---|---|
| 题量映射 | `<1500 → 10+3`；`1500–4000 → 12+4`；`>4000 → 15+5` | FR-014 |
| 代码填空 | 仅当任一视频含 **≥15 行且可考**的代码块，否则静默跳过 | FR-015 |
| 代码块可考性 | `code_quality.has_teachable_code_block`：≥15 行 + 非「同基名重复 ≥8 次」的凑数堆砌 + 有可挖赋值 | 2026-12-14 定（方案 1） |
| 课件改写 | 出题前先纠错规整（错字/断句/术语），只改不改意；失败回退原文 | `LLM_SANITIZE_CONTENT=0` 可关 |
| 出题维度 | 概念/对比/场景/因果/原因追溯/误区/顺序/反向/应用/情景分析；同考点不跨题型重复 | Prompt §5、§6 |
| 挖空选行 | 优先**最后几条**有考察价值的赋值（结果通常在末尾），不足时才用字面量兜底 | 修 `value * 0` 怪题 |
| 非 Python 代码 | Java/C 等挖不出 `name = expr`，直接 pass 不出代码题，**不手写怪空** | 2026-12-14 定（方案 1） |
| 题干去重 | 剥离提问模板 → 槽位相似度 ≥0.85 → 极性保护；**只在同题型内**判重 | 2026-12-14 |
| 题量保底 | 去重后不足则补题最多 3 轮；仍不足按题型回填重复题（`MBZ_STRICT_QUOTA=1` 改为如实返回少题） | FR-014 |
| 场景分析 | 恒 1 道 | FR-015 |
| 章节考试 | 固定 20 不定项 + 5 论述 + 1 代码 + 1 场景 | FR-037 |
| 字数口径 | `string_util.count_chars` / `has_long_code_block` | 端口契约 §3 |
| 出题上下文 | 后端从 `video.content_md` 读，组装 `VideoContent` | 决策 D-18 |
| 多视频 | 并行出题、无单视频保底、失败隔离、缺额补题 | 决策 D-17 |
| 每日限额 | 练习 2 次 / 考试 1 次，独立计数，中国自然日，校验在 LLM 之前 | FR-040 |
| 限额口径（D-25 / D-26） | 新出题（`reused_from IS NULL`）按 `started_at` 当天计数（`generating` 与已有题目计入，`failed` 不计）；复用旧卷仅 `submitted` 且 `submitted_at` 当天计数；暂存不扣次，`retry` 开始时预检查、提交判分锁内再校验 | D-25、D-26 |
| 后台继续出题（D-26） | 接口同步校验并预占 `generating` 会话后立即返回；后台 thread pool 以 `session_prepared=True` 跑状态机，成功置 `ready`、失败置 `failed` + `generation_error`；同类型生成中重复发起幂等返回原 `practiceId` | D-26 |
| 出题中 / 失败守卫（D-26） | `generating` / `failed` 会话拒绝 `grade` 与 `save_draft`（409/10003）；详情与历史不返回题目与答案；历史展示出题中 / 待作答 / 出题失败记录 | D-26 |
| 重启恢复（D-26） | 应用启动 lifespan 调 `recover_stale_generations`：残留 `generating` 统一置 `failed` 并释放额度 | D-26 |
| 再次练习 / 考试（D-25） | 归档旧会话 + 新建复用会话 + 复制旧卷题目，单事务、不调 LLM；旧会话与旧作答保留供学情；历史过滤已归档 | D-25 |
| 练习暂存（D-25） | 仅练习 `in_progress` 可暂存；章节考试拒绝；单列 JSON 覆盖写入，提交后清空 | D-25 |
| 判分 | 不定项集合相等；代码逐空 strip 后严格相等；主观题 LLM 按**知识点覆盖**判（`temperature=0`） | FR-019 |
| 空白卷（2026-12-19） | 章节考试全部题目未作答（空数组 / 纯空白文本）→ `422/10001`，不判分不写答案；允许部分作答；自主练习空卷仍可提交 | 2026-12-19 补充 |
| 主观题口径 | 只看要点覆盖，表达方式、逻辑结构、语言组织不扣分 | 2026-12-12 定 |
| 计分 | 口径 A：每题 1 分；`fullScore` 恒等于 `questionCount` | API 契约 §2.8 |
| 防作弊 | `generate` / `chapter-exam` / 未提交回顾不返回 `referenceAnswer` / `explanation` | API 契约 §2.7、§2.11 |
| 非 JSON | 出题：`complete_json` 内重试一次；仍失败丢弃该批题并记日志 | 需求书 :784 |
| 批改异常 | **rubric 确定性兜底**（要点命中 >= 0.6 判对），不转人工、不阻塞其它题 | 需求书 :510、:682 |
| 重复提交 | 判分中重复提交 → `409/20003`；作答按 `(practice_id, question_id)` 幂等写入 | FR-040 配套 |

## 7. 状态机

9 节点，三条入口共用一张图：

```text
generate      : START → prepare → plan → generate → persist_questions → await_answer(interrupt)
grade         : START → await_answer(Command resume) → collect_answers → grade → persist_answers → summarize → END
grade_existing: START → collect_answers → grade → persist_answers → summarize → END
```

- `thread_id = practiceId`，普通新出题 `grade` 用 `Command(resume=...)` 从断点恢复；复用旧卷会话没有 checkpoint，走 `mode="grade_existing"` 直接从 `collect_answers` 开始。
- 复用会话判分前持有会话锁 + 学员级锁并再次校验当日次数，超限抛 `429/20001`。
- `persist_questions` 之后清空 `contents` / `summaries` / `questions` / `plan`，题目从 DB 读回，checkpoint 只留轻量字段。
- `results` 在 state 中存 dict（不存 dataclass），避免 checkpoint 反序列化自定义类型。
- 入口幂等：已提交会话再次 `grade` 返回 20003。

## 8. 运行与测试

```bash
# 依赖（项目根）
.venv/bin/python -m pip install -r requirements-dev.txt

# 独立开发服务（不 import api/）
.venv/bin/uvicorn contexts.self_practice.interface.dev_app:app --port 8001 --reload

# 测试
.venv/bin/python -m pytest
.venv/bin/lint-imports
```

**环境变量**

| 变量 | 说明 | 默认 |
|---|---|---|
| `DATABASE_URL` | 业务库 | `sqlite:///./data/mbz.db` |
| `LLM_PROVIDER` | `fake` / `real` | `fake` |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | 真实 LLM（`real` 时必填，密钥只走环境变量） | — |
| `LLM_RESPONSE_FORMAT` | `json_object` 开服务端 JSON 模式 | 空 |
| `LLM_GENERATE_TIMEOUT` | 单视频出题总超时（秒），应大于 `LLM_TIMEOUT` | `120` |
| `LLM_SANITIZE_CONTENT` | 出题前是否先纠错改写课件；`0` 关闭 | `1` |
| `MBZ_STRICT_QUOTA` | `1` 时题量不足不回填重复题，如实返回少题并记 WARNING | 空（回填保量） |
| `PRACTICE_DAILY_LIMIT` | 练习每日次数（联调期可放宽） | `2` |
| `EXAM_DAILY_LIMIT` | 章节考试每日次数 | `1` |
| `MBZ_CHECKPOINT_DB` | LangGraph checkpoint 文件 | `data/mbz_checkpoint.db` |
| `MBZ_GENERATION_WORKERS` | 后台出题线程池并发数（决策 D-26） | `2` |

**checkpoint**：`SqliteSaver` + WAL，按路径缓存连接，支持多 worker 共用；目录不存在时自动创建。

**交付联调**：`data/mbz_sample_videos.json` + `scripts/e2e/practice_e2e.py`（`seed` / `run`），可用真实 LLM 跑完整链路。

## 9. 已知限制

| 项 | 影响 | 处理 |
|---|---|---|
| `history` 无鉴权 | `?studentId=` 可查任意学生的练习记录 | 鉴权由组长接入后收敛为“只能查自己”；接入前不要公网开放 |
| 无 `available-videos` 接口 | 前端需从平台课程接口取视频列表 | 平台已有该能力 |
| 无真实鉴权 | 知道 `practiceId` 即可查看作答与答案 | v1.0 决策 P-04；接入前不要公网开放 |
| `courseDocument` 覆盖未实现 | 契约 §2.7 的“传了则覆盖”不生效 | 与决策 D-18 口径冲突，待组长拍板 |
| 前端两页未接入 | `PracticeView.vue` / `ExamView.vue` 仍是占位，`practice.js` 仍 `USE_MOCK=true` | 本轮不做 |
| 生产路由未聚合 | `api/routes/practice.py` 仍是空 router，生产入口 404 | 组长取消两行注释 |
| 单视频超时按整批丢弃 | 一次 LLM 调用生成多题，JSON 失败时整批丢弃 | 契约允许；日志区分“非 JSON” |
| rubric 兜底可能误判 | 关键词/3-gram 匹配较粗，措辞差异大时会漏判或误判 | 仅作 LLM 故障降级；阈值 0.6 可调 |
| 判分锁仅进程内 | 多 worker 部署时锁不共享，仍可能并发判分两次 | 生产换 MySQL 行锁（`SELECT ... FOR UPDATE`） |
| 后台出题线程池在进程内 | 进程重启 / 多 worker 时任务不共享；重启后残留 `generating` 由启动清理置 `failed`（不续跑） | 单进程 SQLite 形态够用；需要续跑或横向扩展时替换为外部任务队列 + 数据库唯一约束 / 行锁 |
| 批改为同步接口 | 主观题多时请求需 10–25s，前端需长超时；无“判分中”状态可轮询 | 短期前端防重 + 超时；要轮询需加 `grading` 状态（契约变更） |

## 10. 文件索引

| 文件 | 职责 |
|---|---|
| `domain/ports.py` | 冻结端口与值对象（`Question` / `GradeResult` / `QuestionPlan` / `VideoContent` / `VideoSummary`） |
| `domain/repositories.py` | 仓储 Protocol 与只读投影 |
| `application/state.py` | `PracticeState` 定义与瘦身约定 |
| `application/graph.py` | 9 节点、条件边、中断/恢复/`grade_existing`、判分与汇总；D-26 支持 `session_prepared` 与生成状态守卫 |
| `application/generation.py` | `PracticeGenerationService`（预占会话 / 幂等 / 提交后台任务）与 `execute_generation_job`（失败回写 `failed`） |
| `application/limits.py` | 每日次数限额与 `PRACTICE_DAILY_LIMIT` / `EXAM_DAILY_LIMIT` |
| `application/sessions.py` | `PracticeSessionService`：暂存草稿与复用旧卷 `retry` |
| `infrastructure/practice_repository.py` | 三表读写、限额统计、生成状态查询/更新/恢复、幂等写作答、事务提交 |
| `interface/dependencies.py` | 装配生产者与 checkpointer（唯一跨上下文 import 点）、线程池 runner 与启动恢复 |
| `interface/routes.py` | REST 接口（含 draft/retry/history）与响应脱敏/回填 |
| `interface/schemas.py` | 请求模型 |
| `interface/auth.py` | token 预留 |
| `interface/dev_app.py` | 独立开发服务 |
| `接口对接文档.md` | 面向前端的接口与流程说明 |
| `开发规划.md` | 范围、Issue 映射、风险与工作日志 |

**相关契约**：`docs/契约/端口契约.md`、`docs/契约/API契约.md`、`docs/决策记录.md`（D-01、D-02、D-03、D-04、D-17、D-18）。
