# contexts/teaching_assistant · 智能助教

## 职责
已购课学员问学习问题，从课件 Markdown 中用**向量检索**找相关片段，讲解并**溯源到课件位置**；每轮问答落两条会话记录。需求依据 FR-008~FR-009、§7.3、§9.1.2；验收 ACC-005。

## 数据流（本次实现）
```
data/raw/*.pdf
  └─ pdf_to_markdown.py  →  data/clean/*.md  (+ _conversion_report.json)
        └─ evaluate_chunking.py  →  4 种切块方案召回率对比  →  选 paragraph
              └─ vector_store.rebuild_from_markdown  →  data/vector_store/index.json
                    （Qwen Embedding 云端向量化，缓存 data/_embedding_cache）
                          └─ POST /teaching/ask：检索 → 讲解 → 溯源 → 落库
```

> **Embedding 双后端**：默认走云端 Qwen API（项目上云口径）；设 `TA_EMBEDDING_BACKEND=local` 则走本地 CPU 模型适配器（满足 TA-02 原始验收标准）。切换后端会让向量空间不同，**必须用同一后端重建向量库**。生成侧按 P-08 用 FakeLLM。

## 分层结构
| 层 | 文件 | 职责 |
|---|---|---|
| domain | `models.py` / `chunking.py` / `ports.py` / `rules.py` | 领域模型、4 种切块策略、端口、溯源与不编造规则。纯函数，无框架依赖 |
| application | `ask_service.py` | 答疑编排：检索 → 无依据分支 → 拼上下文 → 讲解 → 落两条记录 |
| infrastructure | `qwen_embedding.py` / `local_embedding.py` / `vector_store.py` / `retrieval.py` / `explanation.py` / `repositories.py` | 云端 Embedding / 本地 CPU Embedding（TA-02）、本地嵌入式向量库、检索适配、讲解适配、会话仓储 |
| infrastructure(工具) | `pdf_to_markdown.py` / `evaluate_chunking.py` | PDF 转 MD、切块召回率评测（离线） |
| interface | `schemas.py` / `dependencies.py` / `routes.py` | camelCase schemas、依赖装配、`POST /teaching/ask` |

## 端口
- `EmbeddingPort`：两个实现，由 `TA_EMBEDDING_BACKEND` 选择
  - `QwenEmbedding`（默认）：OpenAI-compatible `/embeddings`，batch≤20 自动拆批，磁盘缓存
  - `LocalEmbedding`（`=local`）：本地中文 Embedding，CPU 推理，模型加载一次复用；自动探测 sentence-transformers → onnxruntime(需 model.onnx+vocab.txt) → 确定性哈希降级。满足 TA-02 原始标准
- `RetrievalPort`：`VectorRetrieval` → `LocalVectorStore`（JSON 持久化，余弦 top-k，`min_score` 过滤）
- `ExplanationPort`：`LLMExplanation`（FakeLLM，异常重试一次→降级）
- `ConversationRepositoryPort`：`SqlConversationRepository`（`conversation_message`，source=teaching）

## 配置（.env，已 gitignore）
```
QWEN_BASE_URL / QWEN_API_KEY / QWEN_EMBEDDING_MODEL   # 云端 Embedding（默认必填）
TA_EMBEDDING_BACKEND=qwen        # qwen(默认,云端) | local(本地CPU模型,TA-02)
TA_LOCAL_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5  # local 且装了 sentence-transformers 时生效
TA_LOCAL_EMBEDDING_DIR=/path/to/onnx  # local 的 ONNX 模型目录(含 model.onnx + vocab.txt)
TA_LOCAL_EMBEDDING_DIM=1024      # local 哈希降级维度
TA_TOP_K=5              # 检索 top-k
TA_MIN_SCORE=0.30       # 相似度阈值
TA_EXCERPT_LIMIT=200    # 溯源摘录长度
TA_CHUNK_SIZE=500       # 切块字符数
TA_CHUNK_OVERLAP=80     # 切块重叠
TA_VECTOR_DIR=data/vector_store  # 向量库目录（可配到仓库外）
```

## 关键命令
```bash
# 1) PDF 转 MD（raw -> clean）
.venv/Scripts/python.exe -m contexts.teaching_assistant.infrastructure.pdf_to_markdown

# 2) 切块召回率评测（多方案对比）
.venv/Scripts/python.exe -m contexts.teaching_assistant.infrastructure.evaluate_chunking \
  --src data/clean --cache data/_embedding_cache --rounds 3 --queries-per-doc 3 --topk 1 3 5

# 3) 重建向量库（课件更新后全量重建）
.venv/Scripts/python.exe -c "from contexts.teaching_assistant.infrastructure.vector_store import LocalVectorStore as S; S().rebuild_from_markdown('data/clean','paragraph')"

# 4) 测试
.venv/Scripts/python.exe -m pytest contexts/teaching_assistant/tests -q
```

## 切块方案评测结论（见 data/chunking_eval_report.json）
两轮（不同种子/query 量）综合三指标平均召回率：`paragraph` 0.892 > `heading_fixed` 0.886 > `fixed_size` 0.872 > `by_heading` 0.828。选用 **paragraph**（语义段落切块），块小、召回高、溯源 anchor 准确。

## 依赖边界
只依赖 `shared.common` 与 `shared.infrastructure`；**不 import `sales_assistant`**（会话是共用表，非共用代码）。未改 `shared/`、`api/`、`docs/`、根 README、`ChatPanel.vue`、`requirements.txt`、`.gitignore`。
