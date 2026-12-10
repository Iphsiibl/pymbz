# INDEX · 码帮智 · 教育智能体平台

5 人分组项目（组长 + 4 组员）。DDD 限界上下文 + Ports & Adapters 的模块化单体。
本文件是**总索引**：想知道某个目录或文件干什么，先看这里。

| 我想找… | 去这里 |
|---|---|
| 每个目录/文件干什么（后端） | [`docs/后端索引.md`](docs/后端索引.md) |
| 每个目录/文件干什么（前端） | [`docs/前端索引.md`](docs/前端索引.md) |
| 怎么跑起来、技术栈、负责人表 | [`README.md`](README.md) |
| **文档之间有冲突时以谁为准** | [`docs/决策记录.md`](docs/决策记录.md) |
| 我该干什么（每人一份，含 Issue 表） | [`docs/分组说明/`](docs/分组说明/README.md) |
| 接口长什么样（前端 mock 依据） | [`docs/契约/API契约.md`](docs/契约/API契约.md) |
| 跨人唯一的契约 | [`docs/契约/端口契约.md`](docs/契约/端口契约.md) |
| 上游课程系统怎么对接 | [`docs/契约/上游课程系统接口.md`](docs/契约/上游课程系统接口.md) |
| 怎么部署上云 | [`docs/部署手册.md`](docs/部署手册.md) |
| 表结构与读写归属 | [`docs/契约/数据模型.md`](docs/契约/数据模型.md) |

---

## 1. 顶层目录

| 路径 | 是什么 | 负责人 | 详见 |
|---|---|---|---|
| `api/` | 薄 REST 入口：FastAPI 实例、统一异常处理、路由聚合 | 组长 | [后端索引 §1](docs/后端索引.md) |
| `shared/` | 跨上下文共享：`common/`（零依赖工具）+ `infrastructure/`（技术能力） | 组长 | [后端索引 §2–3](docs/后端索引.md) |
| `contexts/` | 6 个业务领域，每个内部四层（生产者两层） | 各组员 | [后端索引 §4](docs/后端索引.md) |
| `scripts/` | 脚本：`seed.py` 灌种子数据 | 组长 | [后端索引 §5](docs/后端索引.md) |
| `alembic/` + `alembic.ini` | 数据库迁移（首个迁移建 9 张表；`DATABASE_URL` 覆盖目标库） | 组长 | — |
| `tests/` | 骨架测试 + **端口契约守卫** | 组长 | [后端索引 §6](docs/后端索引.md) |
| `frontend/` | Vue 3 工程：公共层 + 5 个业务页面 | 组长 + 各组员 | [前端索引](docs/前端索引.md) |
| `docs/` | 需求、决策记录、契约、分工文档、索引 | 组长 | §3 |
| `.github/workflows/` | CI：PR 上跑 `lint-imports` + `pytest` + 前端构建 | 组长 | — |

## 2. 顶层文件

| 文件 | 是什么 |
|---|---|
| `AGENTS.md` | AI agent 入口：命令、硬性护栏、代码风格、PR 规范——所有 coding agent 先读它 |
| `README.md` | 项目说明、技术栈、目录结构、启动命令、模块负责人表 |
| `INDEX.md` | 本文件 |
| `pyproject.toml` | pytest / 覆盖率门槛 80% / ruff 配置 |
| `requirements.txt` | 运行时依赖 |
| `requirements-dev.txt` | 开发依赖（含 import-linter） |
| `.importlinter` | 5 条依赖契约（纯 ASCII，中文注释会触发 Windows GBK 解码错误） |
| `.gitignore` | 不提交的文件清单 |

---

## 3. `docs/` 文档地图

```
docs/
├── 决策记录.md              ← 18 条矛盾裁决 + 10 条组长拍板 + 3 条待需求方确认
├── 后端索引.md              ← 后端每个目录/文件的作用与状态
├── 前端索引.md              ← 前端每个目录/文件的作用与状态
├── 契约/
│   ├── 端口契约.md          🔒 已冻结，代码在 contexts/self_practice/domain/ports.py
│   ├── API契约.md           🔒 已冻结，11 个接口的请求/响应 JSON
│   └── 数据模型.md          9 张表，模型在 shared/infrastructure/db/models.py
├── 分组说明/
│   ├── README.md            ← 必读顺序、Issue 转化方法、每日节奏
│   ├── 00-组长-公共基础设施与集成.md
│   ├── 01-组员1-练习闭环.md
│   ├── 02-组员2-智能营销.md
│   ├── 03-组员3-智能助教.md
│   ├── 04-组员4-学情分析.md
│   ├── 05-后台管理-弹性任务清单.md   ← 默认不做，Day 8 后弹性
│   └── 分组项目规划.md       ← 原始规划（6 人版，部分已被决策记录覆盖）
├── 协作记录/
│   └── Day1-开工会议程.md    ← 开工会怎么开：议程、定项、讨论点、纪要模板
├── 需求说明书/               ← 原始需求（只读，不要改）
└── 仓库使用技巧/             ← GitHub 协作说明（分支 / PR / 冲突）
```

**必读顺序**（Day 1 会前）：`决策记录.md` → `契约/API契约.md` → `契约/端口契约.md`（组员 1 必读）→ `契约/数据模型.md` → 你自己的分工文档。

> `分组项目规划.md` 是按 **6 人组**写的，本组 5 人。两者冲突处**以 `决策记录.md` 为准**。

---

## 4. 谁负责什么

| 成员 | 后端 | 前端 | 分工文档 |
|---|---|---|---|
| 组长 | `shared/` + `api/` + 契约冻结 + 部署 + 集成 + review | 公共层（不做业务页面） | `docs/分组说明/00-*.md` |
| 组员 1 | `self_practice` + `exam_paper_generation` + `exam_grading` | 自主练习页 + 章节考试页 | `docs/分组说明/01-*.md` |
| 组员 2 | `sales_assistant` | 对话页 · 营销窗口 | `docs/分组说明/02-*.md` |
| 组员 3 | `teaching_assistant` | 对话页 · 答疑窗口 | `docs/分组说明/03-*.md` |
| 组员 4 | `learning_analytics` | 学情看板页 | `docs/分组说明/04-*.md` |

**组员不能改**：`shared/`、`api/`、`contexts/self_practice/domain/ports.py`、`docs/`、根 `README.md`。要改先在群里说，由组长合并。

> **前端（2026-12-10 二次修订）**：前端源码恢复进仓库正常跟踪（当日曾短暂移出，已回滚）；「仅供测试」定位保留——约束只限技术自由度，不限制入库；CI 保留前端构建检查。

---

## 5. 依赖方向（`lint-imports` 强制）

```
api → contexts.<领域>.interface → application → domain ← infrastructure
             │
             └→ shared.infrastructure → shared.common
```

- `shared` 不依赖任何 `contexts` 或 `api`
- `contexts` 之间互相独立；生产者只允许额外依赖 `contexts.self_practice.domain.ports`
- `application` 不得 import `infrastructure`（依赖倒置）
- `domain` 不得 import 任何其它层

---

## 6. 提交前必跑

```bash
lint-imports                        # 5 条依赖契约必须全 KEPT
pytest                              # 全绿 + 覆盖率 ≥80%
npm --prefix frontend run build     # 前端构建通过
```

CI（`.github/workflows/ci.yml`）在每个 PR 上跑同样三条。

---

## 7. 不提交的东西（都已在 `.gitignore`）

| 类别 | 路径 |
|---|---|
| Python 缓存 | `__pycache__/`、`*.pyc`、`.pytest_cache/`、`.ruff_cache/`、`.mypy_cache/` |
| 测试产物 | `.coverage`、`coverage.xml`、`htmlcov/` |
| 依赖 | `.venv/`、`node_modules/`、`*.egg-info/` |
| **import-linter 图缓存** | `.import_linter_cache/` |
| 数据库 | `*.db`、`*.sqlite3`、`*.db-journal`、`*.sqlite3-journal` |
| 前端产物 | `frontend/dist/`、`frontend/.vite/` |
| 环境与密钥 | `.env`、`.env.local`、`*.pem`、`*.key`、`id_rsa` |
| IDE / 系统 | `.idea/`、`.vscode/`、`Desktop.ini`、`Thumbs.db`、`.DS_Store` |
| 日志 | `*.log` |

**必须提交的**（别误加进 `.gitignore`）：`frontend/package-lock.json`、`.importlinter`、`.env.example`（如果建）、`alembic/versions/`（迁移脚本，已就绪）。

---

## 8. 还没建的（按计划会补）

| 缺失 | 什么时候 | 说明 |
|---|---|---|
| `contexts/admin_console/` | 默认不做 | 见 `docs/分组说明/05-*.md` |
| `orchestrator/` | 不做 | 需求书标注「预留，本次交付不实现」 |
