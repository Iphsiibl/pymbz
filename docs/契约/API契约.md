# API 契约（Day 1 冻结）

| | |
|---|---|
| 状态 | **已冻结**。前端据此用 mock 先行开发，Day 6 起逐接口替换真实数据（规划 `:223`） |
| 改动流程 | 提 Issue → 组长同意 → 同步前端负责人与领域负责人 → 改本文件 |
| 权威性 | 路径与字段以本文件为准；需求书 §15.1 与规划 §4 冲突处见 `docs/决策记录.md` D-03、D-04、D-12 |

---

## 0. 统一约定

| 项 | 约定 |
|---|---|
| 前缀 | `/api/v1`（规划 `:49`） |
| 响应体 | **统一 `{code, message, data}`**，`code == 0` 为成功（决策 D-04）。需求书 §15.1 的示例是 `data` 内部结构 |
| 请求体 | **不加壳**，直接是业务 JSON |
| 字段命名 | **camelCase**（`practiceId` / `questionId` / `sessionType`）。数据库列名是 snake_case，由应用层转换 |
| 时间格式 | ISO8601 **带 `+08:00` 偏移**，如 `2026-12-09T10:00:00+08:00`。库里存 naive UTC，输出前用 `date_util.to_cn()` 转换 |
| 鉴权 | v1.0 **无**。学员端接口直接传 `studentId`（决策 P-04） |
| 列表分页 | v1.0 不分页（数据量小）。要加先提 Issue |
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

## 1. 接口清单（11 个）

| # | 方法 | 路径 | 负责人 | 需求依据 |
|---|---|---|---|---|
| 1 | GET | `/api/v1/health` | 组长 | §15.2 `:1091` |
| 2 | POST | `/api/v1/sales/chat` | 组员 2 | FR-001~004、FR-006 |
| 3 | POST | `/api/v1/sales/leads` | 组员 2 | FR-005 `:371`（**[补充]** 规划 §4 未列，见决策 D-13） |
| 4 | POST | `/api/v1/teaching/ask` | 组员 3 | FR-008~009 |
| 5 | GET | `/api/v1/analytics/student/{studentId}` | 组员 4 | FR-022~024 |
| 6 | GET | `/api/v1/practice/available-videos` | 组员 1 | FR-010 `:410` |
| 7 | POST | `/api/v1/practice/generate` | 组员 1 | §15.1.1 `:988`（决策 D-03） |
| 8 | POST | `/api/v1/practice/grade` | 组员 1 | §15.1.2 `:1016`（决策 D-03） |
| 9 | POST | `/api/v1/practice/chapter-exam` | 组员 1 | §15.1.3 `:1042`、FR-037 |
| 10 | GET | `/api/v1/practice/history` | 组员 1 | §15.1.4 `:1071`、FR-021、FR-039 |
| 11 | GET | `/api/v1/practice/{practiceId}` | 组员 1 | FR-021 `:456` |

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
  "questions": [ /* 见 §0 题目对象 */ ],
  "warnings": [] }
```

规则：

- **每日限额 2 次**（中国时区自然日），超限返回 `429` + `20001`，**且不得触发 LLM 出题**（FR-040 `:656`）。
- 后端**不校验时长**（决策 D-01）。
- **后端从 `video.content_md` 读取各视频内容**并按视频组装 `VideoContent` 列表（决策 D-17、D-18）。`courseDocument` 若传了则作为覆盖，**一般不传**。
- **出题按视频并行**，单视频失败不阻塞其他视频，缺额从其他视频补题；题量按**合并后总长度**用 `plan_counts` 计算（决策 D-17、FR-014 `:428`、FR-016 `:436`）。
- 代码填空仅当任一视频存在 ≥15 行代码块（FR-015 `:432`）。
- 每次重新出题，不复用历史题目（决策 D-02）。
- 视频内容缺失 → 该视频不出题，在 `warnings` 里给一条 `{"videoId": "vid_03", "code": "VIDEO_CONTENT_MISSING", "message": "该视频暂无讲解内容，已跳过"}`（异常清单 `:778`）。
- **响应里不含 `referenceAnswer` / `explanation`**（防作弊）。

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
- 提交后**批量**插入作答记录（数据一致性 `:865`）。
- 批改异常时该题标记转人工（`isCorrect=null`、`feedback` 写明），**不阻塞其它题**（`:785`、ACC-013 `:1140`）。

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

响应 `data`：同 2.7，`sessionType` 为 `"chapter_exam"`。

规则：

- 题量**固定 20 不定项 + 5 论述 + 1 代码填空 + 1 场景**（FR-037 `:634`）；无代码块时代码填空静默跳过（`:636`）。
- 出题上下文 = 各视频「标题 + 摘要」按小节拼接，跳过空摘要（`:635`）。
- 全部摘要为空 → `20005 PRACTICE_NO_EXAMABLE_CONTENT`，提示「该章节暂无可考内容」（FR-036 `:626`）。
- **每日限额 1 次**，与练习限额**独立计数**（FR-040 `:656`）。
- 判分与结果展示复用 2.8（FR-038 `:641`）；落库用 `session_type=chapter_exam` 区分（`:644`）。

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
      "correctCount": 15, "questionCount": 27 }
  ] }
```

规则：**只返回已提交**的记录，按时间倒序（FR-021 `:456`、FR-039 `:651`）。章节考试记录展示 `courseTitle`。

### 2.11 GET `/api/v1/practice/{practiceId}` — 练习回顾

响应 `data`：

```json
{ "practiceId": "pr_001",
  "sessionType": "practice",
  "courseTitle": "机器学习入门",
  "status": "submitted",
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
- `myAnswer` 为 `null` 表示该题未作答。
- 不存在 → `404` + `20002 PRACTICE_NOT_FOUND`。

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

错误响应体统一为 `{ "code": 20001, "message": "今日练习出题次数已达上限（每日 2 次）", "data": null }`。

---

## 4. 前端怎么用这份契约

1. `frontend/src/api/` 里每个接口一个函数，函数体先 `return mock`（JSON 直接抄本文件），Day 6 起把 `mock` 换成 `http.post(...)`。
2. Axios 拦截器统一解包：成功取 `data`，失败按 `code` 弹提示。
3. **不要在 mock 里发明字段**。契约里没有的字段，联调时一定会炸。
4. 发现契约有问题 → 提 Issue 给组长，不要自己改前端字段名。
