# mbz · 码帮智 · 教育智能体平台

5 人分组项目（组长 + 4 组员）。DDD 限界上下文 + Ports & Adapters 的模块化单体。

- 需求规格说明书：`docs/需求说明书/码帮智 · 教育智能体平台需求规格说明书.md`
- **裁决与拍板（冲突以它为准）：`docs/决策记录.md`**
- 分工文档：`docs/分组说明/`（6 份，每人一份）
- 契约：`docs/契约/`（端口契约 / API 契约 / 数据模型）

---

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.11+ / FastAPI / SQLAlchemy 2.x / Pydantic v2 / Alembic / pytest / import-linter |
| 架构 | DDD 限界上下文 + Ports & Adapters，`interface → application → domain ← infrastructure` |
| 前端 | Vue 3 + Vite + Element Plus + Pinia + Vue Router + Axios + ECharts |
| 数据库 | 开发 SQLite（零配置）→ 上线 MySQL 8（`DATABASE_URL` 环境变量切换） |
| 部署 | 阿里云 ECS + Docker Compose（backend + mysql + nginx），HTTPS 可选 |
| LLM | 全程 `FakeLLMAdapter`，v1.0 不接真实 LLM（决策 P-08） |

---

## 目录结构

```
├── api/                     薄 REST 入口（FastAPI 实例、异常处理、路由聚合）
├── shared/
│   ├── common/              零依赖工具：枚举、util、异常与错误码
│   └── infrastructure/      技术能力：llm / memory / db / web / observability / tool_registry
├── contexts/                业务领域（每个领域内部四层）
│   ├── sales_assistant/     智能营销        —— 组员 2
│   ├── teaching_assistant/  智能助教        —— 组员 3
│   ├── learning_analytics/  学情分析        —— 组员 4
│   ├── self_practice/       自主练习+考试   —— 组员 1（含冻结的 domain/ports.py）
│   ├── exam_paper_generation/ 出题生产者    —— 组员 1（两层，不暴露 REST）
│   └── exam_grading/          批改生产者    —— 组员 1（两层，不暴露 REST）
├── frontend/                Vue 3 工程（公共层由组长维护）
├── scripts/seed.py          种子数据
├── tests/                   骨架测试 + 端口契约守卫
├── docs/                    需求、决策记录、契约、分工文档
├── .importlinter            5 条依赖契约
└── .github/workflows/ci.yml CI
```

依赖方向（`lint-imports` 强制）：

```
api → contexts.<领域>.interface → application → domain ← infrastructure
             │
             └→ shared.infrastructure → shared.common
```

- `shared` 不依赖任何 `contexts` 或 `api`
- `contexts` 之间互相独立；生产者只允许额外依赖 `contexts.self_practice.domain.ports`
- `application` 不得 import `infrastructure`（依赖倒置）

---

## 快速开始

### 后端

```bash
# 1. 建虚拟环境并装依赖（Windows）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# 2. 灌种子数据（1 课程 / 1 章节 / 3 视频 / 1 学生；数据库文件在 data/mbz.db）
.\.venv\Scripts\python.exe -m scripts.seed

# 3. 启动
.\.venv\Scripts\uvicorn.exe api.main:app --reload
```

打开 <http://127.0.0.1:8000/docs> 看 OpenAPI；健康检查 `GET /api/v1/health`。

切 MySQL：`set DATABASE_URL=mysql+pymysql://user:pass@host:3306/mbz?charset=utf8mb4`。

> Alembic 已就绪：全新库用 `alembic upgrade head` 建表；由 `scripts.seed`（`init_db`）建过的旧库先 `alembic stamp head` 记位，之后再加迁移。

### 前端

```bash
npm --prefix frontend install
npm --prefix frontend run dev     # http://127.0.0.1:5173 ，/api 自动代理到 8000
```

---

## 线上演示环境

已用 Docker Compose（mysql + backend + nginx）部署在京东云 2 核 2G 服务器 `117.72.107.105`，并通过 **Cloudflare Tunnel** 挂在子域上：

| 看什么 | 地址 |
|---|---|
| 前端页面（公网，推荐） | <https://demo.youranfeng.cn/> |
| 接口文档（Swagger UI） | <https://demo.youranfeng.cn/docs> |
| 健康检查 | <https://demo.youranfeng.cn/api/v1/health> |
| 前端页面（直连服务器） | <http://117.72.107.105:8081/> |

- **公网地址怎么来的**：`demo.youranfeng.cn` 在 Cloudflare 里配成 CNAME 指向隧道（`<隧道ID>.cfargotunnel.com`，橙云代理），服务器上 `cloudflared` systemd 服务把请求回源到 `127.0.0.1:8081`。好处：不用备案、不用开 8081 公网端口、源站 IP 对外不可见。
- **直连地址的前提**：云上安全组需放行 TCP `8081`。没放行时走 SSH 隧道：`ssh -L 8081:127.0.0.1:8081 root@117.72.107.105`，然后开 <http://127.0.0.1:8081/>。
- **主域还没备案**：`http://youranfeng.cn/` 会被京东云以「未备案」拦截（403），所以演示地址走 `demo` 子域；备案下来后主域即可正常使用。
- **当前状态**：前端已接真实后端（`frontend/src/api/*.js` 里的 mock 分支已下线）。已开放的接口：`catalog` / `auth` / `me` / `teaching`（助教答疑）/ `analytics`（学情）/ `sales` / `admin`；`practice` 出题接口需要登录令牌。**演示账号**：学员 `13800000000` / `stu123`（学情看板已灌入演示数据），管理端账号用 `python -m scripts.admin_user <用户名> --role admin` 创建（见 `docs/部署手册.md` §4.3）。
- **怎么更新**：合并 PR 到 `main` 后 GitHub Actions 自动跑 CI 并部署到服务器（代码走 git bundle、前端产物走 scp、`docker compose up -d --build` + 重建 nginx 容器 + 健康检查）。细节见 `docs/部署手册.md` §8。

---

## 提交前必跑

```bash
lint-imports                        # 5 条依赖契约
pytest                              # 测试 + 覆盖率门槛 80%
npm --prefix frontend run build     # 前端构建
```

CI 在每个 PR 上跑同样三条。

---

## 模块负责人

> 组长请在 Day 1 会后把组员的 GitHub 账号填进本表（`/open-pr` 等协作技能靠它自动填审查人）。

| 模块 | 目录 | 负责人 | GitHub 账号 |
|---|---|---|---|
| 公共基础设施 / 集成 / 部署 | `shared/`、`api/`、`frontend/src/api/http.js` | 组长（雨果） | Iphsiibl |
| 自主练习 + 出题 + 批改 | `contexts/self_practice/`、`exam_paper_generation/`、`exam_grading/` | 组员 1 | Lkm323 |
| 智能营销 | `contexts/sales_assistant/` | 组员 2 | Li-zero123 |
| 智能助教 | `contexts/teaching_assistant/` | 组员 3 | 7SHI7 |
| 学情分析 | `contexts/learning_analytics/` | 组员 4 | Melo-ops-7 |
| 后台管理（弹性，默认不做） | `contexts/admin_console/` | 组长 / 自愿者 | — |

---

## 协作规矩（详见 `docs/仓库使用技巧/`）

1. 不在 `main` 上直接改代码、不直接 push。
2. 只改自己负责的目录；改 `shared/`、`api/`、`docs/`、根 README 先在群里说。
3. 分支名 `feat/<领域>-<做了什么>`；提交说明 `feat(领域): 做了什么`（类型只用 `feat` / `fix` / `docs`）。
4. 一个 Issue 一个分支一个 PR，PR 说明写 `Closes #编号`，审查人填组长。
5. 不提交密钥、`.env`、依赖目录。
6. 改端口契约 / API 契约 / 数据模型必须先找组长。
