# API 契约（Day 1 冻结）

| | |
|---|---|
| 状态 | **已冻结**。前端据此用 mock 先行开发，Day 6 起逐接口替换真实数据（规划 `:223`） |
| 改动流程 | 提 Issue → 组长同意 → 同步前端负责人与领域负责人 → 改本文件 |
| 权威性 | 路径与字段以本文件为准；需求书 §15.1 与规划 §4 冲突处见 `docs/决策记录.md` D-03、D-04、D-12 |
| 本次新增 | 2026-12-11 组长新增 §2.12 / §2.13 / §2.14（平台门户：课程目录只读 + 登录），不改动原有 11 个接口 |
| 本次修订 | 2026-12-12 决策 **D-19**：§2.14 改为**手机号 + 口令 + JWT**；练习 / 学情 / 我的课程 / 个人中心等改为**受保护接口**（学员 id 从令牌取）；新增错误码 `70002`~`70005` |
| 本次新增 | 2026-12-12 决策 **D-21**：新增 §2.21 `POST /auth/register` 学员自助注册（手机号 + 口令，注册即登录）；新增错误码 `70008` |
| 本次新增 | 2026-12-14 性能优化（不删除、不改写任何旧接口）：新增 §2.24 首页聚合、§2.25 课程直查；§2.22 成功响应追加 `course` 卡片 |
| 本次新增 | 2026-12-18 决策 **D-25**：新增 §2.29 练习暂存、§2.30 复用旧卷再次练习/考试；§2.10 历史增加练习草稿记录与 `draftSavedAt`；§2.11 未提交回归回填草稿 `myAnswer`；次数口径区分新出题 / 复用提交 |
| 本次修订 | 2026-12-19 决策 **D-26**：§2.7 / §2.9 改为后台继续出题（立即返回 `generationStatus=generating` 与空 `questions`，轮询 §2.11）；§2.7 / §2.9 / §2.10 / §2.11 新增 `generationStatus` / `generationError`；§2.10 历史扩展出题中 / 待作答 / 出题失败会话；§2.8 / §2.29 对生成中或失败会话返回 `409` |

---

## 0. 统一约定

| 项 | 约定 |
|---|---|
| 前缀 | `/api/v1`（规划 `:49`） |
| 响应体 | **统一 `{code, message, data}`**，`code == 0` 为成功（决策 D-04）。需求书 §15.1 的示例是 `data` 内部结构 |
| 请求体 | **不加壳**，直接是业务 JSON |
| 字段命名 | **camelCase**（`practiceId` / `questionId` / `sessionType`）。数据库列名是 snake_case，由应用层转换 |
| 时间格式 | ISO8601 **带 `+08:00` 偏移**，如 `2026-12-09T10:00:00+08:00`。库里存 naive UTC，输出前用 `date_util.to_cn()` 转换 |
| 鉴权 | **决策 D-19（2026-12-12）**：学员端**正式登录**。受保护接口必须带 `Authorization: Bearer <token>`（`POST /auth/login` 签发的 JWT）；未带令牌 `401`，令牌无效 / 过期 `401`，请求里的 `studentId` 与令牌里的不是同一个人 `403`。**公开接口**：健康检查、课程目录（§2.12 / §2.13）、登录（§2.14）、演示账号清单（§2.15）、**注册（§2.21，D-21）**、营销对话、智能助教 |
| 列表分页 | 原 11 个接口**不分页**（数据量小）。**课程目录接口（§2.12）分页**——主页需要，契约在此登记 |
| 错误码 | 见 `shared/common/exception/codes.py`，下表 §3 |
| 文档 | 启动后 `GET /docs` 可看 OpenAPI |

### 题目对象（`Question`）的 JSON 形态

按题型**平铺**（不嵌套 `content`），与需求书 §15.1 示例一致：

```jsonc
// indefinite 不定项选择（固定 4 选项）
{ "questionId": "q1", "type": "indefinite", "videoId": "vid_01",
  "stem": "下列哪些属于监督学习？",
  "options": [ { "label": "A", "text": "分类" }, { "label": "B", "text": "聚类" },
               { "label": "C", "text": "回归" }, { "label": "D", "text": "降维" } ] }

// essay 论述题
{ "questionId": "q2", "type": "essay", "videoId": "vid_01", "stem": "简述过拟合的成因与缓解手段" }

// code 代码填空（按编号挖空 ___(N)___）
{ "questionId": "q3", "type": "code", "videoId": "vid_02",
  "stem": "补全下列代码", "code": "n = ___(1)___\nfor i in range(n):\n    print(i)", "blanks": 1 }

// scenario 场景分析题
{ "questionId": "q4", "type": "scenario", "videoId": "vid_02",
  "scenario": "你是某电商平台的数据分析师……", "stem": "请给出你的处理思路" }
```

**作答格式**（需求书 FR-019 `:448`）：

| type | `answer` 的 JSON 类型 | 例 |
|---|---|---|
| `indefinite` | `int[]` 选中选项**下标**（从 0 开始） | `[0, 2]` |
| `code` | `string[]` 按挖空顺序 | `["len(arr)", "-1"]` |
| `essay` / `scenario` | `string` | `"我的作答"` |

---

## 1. 接口清单（25 个）

| # | 方法 | 路径 | 负责人 | 需求依据 |
|---|---|---|---|---|
| 1 | GET | `/api/v1/health` | 组长 | §15.2 `:1091` |
| 2 | POST | `/api/v1/sales/chat` | 组员 2 | FR-001~004、FR-006 |
| 3 | POST | `/api/v1/sales/leads` | 组员 2 | FR-005 `:371`（**[补充]** 规划 §4 未列，见决策 D-13） |
| 4 | POST | `/api/v1/teaching/ask` | 组员 3 | FR-008~009 |
| 5 | GET | `/api/v1/analytics/student/{studentId}` | 组员 4 | FR-022~024（**受保护**，D-19） |
| 6 | GET | `/api/v1/practice/available-videos` | 组员 1 | FR-010 `:410` |
| 7 | POST | `/api/v1/practice/generate` | 组员 1 | §15.1.1 `:988`（决策 D-03；**受保护**，D-19） |
| 8 | POST | `/api/v1/practice/grade` | 组员 1 | §15.1.2 `:1016`（决策 D-03；**受保护**，D-19） |
| 9 | POST | `/api/v1/practice/chapter-exam` | 组员 1 | §15.1.3 `:1042`、FR-037（**受保护**，D-19） |
| 10 | GET | `/api/v1/practice/history` | 组员 1 | §15.1.4 `:1071`、FR-021、FR-039（**受保护**，D-19） |
| 11 | GET | `/api/v1/practice/{practiceId}` | 组员 1 | FR-021 `:456`（**受保护**，D-19） |
| 12 | GET | `/api/v1/catalog/courses` | 组长 | **[补充]** 主页课程列表：分类 + 搜索 + 分页，只读本地 course/chapter/video |
| 13 | GET | `/api/v1/catalog/categories` | 组长 | **[补充]** 主页分类导航 |
| 14 | POST | `/api/v1/auth/login` | 组长 | **[修订]** 学员登录：手机号 + 口令 + JWT（D-19，2026-12-12 起生效） |
| 15 | GET | `/api/v1/auth/demo-accounts` | 组长 | **[补充]** 演示账号清单（登录页一键填充用） |
| 16 | POST | `/api/v1/auth/register` | 组长 | **[补充]** 学员自助注册（决策 D-21；注册即登录） |
| 17 | GET | `/api/v1/me/courses/{courseId}/videos` | 组长 | **[补充]** 2026-12-14 组长批准：某门课的视频目录 + 我的观看进度（**受保护**，D-19，仅已购） |
| 18 | POST | `/api/v1/me/videos/{videoId}/progress` | 组长 | **[补充]** 2026-12-14 组长批准：上报观看进度，写 `student_video_progress`（**受保护**，D-19，仅已购） |
| 19 | GET | `/api/v1/catalog/home` | 组长 | **[补充]** 2026-12-14 性能优化（D-22）：首页一次返回全部已上架课程 + 一级分类，公开 |
| 20 | GET | `/api/v1/catalog/courses/{courseId}` | 组长 | **[补充]** 2026-12-14 性能优化（D-22）：按 id 直查课程卡片，公开 |
| 21 | GET | `/api/v1/me/videos/{videoId}/note` | 组长 | **[补充]** 2026-12-15 组长批准（D-24）：读取一节小节的笔记（**受保护**，登录即可，不查购课/VIP） |
| 22 | PUT | `/api/v1/me/videos/{videoId}/note` | 组长 | **[补充]** 2026-12-15 组长批准（D-24）：保存课时笔记（upsert，**每小节一条**，Markdown 存储） |
| 23 | GET | `/api/v1/me/notes` | 组长 | **[补充]** 2026-12-15 组长批准（D-24）：我的全部笔记（个人中心「我的笔记」，VIP 到期仍可用） |
| 24 | PUT | `/api/v1/practice/{practiceId}/draft` | 组员 1 | **[补充]** 2026-12-18 决策 D-25：暂存自主练习草稿（章节考试不可用） |
| 25 | POST | `/api/v1/practice/{practiceId}/retry` | 组员 1 | **[补充]** 2026-12-18 决策 D-25：复用旧卷再次练习 / 考试（不调用 LLM） |

---

## 2. 接口详情

### 2.1 GET `/api/v1/health`

```json
{ "code": 0, "message": "ok",
  "data": { "status": "up", "service": "mbz", "version": "0.1.0" } }
```

### 2.2 POST `/api/v1/sales/chat` — 营销对话

请求：

```json
{ "conversationId": "conv_20261209_001",
  "message": "我想学编程，不知道选哪个方向",
  "userId": null }
```

响应 `data`：

```json
{ "conversationId": "conv_20261209_001",
  "reply": "好的，先帮你定位方向。目前有人工智能、前端开发、后端开发、数据库开发四个方向，你更倾向哪个？",
  "intent": { "level1": null, "level2": null, "clarified": false },
  "courses": [],
  "needLead": false,
  "recorded": true }
```

选定二级分类后：

```json
{ "conversationId": "conv_20261209_001",
  "reply": "人工智能方向下有机器学习入门等课程，核心内容是……",
  "intent": { "level1": "人工智能", "level2": "机器学习", "clarified": true },
  "courses": [
    { "courseId": "course_001", "title": "机器学习入门",
      "durationSeconds": 5400, "cover": "https://example.com/cover.png",
      "description": "从零入门机器学习……" }
  ],
  "needLead": true,
  "recorded": true }
```

规则：

- `conversationId` **由前端在打开会话窗口时生成**，同一窗口内所有消息共用；关窗重开视为新会话（FR-006 `:383`）。
- `intent` 未确定时 `level1` / `level2` 为 `null`、`clarified=false`，并主动追问澄清（FR-001 `:347`）。
- `courses` 实时查询（FR-002 `:354`）。**无匹配课程时返回空数组**，并在 `reply` 里如实告知 + 引导留资，**不得编造**（ACC-014 `:1141`）。
- `courses[].durationSeconds` 保留（ACC-002 `:1122` 要求返回时长），但 **`reply` 话术里不得出现课时与价格**（FR-002 `:357`，决策 D-11）。
- 每次请求落**两条** `conversation_message`（`role=user` + `role=assistant`，`source=sales`）（FR-006 `:383`）。

### 2.3 POST `/api/v1/sales/leads` — 线索留资

请求：

```json
{ "phone": "13812345678", "wechat": null,
  "intentDirection": "人工智能", "remark": "希望周末班",
  "conversationId": "conv_20261209_001" }
```

响应 `data`：`{ "leadId": "lead_001", "createdAt": "2026-12-09T10:05:00+08:00" }`

规则：`phone` 与 `wechat` **至少填一个**，否则 `50002 SALES_LEAD_INVALID`。`phone` 入库明文，**任何展示都必须脱敏**（`string_util.mask_phone`，§12.3 `:807-814`）。

### 2.4 POST `/api/v1/teaching/ask` — 课后答疑

请求：

```json
{ "conversationId": "conv_20261209_002",
  "studentId": "stu_1001",
  "question": "过拟合和欠拟合有什么区别？" }
```

响应 `data`：

```json
{ "conversationId": "conv_20261209_002",
  "answer": "过拟合指模型在训练集上表现好、测试集上表现差……",
  "sources": [
    { "chapterId": "chap_001", "chapterTitle": "第 1 章 机器学习基础",
      "videoId": "vid_02", "anchor": "# 过拟合与正则化",
      "excerpt": "过拟合指模型在训练集上表现很好、在测试集上表现很差……" }
  ] }
```

规则：

- 基于课件/视频 RAG 检索回答，`sources` 必须能定位到原始课件位置（FR-008 `:389`、ACC-005 `:1124`）。
- 无依据时如实告知，**不编造**（`:770-771`）。
- `conversationId` 由前端在每次打开助教时创建（FR-009 `:402`）。
- 落两条 `conversation_message`，`source=teaching`，assistant 记录带 `sources`（FR-009 `:402`）。

### 2.5 GET `/api/v1/analytics/student/{studentId}` — 学情看板

响应 `data`：

```json
{ "studentId": "stu_1001",
  "profile": {
    "purchasedCourseCount": 1,
    "completedVideoCount": 3,
    "totalVideoCount": 3,
    "overallAccuracy": 0.72,
    "subjectiveAvgScore": 3.4,
    "lastActiveAt": "2026-12-09T10:00:00+08:00"
  },
  "trend": [
    { "chapterId": "chap_001", "chapterTitle": "第 1 章 机器学习基础",
      "date": "2026-12-08", "accuracy": 0.6 },
    { "chapterId": "chap_001", "chapterTitle": "第 1 章 机器学习基础",
      "date": "2026-12-09", "accuracy": 0.75 }
  ],
  "weakPoints": [
    { "chapterId": "chap_001", "chapterTitle": "第 1 章 机器学习基础",
      "accuracy": 0.55,
      "advice": "章节「第 1 章 机器学习基础」正确率 55%，建议回看对应视频并加强练习" }
  ] }
```

规则：

- `profile` 各项口径见 FR-022 `:489`：整体正确率 = 已判分作答中答对数 / 已判分作答数；主观题均分只统计论述/场景；`lastActiveAt` 取「最近完成视频」与「最近作答」的较晚者。**无数据时相关字段为 `null`，不要填 0**。
- `trend` 只统计**有章节归属且已判分**的作答，按日期升序（FR-023 `:496`）。
- `weakPoints` 阈值 **60%**、按正确率升序取前 3；LLM 归因失败时用确定性兜底话术（FR-024 `:503`）。
- 数据来源：只读 `practice_answer` / `practice_question` / `practice_session` / `video` / `chapter` / `student_video_progress`，**不 import `self_practice`**（决策 D-09）。

### 2.6 GET `/api/v1/practice/available-videos` — 可选视频列表

Query：`studentId`（必填）、`courseId`（可选）

响应 `data`：

```json
{ "courses": [ { "courseId": "course_001", "title": "机器学习入门" } ],
  "videos": [
    { "videoId": "vid_01", "title": "1.1 机器学习概述与监督学习",
      "durationSeconds": 1500,
      "summary": "监督学习与无监督学习的区别；……",
      "completedAt": "2026-12-08T20:00:00+08:00" }
  ] }
```

规则：

- **只返回 `completed_at` 非空的视频**——未学完的视频不出现在可选列表（异常清单 `:783`）。
- 不传 `courseId` 时 `videos` 返回空数组，只给课程列表。
- `summary` 供章节考试筛选非空摘要（FR-036 `:626`）。
- **不返回 `contentMd`**（决策 D-18）：v1.0 学员端无鉴权，返回课件全文等于公开。课件内容由**后端**在出题时从 `video.content_md` 读取。
- 前端按 `durationSeconds` 累加做 **45–120 分钟**校验，后端不校验（决策 D-01）。

### 2.7 POST `/api/v1/practice/generate` — 发起自主练习

请求（**`courseDocument` 可省略**，推荐不传）：

```json
{ "studentId": "stu_1001",
  "courseId": "course_001",
  "videos": [ { "videoId": "vid_01" }, { "videoId": "vid_02" } ] }
```

响应 `data`：

```json
{ "practiceId": "pr_001",
  "sessionType": "practice",
  "courseTitle": "机器学习入门",
  "generationStatus": "generating",
  "generationError": null,
  "questions": [ /* 就绪时返回 §0 题目对象；generating / failed 为空数组 */ ],
  "warnings": [] }
```

规则（决策 D-26 后台继续出题）：

- **同步预占 + 后台出题**：校验通过后创建 `generation_state=generating` 会话并提交，立即返回 `practiceId` + `generationStatus=generating` + `questions=[]`；后台线程池继续出题并落库。前端轮询 §2.11：`generating` 继续等待，`ready` 取脱敏题目进入答题，`failed` 展示 `generationError`（不占次数，可重新发起）。若后台任务极快完成（如测试同步执行器），本接口可能直接返回 `ready` + 脱敏题目。
- **幂等**：同一学员同类型已有未归档 `generating` 会话时，重复发起返回原 `practiceId`（`generationStatus=generating`），不重复扣次、不重复调用 LLM。
- **每日限额 2 次**（中国时区自然日），超限返回 `429` + `20001`，**且不得触发 LLM 出题**（FR-040 `:656`）。**新出题在预占成功时即扣 1 次**，`generating` 计入次数；**`failed` 不计次数**；复用旧卷走 §2.30，仅在提交判分时扣次。
- `warnings` 在预占时写入（如课件缺失警告），生成中 / 完成后均返回。
- 后端**不校验时长**（决策 D-01）。
- **后端从 `video.content_md` 读取各视频内容**并按视频组装 `VideoContent` 列表（决策 D-17、D-18）。`courseDocument` 若传了则作为覆盖，**一般不传**。
- **出题按视频并行**，单视频失败不阻塞其他视频，缺额从其他视频补题；题量按**合并后总长度**用 `plan_counts` 计算（决策 D-17、FR-014 `:428`、FR-016 `:436`）。
- 代码填空仅当任一视频存在 ≥15 行代码块（FR-015 `:432`）。
- 每次重新出题，不复用历史题目（决策 D-02）；该口径只约束本接口与 §2.9，§2.30 的再次练习/考试按复用旧卷处理。
- 视频内容缺失 → 该视频不出题，在 `warnings` 里给一条 `{"videoId": "vid_03", "code": "VIDEO_CONTENT_MISSING", "message": "该视频暂无讲解内容，已跳过"}`（异常清单 `:778`）。
- **响应里不含 `referenceAnswer` / `explanation`**（防作弊）；`generating` / `failed` 时 `questions` 恒为空数组。

### 2.8 POST `/api/v1/practice/grade` — 提交判分

请求：

```json
{ "practiceId": "pr_001",
  "answers": [
    { "questionId": "q1", "answer": [0, 2] },
    { "questionId": "q2", "answer": "我的作答" },
    { "questionId": "q3", "answer": ["len(arr)", "-1"] }
  ] }
```

响应 `data`：

```json
{ "practiceId": "pr_001",
  "totalScore": 8.5,
  "fullScore": 10,
  "correctCount": 6,
  "questionCount": 10,
  "results": [
    { "questionId": "q1", "isCorrect": true, "score": 1.0, "feedback": "正确",
      "referenceAnswer": { "answer": [0, 2] }, "explanation": "分类与回归都有标签……" },
    { "questionId": "q2", "isCorrect": false, "score": 0.5, "feedback": "要点不全，缺少正则化",
      "referenceAnswer": { "points": ["训练误差小", "测试误差大", "正则化/早停"] },
      "explanation": "……" }
  ] }
```

规则：

- `indefinite` / `code` 走确定性判分；`essay` / `scenario` 调批改 Agent（FR-019 `:448`）。
- 已提交的练习重复提交 → `409` + `20003 PRACTICE_ALREADY_SUBMITTED`。
- 会话 `generationStatus` 为 `generating`（出题中）或 `failed`（出题失败）时 → `409` + `10003 CONFLICT`，不判分、不写答案（决策 D-26）。
- 提交后**批量**插入作答记录（数据一致性 `:865`），并清空该会话草稿字段。
- 批改异常时该题标记转人工（`isCorrect=null`、`feedback` 写明），**不阻塞其它题**（`:785`、ACC-013 `:1140`）。
- **复用旧卷会话（§2.30）提交**（决策 D-25）：没有 LangGraph checkpoint，从 `collect_answers` 直接判分；判分前在锁内再次校验当日次数（新出题次数 + 已提交复用次数），超限返回 `429` + `20001` 且不判分/不写答案；判分成功后扣当天 1 次。草稿/未提交不扣次。
- **章节考试不允许交白卷**（2026-12-19 补充）：`session_type=chapter_exam` 的会话提交时，`answers` 为空或所有题目作答均为空（选择/代码为空数组、主观题为空或纯空白文本）→ `422` + `10001 VALIDATION_ERROR`，不进入判分、不写作答、复用会话不扣次数；允许部分作答（未作答题目按错误计分）。自主练习空卷仍可提交。

### 2.9 POST `/api/v1/practice/chapter-exam` — 发起章节考试

请求（需求书 `:1044-1055`）：

```json
{ "studentId": "stu_1001",
  "chapterId": "chap_001",
  "courseId": "course_001",
  "courseTitle": "机器学习入门",
  "videos": [
    { "videoId": "vid_01", "title": "1.1 机器学习概述与监督学习", "summary": "监督学习与无监督学习的区别；……" },
    { "videoId": "vid_02", "title": "1.2 过拟合与正则化", "summary": "过拟合与欠拟合的判别；……" }
  ] }
```

响应 `data`：同 2.7，`sessionType` 为 `"chapter_exam"`（同样支持后台继续出题：通常返回 `generationStatus=generating` + `questions=[]`，轮询 §2.11；同一学员已有生成中考试时幂等返回原 `practiceId`）。

规则：

- 题量**固定 20 不定项 + 5 论述 + 1 代码填空 + 1 场景**（FR-037 `:634`）；无代码块时代码填空静默跳过（`:636`）。
- 出题上下文 = 各视频「标题 + 摘要」按小节拼接，跳过空摘要（`:635`）。
- 全部摘要为空 → `20005 PRACTICE_NO_EXAMABLE_CONTENT`，提示「该章节暂无可考内容」（FR-036 `:626`）。
- **每日限额 1 次**，与练习限额**独立计数**（FR-040 `:656`）；新出题预占成功时即扣 1 次（`generating` 计入、`failed` 不计），复用旧卷走 §2.30（提交判分时扣次）。
- 判分与结果展示复用 2.8（FR-038 `:641`）；落库用 `session_type=chapter_exam` 区分（`:644`）。
- 章节考试**不支持暂存**（§2.29 返回 `422` + `10001`）。
- 章节考试提交**不允许交白卷**（§2.8）：全部题目未作答返回 `422` + `10001`，允许部分作答。

### 2.10 GET `/api/v1/practice/history` — 练习/考试记录

Query：`studentId`（必填）、`sessionType`（可选，`practice` / `chapter_exam`，缺省返回全部）

响应 `data`：

```json
{ "sessions": [
    { "practiceId": "pr_001", "sessionType": "chapter_exam",
      "courseTitle": "机器学习入门",
      "startedAt": "2026-11-28T10:00:00+08:00",
      "submittedAt": "2026-11-28T10:35:00+08:00",
      "status": "submitted",
      "totalScore": 22.5, "fullScore": 27,
      "correctCount": 15, "questionCount": 27,
      "draftSavedAt": null,
      "generationStatus": "ready", "generationError": null },
    { "practiceId": "pr_002", "sessionType": "practice",
      "courseTitle": "机器学习入门",
      "startedAt": "2026-12-18T10:00:00+08:00",
      "submittedAt": null,
      "status": "in_progress",
      "totalScore": null, "fullScore": null,
      "correctCount": 0, "questionCount": 14,
      "draftSavedAt": "2026-12-18T10:05:00+08:00",
      "generationStatus": "ready", "generationError": null },
    { "practiceId": "pr_003", "sessionType": "practice",
      "courseTitle": "机器学习入门",
      "startedAt": "2026-12-19T10:00:00+08:00",
      "submittedAt": null,
      "status": "in_progress",
      "totalScore": null, "fullScore": null,
      "correctCount": 0, "questionCount": 0,
      "draftSavedAt": null,
      "generationStatus": "generating", "generationError": null },
    { "practiceId": "pr_004", "sessionType": "practice",
      "courseTitle": "机器学习入门",
      "startedAt": "2026-12-19T10:10:00+08:00",
      "submittedAt": null,
      "status": "in_progress",
      "totalScore": null, "fullScore": null,
      "correctCount": 0, "questionCount": 0,
      "draftSavedAt": null,
      "generationStatus": "failed", "generationError": "出题失败，请稍后重试" }
  ] }
```

规则（决策 D-25、D-26）：

- 返回**未归档的已提交记录** + **未归档且已暂存的自主练习草稿**（`status=in_progress`、`draftSavedAt` 非空）+ **D-26 新流程未归档的未提交会话**（`status=in_progress` 且 `generation_status` 非空：出题中 / 待作答 / 出题失败，练习与章节考试都包含），按发起时间倒序（FR-021 `:456`、FR-039 `:651`）。
- 旧 `generation_state` 为空且未暂存的孤儿 `in_progress` 不返回；复用旧卷会话（`generation_state` 为空）在未暂存 / 未提交前仍不返回（D-25 口径）。
- 再次练习/考试时被替换的旧会话记录归档（`archived_at` 非空），不再出现在历史列表，但旧会话与旧作答保留供学情分析统计。
- 草稿 / 待作答记录：`submittedAt=null`、`totalScore=null`、`fullScore=null`、`correctCount=0`，`questionCount` 为试卷题目数；`generating` 记录 `questionCount=0`；`failed` 记录带 `generationError` 且不占次数。
- 每条记录带 `generationStatus`（`generating` / `ready` / `failed`；D-26 之前的旧记录与复用会话按 `ready` 返回）与 `generationError`（仅 `failed` 非空）。
- 章节考试记录展示 `courseTitle`。

### 2.11 GET `/api/v1/practice/{practiceId}` — 练习回顾

响应 `data`：

```json
{ "practiceId": "pr_001",
  "sessionType": "practice",
  "courseTitle": "机器学习入门",
  "status": "submitted",
  "generationStatus": "ready",
  "generationError": null,
  "warnings": [],
  "startedAt": "2026-11-28T10:00:00+08:00",
  "submittedAt": "2026-11-28T10:20:00+08:00",
  "totalScore": 8.5, "fullScore": 10,
  "correctCount": 6, "questionCount": 10,
  "questions": [
    { "questionId": "q1", "type": "indefinite", "videoId": "vid_01",
      "stem": "……", "options": [ … ],
      "myAnswer": [0, 2], "isCorrect": true, "score": 1.0, "feedback": "正确",
      "referenceAnswer": { "answer": [0, 2] }, "explanation": "……" }
  ] }
```

规则：

- `status != "submitted"` 时**不返回** `referenceAnswer` / `explanation`（防作弊）。
- `myAnswer` 为 `null` 表示该题未作答；未提交练习已暂存草稿时，`myAnswer` 回填草稿对应答案（决策 D-25）。
- 响应可带 `draftSavedAt`（ISO8601；未暂存为 `null`）。
- **后台出题状态（决策 D-26）**：`generationStatus` 为 `generating` / `ready` / `failed`（旧记录与复用会话按 `ready`）；`generationError` 在 `failed` 时为可读失败原因；`warnings` 为出题时写入的警告列表（如 `VIDEO_CONTENT_MISSING`）。`generating` / `failed` 时 `questions=[]`、`questionCount=0`，不返回任何题目、答案或解析。
- 不存在 → `404` + `20002 PRACTICE_NOT_FOUND`。

---

### 2.12 GET `/api/v1/catalog/courses` — 课程列表（主页用）

**[补充] 2026-12-11 组长新增。** 主页课程列表：数据**只读本地 `course` / `chapter` / `video` 三张表**，
不接上游课程系统（与决策 D-14 的「v1.0 用本地 course 表」一致）。

Query：

| 参数 | 必填 | 说明 |
|---|---|---|
| `level1` | 否 | 一级分类，如 `人工智能` |
| `level2` | 否 | 二级分类，如 `机器学习` |
| `keyword` | 否 | 在课程标题 / 简介里模糊匹配 |
| `page` | 否 | 页码，从 1 开始，默认 1 |
| `pageSize` | 否 | 每页条数，默认 9，取值 1–24 |

响应 `data`：

```json
{ "items": [
    { "courseId": "1947866074820304898",
      "title": "第五模块: Transformer热身赛",
      "subjectLevel1": "人工智能",
      "subjectLevel2": "大模型算法开发岗",
      "description": "本模块是 Transformer 模型的入门启蒙内容，专为想要踏入 AI 核心模型领域的学习者设计。",
      "coverUrl": "/covers/upstream/c1-transformer.jpg",
      "lessonNum": 8,
      "chapterCount": 0,
      "videoCount": 0,
      "durationSeconds": 5293 },
    { "courseId": "1928275357156421633",
      "title": "MYSQL技术",
      "subjectLevel1": "数据库开发",
      "subjectLevel2": "数据库与JDBC",
      "description": "这门MySQL课程旨在全面培养学员的数据库管理与操作技能……",
      "coverUrl": "/covers/upstream/c19-mysql.jpg",
      "lessonNum": 20,
      "chapterCount": 0,
      "videoCount": 0,
      "durationSeconds": null } ],
  "total": 32,
  "page": 1,
  "pageSize": 9,
  "totalPages": 4 }
```

规则：

- 分类与关键词条件**下推到 SQL**，不在应用层过滤。
- 只返回 `course.listed = true` 的课程：联调课程 `course_001` 留在库里给学情 / 练习演示，**不出现在主页**。
- `lessonNum` / `durationSeconds` **如实来自上游课程快照**（上游字段 `lessonNum` / `duration`）；上游为 0 就返回 0，前端显示「暂无课时」。
  本地课程没有这两个字段时，**沿用**章节 / 视频聚合的结果（不编造）。
- **`durationSeconds` 允许为 `null`**：上游 `duration` 本身可能是 null（如 `MYSQL技术`），
  此时**如实返回 null**，前端显示「暂无时长」——**不编造 0**。
- `chapterCount` / `videoCount` 是本地章节 / 视频表的聚合值；上游快照没有章节与视频，因此为 0，**不编造**。
- `coverUrl` 是静态资源相对路径（本地生成的封面在 `frontend/public/covers/upstream/`），没有封面时为 `null`。
- `description` 是**去掉 HTML 标签、解开 `&nbsp;` `&ldquo;` 等实体后的纯文本**；卡片上截断展示，详情页展示完整。
- 无匹配时 `items` 为空数组、`total` 为 0，**不抛异常**。
- `pageSize` 越界（<1 或 >24）→ `422` + `10001`。

> **数据来源**：上游课程系统**全部 4 页**快照（上游共 38 门 / 4 页）。四页合计 **38 条记录**，
> 但 **JavaSE 六部分在第 1 / 2 / 3 页重复出现**，按课程 id 去重后是 **32 门**——
> 主页展示的是这 32 门，不是 38 门。原文存 `scripts/data/upstream_courses_page1..4.json`，
> `scripts/seed.py` 合并四页后按 id 去重（首次出现优先）逐字段读入，**课程名一字不改**。
> 分类名取自上游分类树（上游 `GET /eduservice/subject/getAllSubject` 的实时返回，
> 与 `data/mbz-edu-frontend/src/api/course.js` 的 `FALLBACK_SUBJECTS` 一致）。
> 有两门课的分类 id 不在上游树里，**按内容推断**并登记在 `scripts/seed.py` 的 override 表中：
> `第十一模块：LangChain与Agent全栈实战` → 大模型应用开发岗；`每章作业详解` → 后端开发 / 作业讲解。
> 运行时**不调用上游 API**（决策 D-14 档位 A）。

### 2.13 GET `/api/v1/catalog/categories` — 分类导航

**[补充] 2026-12-11 组长新增。** 主页的分类胶囊。

响应 `data`：

```json
{ "categories": [
    { "level1": "人工智能", "children": ["大模型算法开发岗", "大模型应用开发岗"] },
    { "level1": "前端开发", "children": ["JavaScript", "jquery"] },
    { "level1": "后端开发", "children": ["Java基础", "JavaEE", "框架技术", "操作系统与架构设计", "实战项目", "作业讲解"] },
    { "level1": "数据库开发", "children": ["数据库与JDBC"] } ] }
```

规则：

- 一级分类固定四类在前（人工智能 / 前端开发 / 后端开发 / 数据库开发），其余分类按名称排在后面。
- 二级分类来自 `course.subject_level2` 去重；**缺分类的老数据不进分类导航**（课程列表里仍然可见）。
- 只统计 `listed = true` 的课程，分类导航跟着主页列表走。
- 分类来自本地课程数据，**不随上游系统变化**。

### 2.14 POST `/api/v1/auth/login` — 学员登录

**[修订] 2026-12-12 决策 D-19：手机号 + 口令，签发 JWT（推翻 P-04）。**

> 旧的「账号 + 明文口令 + 进程内随机串」演示登录**已下线**：
> 口令在库里是 **bcrypt 哈希**，令牌是 **HS256 签名的 JWT**（载荷含 `studentId` 与 `role`，默认 24 小时）。
> 签名密钥来自环境变量 **`AUTH_SECRET_KEY`**：设置了它，进程重启后令牌**仍然有效**；
> 服务器部署未设置时由容器入口**首次启动自动生成并持久化**（命名卷 `auth-secret`，
> 重建容器沿用同一把，登录态不丢；2026-12-12 起 compose 不再要求手动设置该变量）；
> 本地开发（不经容器入口）回退**进程内随机密钥**，重启后已签发令牌全部失效（`401` / `70003`）。

请求：

```json
{ "mobile": "13800000000", "password": "stu123" }
```

响应 `data`：

```json
{ "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": { "studentId": "stu_1001",
            "mobile": "138****0000",
            "displayName": "学员 · 张同学",
            "role": "student",
            "avatar": null,
            "vipLevel": 0 },
  "expiresIn": 86400 }
```

规则：

- **手机号 + 口令**登录；手机号格式必须是 11 位中国大陆手机号，否则 `422` + `10001`。
- 口令用 **bcrypt** 校验，**库里不存明文**。
- **不泄露账号是否存在**：账号不存在与口令错误都是 `401` + `70001 AUTH_INVALID_CREDENTIALS`，
  **提示文案一致**（"手机号或密码不正确"）。
- 账号被停用（`status != active`）→ `403` + `70005 AUTH_ACCOUNT_DISABLED`。
- 登录响应**不回显口令**，手机号**脱敏**。
- 成功登录会 `loginTimes + 1`、更新 `lastLoginAt`（写 `student` 表）。
- token 由前端存在 `localStorage`（`mbz_token`），请求头带 `Authorization: Bearer <token>`。

### 2.15 GET `/api/v1/auth/demo-accounts` — 演示账号清单

**[补充] 2026-12-11 组长新增；2026-12-12 随 D-19 调整字段。** 登录页的快捷入口。

响应 `data`：

```json
{ "accounts": [
    { "studentId": "stu_1001", "displayName": "学员 · 张同学",
      "mobileMasked": "138****0000", "role": "student", "password": "stu123" } ] }
```

规则：

- **明文返回口令是刻意的**（演示环境一键填充），仅限演示环境；
  **正式上线前必须下线该接口或加开关**（D-19 的遗留风险）。
- 手机号**只给脱敏值**（`mobileMasked`）；登录页一键填充用前端的演示常量。
- 演示学员就是 `student` 表里的 `stu_1001`（种子数据）。


### 2.16 GET `/api/v1/me/courses` — 我的课程

**[补充] 2026-12-11 组长新增；2026-12-12 起为受保护接口（D-19）。** 「我的课程」页。数据只读本地 `course` / `video` / `student_video_progress` 与 `student_course_purchase`，不接上游课程系统；课程集合按当前学员有效购课记录筛选（D-20）。

请求头：`Authorization: Bearer <token>`（2.14 签发的 JWT）。**学员 id 从令牌取**。

Query：`keyword`（可选，课程名 / 简介关键词）、`page`（默认 1）、`pageSize`（默认 8，1~24）。

响应 `data`：

```json
{ "items": [ { "courseId": "course_001", "title": "机器学习入门",
               "coverUrl": "/covers/ai-ml.jpg", "description": "分组项目联调用示例课程",
               "subjectLevel1": "人工智能", "subjectLevel2": "机器学习",
               "lessonNum": 3, "durationSeconds": 5400,
               "chapterCount": 1, "videoCount": 3, "completedVideoCount": 3,
               "progressPercent": 100, "lastLearnedAt": "2026-12-11T21:05:48+08:00" } ],
  "total": 1, "page": 1, "pageSize": 8, "totalPages": 1 }
```

规则：

- **口径**：仅返回 `student_course_purchase.status = active` 的课程；没有有效购课记录时返回空列表。课程进度仍由本地学习记录汇总。
- 进度 = 已完成视频数 / 该课视频总数（没有视频时为 0）；`completed_at` 为空的视频不算完成。
- 学习时间输出统一是**北京时间（+08:00）**（学习表库里存 naive UTC）；购课时间使用中国本地时间（`+08:00`）。
- 未带令牌 → `401` + `70002 AUTH_TOKEN_REQUIRED`；令牌无效 / 过期 → `401` + `70003 AUTH_TOKEN_INVALID`。

### 2.18 GET `/api/v1/me/courses/{courseId}/purchase` — 购课状态

受保护接口，当前学员 ID 从 JWT 取得。未购过或已退课均返回 HTTP 200 和 `purchased: false`；已购返回 `purchased: true`。

### 2.19 POST `/api/v1/me/courses/{courseId}/purchase` — 自助购课

受保护接口；联调阶段点一下即购课，不涉及支付、订单金额或订单号。响应为购课状态对象：

```json
{ "courseId": "course_001", "status": "active", "purchased": true,
  "purchasedAt": "2026-12-12T14:00:00+08:00", "cancelledAt": null }
```

重复购买幂等；已退课后再次购买复用原购课行。课程不存在返回 `404` + `70006 COURSE_NOT_FOUND`。

### 2.20 DELETE `/api/v1/me/courses/{courseId}/purchase` — 退课

受保护接口。只软删除购课记录（状态改为 `cancelled` 并设置 `cancelledAt`），不删除学习进度或练习/考试记录。没有有效购课记录返回 `404` + `70007 PURCHASE_NOT_FOUND`。

练习与章节考试列表及「我的课程」仅显示有效购课课程；**出题/考试生成接口本身不额外校验购课状态**。学情画像「已购课程数」仍按学习记录统计（D-20 的口径例外）。

### 2.22 GET `/api/v1/me/courses/{courseId}/videos` — 某门课的视频目录 + 我的观看进度

**[补充] 2026-12-14 组长批准（假视频占位联调）。** 受保护接口（D-19），**仅有效购课学员**：未购 / 退课 / 课程不存在均返回 `404` + `70007 PURCHASE_NOT_FOUND`。

响应 `data`：

```json
{ "courseId": "course_001", "courseTitle": "机器学习入门",
  "chapters": [
    { "chapterId": "chap_001", "chapterTitle": "第 1 章 机器学习基础",
      "videos": [
        { "videoId": "vid_01", "title": "1.1 机器学习概述与监督学习",
          "durationSeconds": 1500,
          "summary": "监督学习与无监督学习的区别；……",
          "watchedPercent": 100, "examReady": true,
          "progress": { "videoId": "vid_01", "positionSeconds": 300,
                        "totalWatchSeconds": 450,
                        "lastWatchedAt": "2026-12-14T16:00:00+08:00",
                        "completedAt": null, "completed": false } },
        { "videoId": "vid_02", "title": "1.2 过拟合与正则化",
          "durationSeconds": 1800, "summary": null,
          "watchedPercent": 0, "examReady": false, "progress": null }
      ] } ] }
```

规则：

- 章节结构与标题**直接来自课程目录**（同 §2.14 knowledge-points 数据源），播放页据此渲染假视频，保证标题与课程一致；
- `summary` 与知识点列表同源（§2.13）：章节考试出题用它做上下文，前端不必为同一门课发两次请求；**不返回 `contentMd`**（决策 D-18）；
- `progress` 为 `null` 表示从未观看；`completed = completedAt 非空`，与学情分析「已完成视频」同口径（看完口径见 §2.23 / D-23：播放位置四舍五入后 ≥80% 即落 `completed_at`）；
- **`watchedPercent` / `examReady`：出题资格口径**（2026-12-14 组长决定，域规则 `contexts/platform/domain/watch_rules.py`）：
  - `watchedPercent` = 观看百分比（0~100）：看完（`completedAt` 非空）记 100，否则按 `positionSeconds / durationSeconds` 四舍五入；时长未知时记 0；
  - `examReady` = `watchedPercent ≥ 80`（`EXAM_WATCH_THRESHOLD`）——**视频没看完 80% 就不给对应章节出题和考试**；
  - 百分比**取整后再比门槛**：界面显示「80%」就必须能考，避免自相矛盾；
- 前端**假视频**按本接口渲染并恢复续播位置；不提供真实视频流；
- **章节考试 / 自主练习联动**：两页都按本接口的 `examReady` 过滤——未达标的视频不进可选列表，改用「还没看完」提醒卡（逐条进度 + 「去观看」直达学习页 `?v=videoId`）；本接口不可用时退回课程目录，不阻断出题（口径与决策 D-01 的前端校验惯例一致，**后端出题接口不二次校验**）。
- 成功响应追加 `course`（形态同 §2.25 的 `CourseCard`），学习页无需再翻页扫描课程目录。本字段是兼容性新增，`source` / `vip` / `lessons` 不改；无权益仍返回 `source=null`，不返回课程或课时。

### 2.23 POST `/api/v1/me/videos/{videoId}/progress` — 上报观看进度

**[补充] 2026-12-14 组长批准。** 受保护接口（D-19），**仅有效购课学员**。写 `student_video_progress`（迁移 `c8d41e7a52b3` 新增三列：`last_position_seconds` / `total_watch_seconds` / `last_watched_at`）。**[修订] 2026-12-15 组长批准（D-23）：「看完」口径从「播到结尾」放宽为「四舍五入后 ≥ 80%」，与出题门槛同尺。**

请求体：

```json
{ "positionSeconds": 300, "watchedDeltaSeconds": 300, "completed": false }
```

响应 `data`：上报后的进度对象（同 §2.22 的 `progress` 结构）。

规则：

- `positionSeconds` 截到 `[0, 视频时长]`；`watchedDeltaSeconds` 强制非负后累加进 `total_watch_seconds`；
- **小数秒取整**：播放器给的是小数秒（如 `11.37`），服务端**先四舍五入再校验**，不因此返回 422（前端上报时也会取整）；
- `completed=true` **或** 播放位置视同看完（**四舍五入后 ≥ 80%**，与出题门槛 `EXAM_WATCH_THRESHOLD` 同尺，D-23）→ 落 `completed_at`（只在首次补，完成时间不回退）；完成瞬间 `watchedPercent` 按口径记 100；完成后学情分析「已完成视频」与章节考试「可选视频」**自动**更新（学情直接读本表；章节考试页读 §2.22 的 `progress.completed` 过滤，无需改其它接口）；
- 视频不存在 → `404` + `70009 VIDEO_NOT_FOUND`；未购课 → `404` + `70007 PURCHASE_NOT_FOUND`；
- 观看流水明细（每次观看一条）暂不落库，如需要再建 `video_watch_log` 表（另行审批）。

### 2.17 GET `/api/v1/me/profile` — 个人中心

**[补充] 2026-12-11 组长新增；2026-12-12 起为受保护接口（D-19）。** 「个人中心」页。请求头同 2.16。

响应 `data`：

```json
{ "accountId": "stu_1001", "studentId": "stu_1001", "displayName": "学员 · 张同学",
  "role": "student", "mobile": "138****0000", "avatar": null, "sign": null, "vipLevel": 0,
  "classId": null, "school": null, "sid": null, "age": null, "disabled": false,
  "loginTimes": 3, "lastLoginAt": "2026-12-12T21:05:48+08:00",
  "joinedAt": "2026-12-11T09:00:00+08:00", "updatedAt": "2026-12-12T21:05:48+08:00",
  "learning": { "learningCourseCount": 1, "completedCourseCount": 1,
                "totalVideoCount": 3, "completedVideoCount": 3,
                "totalStudySeconds": 5400, "dayStudySeconds": 5400,
                "weekStudySeconds": 5400, "monthStudySeconds": 5400,
                "quarterStudySeconds": 5400, "practiceCount": 0,
                "gradedAnswerCount": 0, "correctAnswerCount": 0,
                "accuracyPercent": null, "lastActiveAt": "2026-12-11T21:05:48+08:00" } }
```

规则：

- 字段与上游 `getMemberInfo` 一一对应（见 §2.15 之前的上游字段清单）：
  `id → accountId`、`nickname → displayName`、`mobile`、`avatar`、`sign`、`isVip → vipLevel`、
  `classId`、`school`、`sid`、`age`、`isDisabled → disabled`、`loginTimes`、
  `lastLoginTime → lastLoginAt`、`gmtCreate → joinedAt`、`gmtModified → updatedAt`、
  `dayStudyTime → learning.dayStudySeconds`（**单位：秒**，页面换算成分钟），
  `preDayRank` 等四个排名字段**不返回**（本地只有演示数据，没有横向排名，页面显示「暂无排名」）。
- 账号信息来自 **`student` 表**（决策 D-19）：手机号**脱敏**；
  档案字段（`avatar` / `sign` / `classId` / `school` / `sid` / `age`）没填就是 `null`
  （前端显示「未绑定 / 未填写 / 普通学员」），**不编造**。
- `loginTimes` / `lastLoginAt` 落在 `student` 表里（每次成功登录 +1 / 更新，重启不清零）。
- `learning.accuracyPercent` 在没有判分记录时为 `null`（**不编造 0**）。

### 2.21 POST `/api/v1/auth/register` — 学员自助注册

**[补充] 2026-12-12 决策 D-21。** 注册页用的公开接口；成功后**注册即登录**——
响应结构与 §2.14 登录完全一致，前端同样落 `localStorage`，无需再调登录。

请求（`Authorization` **不需要**）：

```json
{ "mobile": "13911112222", "password": "secret6" }
```

「确认密码」由前端本地校验，**接口不收**（契约只有这两个字段，不要发明 `confirmPassword`）。

响应 `data`（与 §2.14 登录一致）：

```json
{ "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": { "studentId": "stu_1002",
            "mobile": "139****2222",
            "displayName": null,
            "role": "student",
            "avatar": null,
            "vipLevel": 0 },
  "expiresIn": 86400 }
```

规则：

- 手机号格式必须为 11 位中国大陆手机号，口令 **6~64 位**，否则 `422` + `10001`。
- 手机号**唯一**：已注册 → `409` + `70008 AUTH_MOBILE_REGISTERED`
  （「该手机号已注册，请直接登录」），**不产生第二条记录**。
  注册**必须**明确告知"已注册"，不套用登录的"不泄露账号存在性"口径。
- 口令用 **bcrypt** 哈希落 `student.password_hash`，**库里不存明文、日志不落明文**。
- 新学员 id 沿用 `stu_` 前缀递增（`stu_1001` 是种子演示账号，新账号从 `stu_1002` 起），
  与学习 / 练习数据的 `student_id` 同一字符串口径；新账号档案字段（昵称 / 班级 / 学校 /
  VIP / 头像）一律 `null` / 0，**不编造**；`created_at` / `updated_at` 由表默认值填
  **中国本地时间**（与 `student` 表既有口径一致，Asia/Shanghai）。
- 注册成功直接签发 JWT（同 §2.14 的密钥与有效期），前端落 `localStorage` 后即为登录态。
- 注册**不验证手机号归属**（当前没有短信验证码服务）；公开部署前是否接入验证码
  由需求方决定（决策 D-21 的遗留风险，与 §2.15 演示账号接口同批上线前检查）。

### 2.24 GET `/api/v1/catalog/home` — 首页聚合（D-22）

公开接口。一次请求返回首页首屏所需的全部已上架课程和一级分类，**不分页**（当前约 32 门课；列表每页 8/24 门时，首页不再逐页扫描）。

响应 `data`：

```json
{ "items": [
    { "courseId": "course_002", "title": "第五模块: Transformer热身赛",
      "subjectLevel1": "人工智能", "subjectLevel2": "大模型算法开发岗",
      "description": "本模块是 Transformer 模型的入门启蒙内容",
      "coverUrl": "/covers/upstream/c1-transformer.jpg",
      "lessonNum": 8, "durationSeconds": 5293,
      "chapterCount": 0, "videoCount": 0 }
  ],
  "subjects": ["人工智能", "后端开发", "数据库开发"] }
```

- `items` 的课程卡片字段同 §2.12，只包含 `listed=true` 的课程，按 `courseId` 升序；
- `subjects` 为一级分类名，来自 §2.13 同一分类树；
- 前端保留精选与方向筛选逻辑，切换方向不再发请求。写入课程后最多缓存 60 秒。

### 2.25 GET `/api/v1/catalog/courses/{courseId}` — 按 id 直查课程（D-22）

公开接口。按路径参数 `courseId` 直接查询课程卡片，响应 `data` 为单个 `CourseCard`（字段同 §2.12）。

- 与旧版详情页用 `includeUnlisted=true` 翻页查找的范围一致：也支持未上架的联调 / 已购课程；
- 课程不存在：`404` + `70006 COURSE_NOT_FOUND`（`data=null`）；
- 课程详情页并行调用本接口与 §2.12 的 `/knowledge-points`；学习页使用 §2.22 返回的 `course`。

### 2.26 GET `/api/v1/me/videos/{videoId}/note` — 读取一节小节的笔记（D-24）

**[补充] 2026-12-15 组长批准。** 受保护接口，**登录即可——不查购课 / VIP**：
VIP 到期或退课后课程不能看，但历史笔记仍可读（学习页本身已购才能进，笔记跟着登录令牌走）。

响应 `data`：

```json
{ "videoId": "vid_01", "chapterId": "chap_001", "contentMd": "# 监督学习\n- 有标签", "updatedAt": "2026-12-15T14:30:00+08:00" }
```

- 从未写过 → `contentMd: null`（200，**不抛 404**），前端渲染空编辑器；
- `contentMd` 是 **Markdown 源文本**（前端 Tiptap 富文本编辑器双向转换），存储即导出格式。

### 2.27 PUT `/api/v1/me/videos/{videoId}/note` — 保存一节小节的笔记（D-24）

**[补充] 2026-12-15 组长批准。** 受保护接口，登录即可。请求体：

```json
{ "contentMd": "# 监督学习\n- 有标签" }
```

规则：

- **每一小节一条**：按 (学员, 视频) upsert `student_lesson_note`（迁移 `5a0617025ba6` 新表）；
- 空串（或纯空白）表示**清空笔记**（`content_md` 落 `NULL`），列表随之隐藏该条；
- 上限 20000 字符（Markdown 源文本），超出直接 422 + `10001`；
- 视频不存在 → `404` + `70009 VIDEO_NOT_FOUND`；
- 响应 `data` 同 §2.26。

### 2.28 GET `/api/v1/me/notes` — 我的全部笔记（D-24）

**[补充] 2026-12-15 组长批准。** 受保护接口，**登录即可——不查购课 / VIP**（个人中心「我的笔记」，
VIP 到期后仍可查看与导出）。响应 `data`：

```json
{
  "items": [
    { "videoId": "vid_02", "videoTitle": "1.2 过拟合与正则化",
      "chapterId": "chap_001", "chapterTitle": "第 1 章 机器学习基础",
      "courseId": "course_001", "courseTitle": "机器学习入门",
      "contentMd": "…", "updatedAt": "2026-12-15T14:31:00+08:00" }
  ],
  "total": 1
}
```

- 按更新时间倒序；只返回**有内容**的笔记（清空过的不出现）；
- 联 `video` / `chapter` / `course` 三表给出完整标题链，供列表展示与 Markdown 导出；
- **本接口返回全部笔记**（不分页）：「我的笔记」列表的**搜索与每页 5 条分页在前端做**，导出也针对全部笔记，因此前端一次取全量即可，无需再调接口。

### 2.29 PUT `/api/v1/practice/{practiceId}/draft` — 暂存练习草稿（D-25）

**[补充] 2026-12-18 决策 D-25。** 受保护接口（沿用路径参数 `practiceId` 归属校验）。

请求体：

```json
{ "answers": [ { "questionId": "q1", "answer": [0, 2] } ] }
```

响应 `data`：

```json
{ "practiceId": "pr_001", "savedAt": "2026-12-18T10:05:00+08:00" }
```

规则：

- 仅 `sessionType=practice` 且 `status=in_progress` 会话可暂存；章节考试 → `422` + `10001`，已提交/已归档 → `409` + `20003`，出题中 / 出题失败（`generationStatus` 为 `generating` / `failed`）→ `409` + `10003`（决策 D-26）。
- `answers` 中 `questionId` 必须属于该会话题目，否则 `404` + `20006`；空数组允许（清空草稿内容）。
- 覆盖保存草稿；**不判分、不调用 LLM、不扣次数**。
- 会话不存在 → `404` + `20002`。

### 2.30 POST `/api/v1/practice/{practiceId}/retry` — 再次练习 / 再次考试（D-25）

**[补充] 2026-12-18 决策 D-25。** 受保护接口；无请求体（可传 `{}`）。

响应 `data`：

```json
{ "practiceId": "pr_002", "sessionType": "practice",
  "courseTitle": "机器学习入门", "questions": [ /* 同 §2.7，脱敏 */ ], "warnings": [] }
```

规则：

- 仅已提交且未归档的旧会话可再次练习 / 考试；否则 `409`；源会话不存在 → `404` + `20002`。
- 在一个事务内**归档旧会话 + 新建复用会话 + 复制旧卷题目**（生成新 `questionId`，题干/题型/参考答案/解析不变），**不调用任何 LLM**；原会话与 `practice_answer` 保留供学情统计。
- 响应题目脱敏（不含 `referenceAnswer` / `explanation`）。
- 次数口径：开始时只预检查当日次数（已用满 → `429` + `20001`，不创建新会话）；**提交 §2.8 判分成功时才扣当天 1 次**，仅暂存/不提交不扣次。
- 复用会话的作答支持暂存（练习）与提交判分；章节考试复用会话仍不可暂存。
- 再次练习后旧记录从 §2.10 历史消失，新会话在未提交/未暂存前不出现在历史。

---

## 3. 错误码

| code | HTTP | 常量 | 含义 |
|---|---|---|---|
| 0 | 200 | `OK` | 成功 |
| 10000 | 500 | `INTERNAL_ERROR` | 服务内部错误（细节只进日志） |
| 10001 | 422 | `VALIDATION_ERROR` | 请求参数不合法 |
| 10002 | 404 | `NOT_FOUND` | 资源不存在 |
| 10003 | 409 | `CONFLICT` | 资源状态冲突 |
| 20001 | 429 | `PRACTICE_DAILY_LIMIT_EXCEEDED` | 今日出题次数已达上限 |
| 20002 | 404 | `PRACTICE_NOT_FOUND` | 练习不存在 |
| 20003 | 409 | `PRACTICE_ALREADY_SUBMITTED` | 练习已提交，不可重复提交 |
| 20004 | 422 | `PRACTICE_VIDEO_CONTENT_MISSING` | 视频内容缺失 |
| 20005 | 422 | `PRACTICE_NO_EXAMABLE_CONTENT` | 该章节暂无可考内容 |
| 20006 | 404 | `PRACTICE_QUESTION_NOT_FOUND` | 题目不存在 |
| 30001 | 503 | `LLM_UNAVAILABLE` | 智能服务暂时不可用 |
| 30002 | 502 | `LLM_INVALID_JSON` | 智能服务输出异常，已丢弃本次结果 |
| 40001 | 404 | `STUDENT_NOT_FOUND` | 学生不存在 |
| 50001 | 404 | `SALES_COURSE_NOT_FOUND` | 课程不存在 |
| 50002 | 422 | `SALES_LEAD_INVALID` | 留资信息不合法（缺联系方式） |
| 60001 | 422 | `TEACHING_NO_EVIDENCE` | 无课件依据，无法作答 |
| 70001 | 401 | `AUTH_INVALID_CREDENTIALS` | 登录手机号或口令不正确（**不区分账号是否存在**） |
| 70002 | 401 | `AUTH_TOKEN_REQUIRED` | 受保护接口没带令牌 |
| 70003 | 401 | `AUTH_TOKEN_INVALID` | 令牌无效 / 被篡改 / 已过期 |
| 70004 | 403 | `AUTH_STUDENT_MISMATCH` | 请求里的学员 id 与令牌里的不是同一个人 |
| 70005 | 403 | `AUTH_ACCOUNT_DISABLED` | 账号已被停用 |
| 70006 | 404 | `COURSE_NOT_FOUND` | 课程不存在，无法购课 / 查询课程 |
| 70007 | 404 | `PURCHASE_NOT_FOUND` | 没有有效购课记录，无法退课 |
| 70008 | 409 | `AUTH_MOBILE_REGISTERED` | 注册手机号已被占用（**明确告知**，不产生第二条记录，D-21） |
| 70009 | 404 | `VIDEO_NOT_FOUND` | 视频不存在，无法上报观看进度（2026-12-14 假视频占位联调） |

错误响应体统一为 `{ "code": 20001, "message": "今日练习出题次数已达上限（每日 2 次）", "data": null }`。

---

## 4. 前端怎么用这份契约

1. `frontend/src/api/` 里每个接口一个函数，函数体先 `return mock`（JSON 直接抄本文件），Day 6 起把 `mock` 换成 `http.post(...)`。
2. Axios 拦截器统一解包：成功取 `data`，失败按 `code` 弹提示。
3. **不要在 mock 里发明字段**。契约里没有的字段，联调时一定会炸。
4. 发现契约有问题 → 提 Issue 给组长，不要自己改前端字段名。
