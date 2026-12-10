# AGENTS.md

码帮智 · 教育智能体平台 —— 5 人分组项目（组长 + 4 组员）。教培场景多智能体系统：售前咨询 → 答疑 → 自主练习 → 章节考试 → 学情分析。
后端 Python / FastAPI + DDD 限界上下文 + Ports & Adapters；前端 Vue 3 + Vite + Element Plus。

**在动手之前**：这个仓库的文档间矛盾已全部裁决完毕，唯一依据是 `docs/决策记录.md`（18 条裁决 + 10 条拍板）。不要重新裁决、不要"修复"文档间的不一致、不要改需求原文。

## Setup commands

环境：Windows / PowerShell（pwsh）。

- 装依赖:   `python -m venv .venv` 然后 `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`
- 种子数据: `.\.venv\Scripts\python.exe -m scripts.seed`（写入 1 课程 / 1 章节 / 3 视频 / 1 学生，**同时建表**；SQLite 文件在 `data/mbz.db`，已被 `.gitignore` 忽略）
- 起后端:   `.\.venv\Scripts\uvicorn.exe api.main:app --reload`（`/docs` 看 OpenAPI，`GET /api/v1/health` 冒烟）
- 测试:     `.\.venv\Scripts\python.exe -m pytest`（覆盖率门槛 80%，不达标即失败）
- 依赖契约: `.\.venv\Scripts\lint-imports.exe`（5 条契约必须全 KEPT）
- 前端:     `npm --prefix frontend install` / `npm --prefix frontend run dev` / `npm --prefix frontend run build`

两个坑：

1. **不要用 `python -m importlinter.cli` 跑依赖检查**——它不做任何检查、静默退出 0（假绿）。只用 `lint-imports` 可执行文件。
2. **Alembic 已初始化**（`alembic/` + `alembic.ini`）：全新库 `alembic upgrade head` 建表；由 `init_db()` / seed 建过的旧库先 `alembic stamp head` 记位再加迁移。加表/字段流程：改 `models.py`（组长）→ `alembic revision --autogenerate` → 人工 review → `alembic upgrade head`。

## Project layout

- `api/` — 薄 REST 入口：FastAPI 实例、统一异常处理（`handlers.py`）、路由聚合（`routes/`，领域 router Day 6 由组长 include）
- `shared/common/` — 零依赖工具：枚举、util、错误码与异常
- `shared/infrastructure/` — 技术能力：`llm/`（LLMPort + Fake/OpenAI 兼容双适配器，`LLM_PROVIDER` 切换）、`memory/`、`db/`（session + **9 张表模型**）、`web/`（ok/fail 信封）、`observability/`、`tool_registry/`
- `contexts/` — 6 个业务领域，内部 `interface → application → domain ← infrastructure`；`exam_paper_generation` / `exam_grading` 是两层生产者，不暴露 REST
- `scripts/seed.py` — 种子数据（全员联调共用，不要自己造数据）
- `tests/` — 骨架测试 + **端口契约守卫**（`test_ports_contract.py`）
- `frontend/` — Vue 3 工程；公共层（`src/api/http.js`、`components/`、`layouts/`、`router/`、`stores/`）组长维护，业务页面在各 `src/views/<领域>/`
- `docs/` — `决策记录.md`（裁决）、`契约/`（端口/API/数据模型）、`分组说明/`（每人分工 + Issue 表）、`后端索引.md`（逐文件说明）、`协作记录/`（会议）

## 硬性护栏（agent 最容易走弯路的地方）

1. **冻结契约不可改**：`contexts/self_practice/domain/ports.py` 与 `docs/契约/` 下的端口契约、API 契约已冻结。改签名会被 `tests/test_ports_contract.py` 拦。签名不够用 → 停下来说明，不要自行修改。
2. **依赖方向由 `lint-imports` 强制**：`domain` 不许 import `application` / `infrastructure` / `interface` / `shared.infrastructure`；`application` 不许 import `infrastructure`；`shared` 不依赖 `contexts` 与 `api`；`contexts` 互相独立（生产者只许额外依赖 `contexts.self_practice.domain.ports`）。不要"帮"项目加跨上下文 import。
3. **表模型只读**：`shared/infrastructure/db/models.py` 共 9 张表，组长维护。需要新字段先提出；领域层用自己的 dataclass 做业务判断，不要把 ORM 对象当业务对象传递。
4. **工具唯一出处，不要重新实现**：题型枚举只有 `shared/common/enums.py` 的 `indefinite / essay / code / scenario`（`multi_choice` 等旧名已作废）；出题字数口径用 `string_util.count_chars`；代码块判断用 `has_long_code_block`（≥15 行）；日期存 naive UTC，中国自然日判断用 `date_util.today_cn`；LLM 输出解析用 `json_util.loads`（非 JSON 重试一次后丢弃该题）。
5. **响应与错误**：路由一律 `return ok(...)`（信封 `{code, message, data}`），不写 `try/except`（`api/handlers.py` 统一转 `AppError`）；错误码只用 `shared/common/exception/codes.py` 里的 `ErrorCode`，不自造数字。
6. **业务红线**：不编造（无匹配课程如实告知并引导留资；无课件依据不答题）；手机号任何展示必须过 `mask_phone`；营销话术不得出现课时与价格；`generate` / `chapter-exam` / 未提交的详情**不得返回** `referenceAnswer` / `explanation`（防作弊）。
7. **API 形态**：路径与字段以 `docs/契约/API契约.md` 为准。练习出题是 `POST /practice/generate`、`POST /practice/grade`（**不是** `start` / `submit`）；接口字段 camelCase，DB 列 snake_case，由应用层转换。前端 mock 函数已预置在 `src/api/<领域>.js`（`USE_MOCK` 分支），不要发明契约之外的字段。
8. **出题上下文**：后端自己从 `video.content_md` 读并按视频组装 `VideoContent`（决策 D-18），不要依赖前端传 `courseDocument`；多视频**按视频并行**出题、单视频失败隔离并补题（决策 D-17），不要改成单次合并调用。
9. **`.importlinter` 与 `alembic.ini` 保持纯 ASCII**：两者都按 Windows 系统编码（GBK）解析，中文注释会让 `lint-imports` / `alembic` 直接崩溃。中文解释放 `docs/决策记录.md`。
10. **所有权——不要改其他人的模块**（对照表，详情见根 `README.md` 负责人表与各领域 `__init__.py` 头注释）：
    - **组长**：`shared/`、`api/`、`docs/`、根 `README.md` / `INDEX.md` / `AGENTS.md`
    - **组员 1**：`contexts/self_practice/` + `exam_paper_generation/` + `exam_grading/`
    - **组员 2**：`contexts/sales_assistant/`
    - **组员 3**：`contexts/teaching_assistant/`
    - **组员 4**：`contexts/learning_analytics/`
    - **前端**：源码在本仓库正常跟踪。公共层（`src/api/http.js`、`src/components/`、`src/layouts/`、`src/router/`、`src/stores/`）归组长；页面与领域 API 文件归各组员——组员 1：`src/api/practice.js` + `src/views/practice|exam/`；组员 2：`src/api/sales.js` + `src/views/chat/sales.vue`；组员 3：`src/api/teaching.js` + `src/views/chat/teaching.vue`；组员 4：`src/api/analytics.js` + `src/views/analytics/`。
    - agent 改动前先对照本表；确需跨目录修改 → 停下来说明理由，由目录负责人或组长执行。

## Code style

- Python 3.11+，类型注解齐全，`from __future__ import annotations`；ruff 规则见 `pyproject.toml [tool.ruff]`（line-length 100）
- 提交前跑 `lint-imports` + `pytest`，两者全绿才算完

## Testing instructions

- 单测: `.\.venv\Scripts\python.exe -m pytest`（pytest + pytest-cov，覆盖率 ≥80% 是硬门槛）
- 新增行为必须新增测试；分层测试口径：domain 纯函数单测 / application 注入 Fake 端口 / infrastructure 用 `FakeLLMAdapter` / interface 走 TestClient
- 改动端口签名时 `tests/test_ports_contract.py` 会红——这是设计如此，说明需要走契约变更流程而不是改测试
- 前端以 `npm --prefix frontend run build` 通过为检查标准；CI（`.github/workflows/ci.yml`）在 PR 上跑同样三条命令

## PR & commit conventions

- 从 `main` 切分支：`feat/<领域>-<做了什么>`（fix / docs 前缀同理）；**绝不直接 push `main`**
- 提交说明 `类型(领域): 做了什么`，类型只用 `feat` / `fix` / `docs`
- 一个 Issue 一个分支一个 PR；PR 说明写清改了什么、怎么验证、`Closes #编号`；审查人填组长
- 未经用户明确要求，不要执行 `git commit` / `git push`

## Security

- 永不提交密钥：`.env`、`*.pem`、`*.key`、`id_rsa` 已在 `.gitignore`；密钥一旦进历史必须轮换，删文件无效
- 必须提交的易漏文件：`frontend/package-lock.json`（CI 用 `npm ci`）、`.importlinter`
- 手机号落库可明文，**展示必须脱敏**（`string_util.mask_phone`）

## 前端约束

前端仅供测试，可以依据自己的分工，自由构建，最后合并后统一生成。

- 「仅供测试」约束的是**定位与技术自由度**（不设前端工程化门槛、页面技术细节可自由选择），**不是"代码不进仓库"**——前端源码在本仓库正常跟踪（2026-12-10 恢复）。
- CI 保留前端构建检查（`npm ci` + `npm run build`）；公共层（`http.js` / `components/` / `layouts/` / `router/` / `stores/`）归组长，改动先在群里说。