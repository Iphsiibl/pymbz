# 码帮智 · 编程教育与智能助教平台

码帮智把选课咨询、课时学习、课件答疑、练习考试和学情分析放在同一个学习流程中。学员按单门课程选购，教师在管理端查阅课件和维护题目，销售人员在管理端跟进咨询。

[在线演示](https://demo.youranfeng.cn/) · [接口文档](https://demo.youranfeng.cn/docs) · [健康检查](https://demo.youranfeng.cn/api/v1/health) · [决策记录](docs/决策记录.md) · [部署手册](docs/部署手册.md)

> [!IMPORTANT]
> 当前版本用于开发、联调和演示。购课会在数据库中写入该学员的课程权限，退课会停用权限并保留学习和练习记录。**尚未接入支付，购课不会扣款或生成支付订单。** 学习页提供课时摘要、阅读位置与笔记，后两项保存在当前浏览器，尚未接入视频播放。

## 快速开始

准备 Python 3.11+、Node.js 22 和 npm。以下命令适用于 Windows 上的 PowerShell，两个终端均从仓库根目录启动。首次体验使用本地 SQLite，无需 Docker 或模型密钥。

### 1. 启动后端

在全新开发库执行以下命令。显式指定 SQLite 可以避免已有的 MySQL 配置将演示数据写到其他环境。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

$env:DATABASE_URL = "sqlite:///./data/mbz.db"
$env:LLM_PROVIDER = "fake"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m scripts.seed
.\.venv\Scripts\uvicorn.exe api.main:app --reload
```

打开 [本地健康检查](http://127.0.0.1:8000/api/v1/health)，确认 `code` 为 `0`、`data.status` 为 `up`。在 [本地 Swagger UI](http://127.0.0.1:8000/docs) 可以查看接口和请求参数。

已有数据库请先备份，用 `.\.venv\Scripts\alembic.exe current` 核对版本。旧版种子脚本创建的库可能已有表却没有版本记录，需比对 [迁移历史](alembic/versions/) 后登记实际对应的版本，再升级。直接标为 `head` 会跳过缺失的迁移。

### 2. 启动前端

另开一个终端执行以下命令。Vite 默认将 `/api` 转发至 `127.0.0.1:8000`。

```powershell
npm --prefix frontend ci
npm --prefix frontend run dev
```

打开 [本地首页](http://localhost:5173/)，端口被占用时以 Vite 输出为准。

### 3. 走一遍学员流程

1. 在 [课程中心](http://localhost:5173/courses) 按方向或关键词查课，进入课程详情。右下角的选课助手提供咨询和留资入口。
2. 在 [登录页](http://localhost:5173/login) 选择 **使用演示账号体验**，或在 [注册页](http://localhost:5173/register) 创建独立学员账号。
3. 在课程详情页购课，进入 [我的课程](http://localhost:5173/my-courses) 查看已购课程，选择课时并记录笔记。演示学员 `stu_1001` 已预置隐藏课程「机器学习入门」，新注册学员需自行选课。
4. 从 [自主练习](http://localhost:5173/practice) 选择已购课程和合计 45–120 分钟的知识点，或进入 [章节考试](http://localhost:5173/exam)。出题、批改和 [助教答疑](http://localhost:5173/teaching) 的模型配置见下文。
5. 在 [个人中心](http://localhost:5173/profile) 查看学习概况，在 [学情看板](http://localhost:5173/analytics) 查看正确率、掌握度趋势和薄弱章节。

## 课程与演示数据

以下命令使用当前终端的数据库配置。新开 PowerShell 窗口时需重新指定同一个 `DATABASE_URL`。全量种子和学情演示数据仅用于隔离的开发或演示库。

| 目标 | 在仓库根目录执行 | 数据范围 |
| --- | --- | --- |
| 初始化联调环境 | `.\.venv\Scripts\python.exe -m scripts.seed` | 32 门公开课程，另加 1 门隐藏课、3 个联调课时、演示学员及其隐藏课权限和进度 |
| 仅补齐目录与课件 | `.\.venv\Scripts\python.exe -m scripts.seed --materials-only` | 补缺失的课程、章节和课时，保留已有课件，不写学员、购课和进度 |
| 可选，填充学情看板 | `.\.venv\Scripts\python.exe -m scripts.seed_demo_analytics` | 全量初始化后使用。默认给 `stu_1001` 写入跨 5 门课的示例进度、试卷和作答，重跑会重建演示记录 |

公开目录使用 [上游快照](scripts/data/)。32 门课共配有 39 个样例课时，其中 Transformer 保留原有 8 节，其他 31 门课各有 1 节演示课件。**样例课时数与时长仅供出题联调**，完整课程规模以目录快照为准。

> [!TIP]
> 若要测试出题，建议先完成出题验证，再导入学情演示数据。脚本生成的当天试卷也参与限额统计，可能让演示账号直接遇到 `429`。可以用独立测试账号选课验证。

## 模型与课件检索

### 练习、考试和批改

`LLM_PROVIDER=fake` 适合验证页面、登录和接口流程。此模式的适配器默认返回空 JSON，未提供测试响应时无法生成有效试卷。要体验真实出题，请参考 [环境变量模板](.env.example)，在根目录的本地 `.env` 配置 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`，使用兼容 OpenAI 的服务。不要提交密钥。

在启动后端的终端按 Ctrl+C 停止服务，然后切换提供方并重启。PowerShell 中已设置的环境变量优先于 `.env`。

```powershell
$env:LLM_PROVIDER = "real"
.\.venv\Scripts\uvicorn.exe api.main:app --reload
```

自主练习按视频 ID 读取数据库中的 `video.content_md`，章节考试使用视频标题和摘要。后端按视频并行出题，单个视频失败时尝试从其他视频补题。未交卷的响应不返回参考答案或解析。

| 现象 | 排查方法 |
| --- | --- |
| 出题返回 `429` | 按北京时间自然日统计，每名学员每天可生成 2 份练习、1 份章节考试。生成有效试卷即计次，未交卷也计入 |
| 出题返回 `503`，提示未生成有效题目 | 检查运行进程的模型配置、服务超时和输出格式。未生成有效题目的空卷不入库、不扣次数 |
| 登录后访问受保护接口返回 `401` | 检查请求是否携带学员令牌。本地未设置 `AUTH_SECRET_KEY` 时，重启进程会使旧令牌失效 |

### 智能助教

助教通过课件向量索引检索依据。要在本地验证检索和原文查看，可在已导入课件的开发库上执行以下步骤。先停止后端，在同一终端执行，索引写入独立目录。这里将共享模型也切回 `fake`，测试真实出题时请恢复 `LLM_PROVIDER=real` 并重启。

```powershell
$env:LLM_PROVIDER = "fake"
$env:TA_LLM_PROVIDER = "fake"
$env:TA_EMBEDDING_BACKEND = "local"
$env:TA_MATERIAL_SOURCE = "db"
$env:TA_VECTOR_BACKEND = "json"
$env:TA_VECTOR_DIR = "data/ta-local"
.\.venv\Scripts\python.exe -m contexts.teaching_assistant.infrastructure.vector_store --source db --backend json
.\.venv\Scripts\python.exe -m scripts.export_materials --dry-run
.\.venv\Scripts\python.exe -m scripts.export_materials
.\.venv\Scripts\uvicorn.exe api.main:app --reload
```

仅安装基础依赖时，本地向量实现可回退到哈希特征，适合验证流程。导出会覆盖 `data/clean/` 下的同名 Markdown 文件，执行前请检查预览清单。更换课件、切分方式或向量模型后需重建索引并重启后端。云端 Qwen 配置及持久化见 [部署手册](docs/部署手册.md) 第 4.1 节。

## 管理端

[管理端](http://localhost:5173/admin) 使用独立的 `admin_user` 表和令牌。数据库迁移不创建默认管理账号。在已完成迁移的目标库中交互创建首个管理员，按提示输入两次密码。

```powershell
.\.venv\Scripts\python.exe -m scripts.admin_user operator --role admin
```

在 [管理端登录页](http://localhost:5173/admin/login) 输入 **`operator`** 和刚设置的密码。示例中的 `--role admin` 用于授予管理员权限。如果创建时将 `operator` 换成了其他用户名，请用实际指定的用户名登录。

| 角色 | 可用功能 |
| --- | --- |
| `admin` 管理员 | 课程、题目、销售线索、售前与教学会话抽检 |
| `teacher` 教师 | 只读查看课程、章节和课件，筛选题目并调整上下架状态 |
| `sales` 销售 | 查看脱敏线索、更新跟进状态和备注、查看售前会话 |

角色开通、账号停用及权限验证详见 [管理端说明](contexts/admin_console/README.md)。

## 架构与分工

后端采用 Python、FastAPI、SQLAlchemy、Alembic 和 LangGraph，按领域拆分为模块化单体。前端使用 Vue 3、Vite、Element Plus、Pinia、Vue Router、Axios 和 ECharts。

| 模块 | 代码入口 | 负责人 |
| --- | --- | --- |
| 公共设施、学员账号、课程与管理端 | [API](api/) · [共享层](shared/) · [平台](contexts/platform/) · [管理端](contexts/admin_console/) · [前端](frontend/src/) | 组长 Iphsiibl |
| 练习、考试与批改 | [练习流程](contexts/self_practice/) · [出题](contexts/exam_paper_generation/) · [批改](contexts/exam_grading/) | 组员 1 Lkm323 |
| 选课咨询与留资 | [销售助手](contexts/sales_assistant/) | 组员 2 Li-zero123 |
| 课件检索与答疑 | [智能助教](contexts/teaching_assistant/) | 组员 3 7SHI7 |
| 学习统计与分析 | [学情分析](contexts/learning_analytics/) | 组员 4 Melo-ops-7 |

业务领域遵循 `interface → application → domain ← infrastructure`。共享层不依赖业务领域或 API。出题与批改生产者不单独暴露 REST 接口，按 [冻结端口](contexts/self_practice/domain/ports.py) 接入练习流程。依赖边界由 [import-linter](.importlinter) 检查。

## 提交与部署

提交前在根目录运行以下检查。前端依赖已按快速开始中的 `npm ci` 安装。

```powershell
.\.venv\Scripts\lint-imports.exe --no-logo
.\.venv\Scripts\python.exe scripts/check_test_collection.py
.\.venv\Scripts\python.exe -m pytest
npm --prefix frontend test
npm --prefix frontend run build
```

[GitHub Actions](.github/workflows/ci.yml) 在 PR 和推送至 `main` 时检查 5 条依赖契约、测试收集、后端覆盖率（至少 80%）、前端测试和构建。仅在 `main` 检查通过且仓库变量 `DEPLOY_ENABLED=true` 时执行部署。

[Docker Compose](docker-compose.yml) 运行 MySQL 8、FastAPI 和 Nginx。Nginx 默认映射至宿主机 8081 端口。首次部署需单独初始化业务数据、助教索引、课件原文和管理账号。自动部署不会重建向量索引。

> [!WARNING]
> 对外正式开放前，需关闭演示账号入口及 `GET /api/v1/auth/demo-accounts` 接口，该接口会返回演示登录凭据。注册流程目前也未验证手机号归属。请勿将演示数据写入生产库，或在仓库中提交 `.env`、密钥及数据库文件。

### 团队协作

- 从最新 `main` 创建工作分支，通过 PR 合并，禁止直接推送 `main`。每个 Issue 对应一个分支和一个 PR。
- 提交格式使用 `feat(模块): 摘要`、`fix(模块): 摘要` 或 `docs(模块): 摘要`。PR 写明改动和验证结果，有对应 Issue 时填写 `Closes #编号`，由组长审核。
- 按 [分工说明](docs/分组说明/) 修改负责的目录。修改公共层前先在组内同步，涉及跨模块、冻结契约或表结构变更时先与组长确认。

[需求规格说明书](docs/需求说明书/码帮智%20·%20教育智能体平台需求规格说明书.md) · [决策记录（冲突时以此为准）](docs/决策记录.md) · [API 契约](docs/契约/API契约.md) · [端口契约](docs/契约/端口契约.md) · [数据模型](docs/契约/数据模型.md) · [协作指南](docs/仓库使用技巧/)
