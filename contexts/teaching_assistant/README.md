# contexts/teaching_assistant · 智能助教

## 职责
已购课学员问学习问题，从课件 Markdown 中用**向量检索**找相关片段，讲解并**溯源到课件位置**；每轮问答落两条会话记录。需求依据 FR-008~FR-009、§7.3、§9.1.2；验收 ACC-005。

## 数据流（本次实现）
```
data/raw/*.pdf
  └─ pdf_to_markdown.py  →  data/clean/*.md  (+ _conversion_report.json)
        ├─ evaluate_chunking.py  →  4 种切块方案召回率对比  →  选 paragraph
        └─ TA_MATERIAL_SOURCE=file（默认）──┐
chapter/video.content_md ─ TA_MATERIAL_SOURCE=db ─┤
                                                  ├→ vector_store.rebuild()
                                                  │    → ~/.pymbz/vector_store（仓库外）
                                                  │      Chroma PersistentClient（默认，需 chromadb）
                                                  │      ↳ chromadb 未安装时回退 JSON index.json
                                                  │      （Embedding：Qwen 云端 / local 本地 BGE，缓存 data/_embedding_cache）
                                                  └→ POST /teaching/ask：检索 → 讲解 → 溯源 → 落库
```

> **三处口径偏差已修补（默认行为不变，验收开关可切）**：
> 1. **检索来源**：新增 `TA_MATERIAL_SOURCE=db`，从 `chapter.content_md`/`video.content_md` 切块建库（`chapterId`/`videoId` 精确取库内主键）；默认 `file` 仍走你要求的 PDF→md 链路。
> 2. **本地模型**：`TA_EMBEDDING_BACKEND=local` 现在是**真·本地中文语义模型**（fastembed + BGE-small-zh-v1.5，ONNX/CPU、不调任何 API），不再是纯哈希降级；首次加载会从镜像下载模型到 `data/_local_model`（gitignore）。hash 仅作零依赖兜底。
> 3. **向量库目录**：默认改为**仓库外** `~/.pymbz/vector_store`，首次 load 自动迁移旧目录 `data/vector_store`；`TA_VECTOR_DIR` 可覆盖。
>
> 默认仍是 `qwen` + `file`（上云口径）。切换 Embedding 后端后向量空间不同，**必须用同一后端重建向量库**。生成侧按 P-08 用 FakeLLM。

## 分层结构
| 层 | 文件 | 职责 |
|---|---|---|
| domain | `models.py` / `chunking.py` / `ports.py` / `rules.py` | 领域模型、4 种切块策略、端口、溯源与不编造规则。纯函数，无框架依赖 |
| application | `ask_service.py` | 答疑编排：检索 → 无依据分支 → 拼上下文 → 讲解 → 落两条记录 |
| infrastructure | `qwen_embedding.py` / `local_embedding.py` / `vector_store.py` / `chroma_vector_store.py` / `retrieval.py` / `explanation.py` / `repositories.py` | 云端 Embedding / 本地 CPU Embedding（TA-02）、Chroma 嵌入式向量库（JSON 兜底）、检索适配、讲解适配、会话仓储 |
| infrastructure(工具) | `pdf_to_markdown.py` / `evaluate_chunking.py` | PDF 转 MD、切块召回率评测（离线） |
| interface | `schemas.py` / `dependencies.py` / `routes.py` | camelCase schemas、依赖装配、`POST /teaching/ask` |

## 端口
- `EmbeddingPort`：两个实现，由 `TA_EMBEDDING_BACKEND` 选择
  - `QwenEmbedding`（默认）：OpenAI-compatible `/embeddings`，batch≤20 自动拆批，磁盘缓存
  - `LocalEmbedding`（`=local`）：本地中文 Embedding，CPU 推理，模型加载一次复用；自动探测 fastembed+BGE-small-zh（真语义模型，★首选）→ sentence-transformers → onnxruntime(需 model.onnx+vocab.txt) → 确定性哈希降级。满足 TA-02 原始标准
- `RetrievalPort`：`VectorRetrieval` → `build_vector_store()`
  - `auto`（默认）/`chroma`：`ChromaVectorStore`（TA-05 定稿，PersistentClient 余弦空间；`chromadb` 未安装时 auto 回退 JSON）
  - `json`：零依赖 `LocalVectorStore`（`index.json` 持久化，余弦 top-k，`min_score` 过滤）
  - 切后端/切 Embedding 后必须重建向量库，否则向量空间不一致
- `ExplanationPort`：`LLMExplanation`（FakeLLM，异常重试一次→降级）
- `ConversationRepositoryPort`：`SqlConversationRepository`（`conversation_message`，source=teaching）

## API 端点
统一前缀 `/api/v1`，统一响应包 `ok()`（`{code, message, data}`）。

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/teaching/ask` | 提问：检索 → 讲解 → 溯源 → 落两条会话记录；返回 `{answer, hasEvidence, sources}` |
| GET | `/teaching/conversations?studentId={id}` | 学员的历史会话列表 |
| GET | `/teaching/conversations/{conversationId}/messages` | 会话全部消息（按时间正序，assistant 消息含 sources） |
| GET | `/teaching/sources/{docId}/pdf?anchor={anchor}` | 内联打开原始课件 PDF；带 `anchor` 时 302 到 `#page=N` 证据页 |
| GET | `/teaching/sources/{docId}/markdown` | 返回该课件的 Markdown 全文 |

> 前端答疑页（`frontend/src/views/chat/teaching.vue`）复用公共 `ChatPanel`，来源可点击查看摘录/位置，双击或点“跳到 PDF 证据页”打开对应文献页码。

> **溯源真实性自检（TA-10/自检清单第 4 项）**：`document_store.locate_in_content_md(doc_id, anchor)` 校验每个 source 的 anchor 能在课件 content_md（`data/clean/<doc_id>.md`，PDF 转出的真实课件文本）中定位，忽略标题符/章节编号/空白；`test_all_persisted_sources_anchor_locates_in_content_md` 对真实落库 sources 逐条断言（无课件/无库时优雅跳过），证明溯源来自课件原文、非模型编造。

## 配置（.env，已 gitignore）
```
EMBEDDING_BASE_URL / EMBEDDING_API_KEY / EMBEDDING_MODEL  # 云端 Embedding 三行配置（D-15 二次修订主命名，供应商无关）
# 兼容别名：QWEN_BASE_URL / QWEN_API_KEY / QWEN_EMBEDDING_MODEL（存量 .env 无需改名；EMBEDDING_* 优先）
TA_EMBEDDING_BACKEND=qwen        # qwen(默认,云端) | local(本地CPU模型,TA-02)
TA_LOCAL_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5  # local 本地模型名
TA_LOCAL_MODEL_DIR=data/_local_model  # local 模型缓存目录(gitignore)
TA_LOCAL_EMBEDDING_DIR=/path/to/onnx  # local 的 ONNX 模型目录(含 model.onnx + vocab.txt)
TA_LOCAL_EMBEDDING_DIM=1024      # local 哈希降级维度
TA_MATERIAL_SOURCE=file          # file(默认,PDF转md) | db(chapter/video.content_md)
TA_CLEAN_DIR=data/clean          # file 来源的 md 目录
TA_CHUNK_STRATEGY=paragraph      # 重建时的切块策略
TA_TOP_K=5              # 检索 top-k
TA_MIN_SCORE=0.50       # 相似度阈值（相关≥0.59 / 无关≤0.45，取0.50区分）
TA_EXCERPT_LIMIT=200    # 溯源摘录长度
TA_CHUNK_SIZE=500       # 切块字符数
TA_CHUNK_OVERLAP=80     # 切块重叠
TA_VECTOR_BACKEND=auto  # auto(默认,优先Chroma/缺依赖回退JSON) | chroma(强制,缺依赖报错) | json(零依赖兜底)
TA_CHROMA_COLLECTION=teaching_chunks  # Chroma collection 名
TA_VECTOR_DIR=~/.pymbz/vector_store  # 向量库目录(仓库外,可覆盖;旧 data/vector_store 自动迁移)
```

> 国内下载本地模型若超时，先设 `HF_ENDPOINT=https://hf-mirror.com`；模型下载一次后离线可用。

## 关键命令
```bash
# 1) PDF 转 MD（raw -> clean）
.venv/Scripts/python.exe -m contexts.teaching_assistant.infrastructure.pdf_to_markdown

# 2) 切块召回率评测（多方案对比）
.venv/Scripts/python.exe -m contexts.teaching_assistant.infrastructure.evaluate_chunking \
  --src data/clean --cache data/_embedding_cache --rounds 3 --queries-per-doc 3 --topk 1 3 5

# 3) 重建向量库（课件更新后全量重建；默认 auto 后端 + file 来源 + 仓库外目录）
.venv/Scripts/python.exe -m contexts.teaching_assistant.infrastructure.vector_store
#   可选参数：--backend chroma|json|auto  --source file|db  --md-dir DIR  --strategy paragraph  --persist-dir DIR

# 3b) 以 chapter/video.content_md 为来源重建（分工文档原始口径）
#     TA_MATERIAL_SOURCE=db .venv/Scripts/python.exe -c \
#       "from shared.infrastructure.db import SessionLocal; from contexts.teaching_assistant.infrastructure.vector_store import LocalVectorStore as S; S().rebuild(session=SessionLocal())"

# 3c) 用本地 BGE 模型重建（TA-02 验收口径；切换后端后必须重建）
#     HF_ENDPOINT=https://hf-mirror.com TA_EMBEDDING_BACKEND=local .venv/Scripts/python.exe -c \
#       "from contexts.teaching_assistant.infrastructure.vector_store import LocalVectorStore as S; from contexts.teaching_assistant.infrastructure.local_embedding import LocalEmbedding; S(embedder=LocalEmbedding()).rebuild()"

# 4) 测试（测试放在根 tests/ 下，pytest 的 testpaths 只收集那里）
.venv/Scripts/python.exe -m pytest tests/teaching_assistant -q
```

## 切块方案评测结论（见 data/chunking_eval_report.json）
两轮（不同种子/query 量）综合三指标平均召回率：`paragraph` 0.892 > `heading_fixed` 0.886 > `fixed_size` 0.872 > `by_heading` 0.828。选用 **paragraph**（语义段落切块），块小、召回高、溯源 anchor 准确。

## 依赖边界
只依赖 `shared.common` 与 `shared.infrastructure`；**不 import `sales_assistant`**（会话是共用表，非共用代码）。未改 `shared/`、`api/`、`docs/`、根 README、`ChatPanel.vue`、`requirements.txt`、`.gitignore`。
