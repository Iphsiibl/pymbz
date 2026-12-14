"""开发/联调用的种子数据（决策 P-10）。

用法（项目根目录）：

    python -m scripts.seed
    python -m scripts.seed --materials-only  # 只补缺失的目录课程、章节和课件

产出：
1. **联调课程** `course_001`（机器学习入门）：1 个章节、3 个视频（含 contentMd 与 summary）、
   1 名学生的视频完成记录。学情看板与自主练习的演示数据依赖它，
   但 `listed = False`——**它不出现在主页课程列表里**。
2. **主页课程**：上游课程系统**全部 4 页**去重后的 **32 门**课程（决策 D-14 档位 A：
   一次性导入快照，运行时只读本地库）。上游四页共 38 条记录，按课程 id 去重后
   32 门（JavaSE 六部分在第 1 / 2 / 3 页重复出现）。
   课程名 / 课时数 / 时长 / 简介**与快照逐字一致**，
   快照原文在 `scripts/data/upstream_courses_page1..4.json`，本脚本不改一个字。
   封面按课程名用 H3 生图模型生成后放在 `frontend/public/covers/upstream/`，
   这里只存相对路径。另加载 Transformer 原样例和 31 份演示课件。
3. **演示学员账号**（决策 D-19）：`student` 表里一行 `stu_1001`，
   登录手机号 `13800000000`、口令 `stu123`（库里存 bcrypt 哈希）。
4. **演示学员的购课记录**（决策 D-20）：`stu_1001` × `course_001` 一行有效购课。
   仅在全量模式下补缺，不重置已有账号或退课状态，不为公开课程添加购课记录。

全员联调都用这份数据，不要各自造数据。

注意：course_001 的 contentMd / summary 是**造出来的占位内容**（用 filler 拼到目标字数），
目的是让题量映射（FR-014 :428）与代码题判断（FR-015 :432）能被稳定触发；
真实课件内容由教研提供（需求书 §8.3.15 :469-474）。

老库注意：`course` 表新增过 `cover_url` / `lesson_num` / `duration_seconds` / `listed` 列，
老库先 `alembic stamp head` 再 `alembic upgrade head`（见 AGENTS.md）。
"""

# ruff: noqa: E402  # 必须先加载 .env，再初始化数据库模块
from __future__ import annotations

import argparse
import html as html_lib
import json
import re
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.orm import Session

load_dotenv()  # .env 中的 DATABASE_URL 需在 shared 导入前生效

from contexts.platform.infrastructure.demo_accounts import (
    DEMO_STUDENT_ID,
    DEMO_STUDENT_MOBILE,
    build_demo_student_row,
)
from scripts.course_materials import seed_course_materials
from shared.common.enums import PurchaseStatus
from shared.common.util.date_util import cn_now_naive, now_cn_naive
from shared.common.util.string_util import count_chars, has_long_code_block, mask_phone
from shared.infrastructure.db import SessionLocal, init_db
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    Student,
    StudentCoursePurchase,
    StudentVideoProgress,
    Video,
)

STUDENT_ID = "stu_1001"
COURSE_ID = "course_001"
CHAPTER_ID = "chap_001"

# ---------------------------------------------------------------- 上游课程快照

# 上游课程列表的四页原始返回（上游共 38 门 / 4 页）。
# 四页合计 38 条记录，**按课程 id 去重后 32 门**（JavaSE 六部分在第 1/2/3 页重复出现）。
UPSTREAM_SNAPSHOT_PATHS: tuple[Path, ...] = tuple(
    Path(__file__).parent / "data" / f"upstream_courses_page{page}.json" for page in (1, 2, 3, 4)
)

# 上游一级 / 二级分类 id → 分类名。
# 来源：上游 GET /eduservice/subject/getAllSubject 的实时返回
# （2026-12-11 拉取，与 data/mbz-edu-frontend/src/api/course.js 的 FALLBACK_SUBJECTS 一致）。
UPSTREAM_SUBJECT_NAMES: dict[str, str] = {
    "1934275035996008450": "人工智能",
    "2114657204919508994": "大模型应用开发岗",
    "2114657205011783682": "大模型算法开发岗",
    "2114657479080189954": "大模型公共知识",
    "1934275036142809090": "前端开发",
    "1934275036176363522": "JavaScript",
    "1934275036218306561": "jquery",
    "1934275036251860994": "后端开发",
    "1934275036285415426": "Java基础",
    "1934275036327358466": "JavaEE",
    "1934275036365107201": "框架技术",
    "1934275036407050241": "操作系统与架构设计",
    "1934275036448993282": "实战项目",
    "1934275036495130625": "数据库开发",
    "1934275036528685058": "数据库与JDBC",
}

# 两门课的二级分类 id **不在**上游分类树里，只能按内容推断：
# 1. 第十一模块 LangChain 与 Agent（1934275036071505921）→ 大模型应用开发岗
# 2. 每章作业详解（1514842693199998977）→ 作业讲解，配套 Java / 大模型课程
#    （同父分类下还有 Mybatis-plus、JavaEE 项目，均为后端 / Java 系课程）
# 上游补分类后应改这里。
UPSTREAM_SUBJECT_NAME_OVERRIDES: dict[str, str] = {
    "1934275036071505921": "大模型应用开发岗",
    "1514842693199998977": "作业讲解",
}

# 一级分类 id 不在上游树里的老分类（父分类 1514842693166444546）：
# 其下三门课（每章作业详解 / Mybatis-plus技术精讲 / JavaEE项目）都是 Java 后端系，
# 按内容归到「后端开发」。同样属**推断**。
UPSTREAM_SUBJECT_PARENT_NAME_OVERRIDES: dict[str, str] = {
    "1514842693166444546": "后端开发",
}

# 课程 id → 本地封面（按课程名用 H3 生成，与主页同一套配色）。
UPSTREAM_COVER_FILES: dict[str, str] = {
    "1947866074820304898": "/covers/upstream/c1-transformer.jpg",
    "2014626224582877186": "/covers/upstream/c2-compute.jpg",
    "2033791137406443522": "/covers/upstream/c3-knowledge-graph.jpg",
    "2047312790451048449": "/covers/upstream/c4-finetune.jpg",
    "2082005650240622594": "/covers/upstream/c5-engineering.jpg",
    "2033792899345473538": "/covers/upstream/c6-agent.jpg",
    "1473766052560158722": "/covers/upstream/c7-java-basics.jpg",
    "1473766052782456834": "/covers/upstream/c8-java-oop-prep.jpg",
    "1473766052836982786": "/covers/upstream/c9-java-oop-core.jpg",
    "1473766052883120130": "/covers/upstream/c10-java-collections.jpg",
    "1473766052925063170": "/covers/upstream/c11-java-patterns.jpg",
    "1473766052967006210": "/covers/upstream/c12-data-structures.jpg",
    "1592816960908980226": "/covers/upstream/c13-springboot.jpg",
    "1594643464903094273": "/covers/upstream/c14-git.jpg",
    "1599714081352347650": "/covers/upstream/c15-elasticsearch.jpg",
    "1623874467156619265": "/covers/upstream/c16-microservices.jpg",
    "1634784102478721025": "/covers/upstream/c17-ssm.jpg",
    "1653295704915972097": "/covers/upstream/c18-linux.jpg",
    "1928275357156421633": "/covers/upstream/c19-mysql.jpg",
    "1473767671121092610": "/covers/upstream/c20-redis.jpg",
    "1473767670588416001": "/covers/upstream/c21-jdbc.jpg",
    "1473767670710050817": "/covers/upstream/c22-js-frameworks.jpg",
    "1473767670965903362": "/covers/upstream/c23-property-system.jpg",
    "1473767671007846402": "/covers/upstream/c24-spring-security.jpg",
    "1473767671158841346": "/covers/upstream/c25-springcloud.jpg",
    "1486870786752380930": "/covers/upstream/c26-vue.jpg",
    "1486876139040800770": "/covers/upstream/c27-rabbitmq.jpg",
    "1486879150530101250": "/covers/upstream/c28-docker.jpg",
    "1507211985778499586": "/covers/upstream/c29-homework.jpg",
    "1516829606630928386": "/covers/upstream/c30-html-css.jpg",
    "1517831806391955457": "/covers/upstream/c31-js-jquery.jpg",
    "1528585827788623874": "/covers/upstream/c32-jsp-servlet.jpg",
}

# 早期为演示临时补的样例课程（course_002~009）：全量导入时下架，保留已有引用。
LEGACY_CATALOG_COURSE_IDS: tuple[str, ...] = tuple(f"course_{i:03d}" for i in range(2, 10))


def _plain_text(raw_html: str | None) -> str:
    """把上游 HTML 简介洗成纯文本：去标签、解实体（&nbsp; &ldquo; …）、压空白。"""
    if not raw_html:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = html_lib.unescape(text)
    text = text.replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def _subject_name(subject_id: str | None) -> str | None:
    if not subject_id:
        return None
    return UPSTREAM_SUBJECT_NAME_OVERRIDES.get(subject_id) or UPSTREAM_SUBJECT_NAMES.get(subject_id)


def _subject_parent_name(subject_id: str | None) -> str | None:
    """一级分类名。老分类树里有一级分类 id 也不在上游树中，按内容推断。"""
    if not subject_id:
        return None
    return UPSTREAM_SUBJECT_PARENT_NAME_OVERRIDES.get(subject_id) or UPSTREAM_SUBJECT_NAMES.get(
        subject_id
    )


def load_upstream_courses() -> list[dict[str, object]]:
    """读上游课程快照（四页），**按课程 id 去重**后转成本地 course 表需要的字段。

    上游四页合计 38 条记录，去重后 **32 门**：JavaSE 六部分在第 1 / 2 / 3 页各出现两次。
    去重按**首次出现**的顺序保留（先到先得），课程名、课时数、时长**原样取用**，一个字都不改。
    """
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for path in UPSTREAM_SNAPSHOT_PATHS:
        raw = json.loads(path.read_text(encoding="utf-8"))
        for item in raw["data"]["items"]:
            course_id = str(item["id"])
            if course_id in seen:
                continue
            seen.add(course_id)
            # 上游 duration 可能是 null（如 MYSQL技术）——如实存 None，不编造 0。
            duration = item.get("duration")
            rows.append(
                {
                    "course_id": course_id,
                    "title": str(item["title"]),
                    "description": _plain_text(item.get("description")),
                    "subject_level1": _subject_parent_name(item.get("subjectParentId")),
                    "subject_level2": _subject_name(item.get("subjectId")),
                    "cover_url": UPSTREAM_COVER_FILES.get(course_id),
                    "lesson_num": int(item["lessonNum"]),
                    "duration_seconds": int(duration) if duration is not None else None,
                    "listed": True,
                }
            )
    return rows


#: 三个演示课时的**真实讲解正文**（各讲各的，不互相复制）。
#:
#: 之前这里用 `_filler()` 把同一段 210 字重复到目标字数，
#: 结果一个视频只有 4 个知识点却换到 22 道题的配额，重复率必然 70%。
#: 现在按各自标题与摘要写独立内容，题量档位保持不变：
#: vid_01 ≈1800 字（12+4）、vid_02 ≈900 字（10+3）、vid_03 ≈4500 字（15+5）。
_LESSON_OVERVIEW = """\
## 什么是机器学习

机器学习是让程序从数据中自动学习规律的方法，而不是由人把规则一条条写死。
传统编程是「人写规则 → 程序执行」，机器学习则是「给数据和答案 → 程序自己学出规则」。
一个完整的机器学习任务通常包含三个要素：数据、模型与学习算法。
数据是经验来源，模型是要拟合的函数形式，学习算法负责在数据上不断调整模型参数，
让模型的输出尽可能接近真实答案。

## 监督学习

监督学习使用**带标签**的数据训练模型。每个训练样本都由特征和标签两部分组成，
特征是输入，标签是期望输出。模型的任务是学会从特征预测标签。

监督学习最常见的两类任务是分类与回归。
分类任务的标签是离散类别，例如判断一封邮件是垃圾邮件还是正常邮件、
判断一张图片里是猫还是狗。回归任务的标签是连续数值，
例如预测一套房子的成交价格、预测明天的气温。

常见监督学习算法包括线性回归、逻辑回归、决策树、随机森林、梯度提升树和支持向量机。
线性回归与逻辑回归模型简单、可解释性强，适合作为基线模型；
树模型能自动捕捉特征之间的非线性关系，在表格数据上往往表现更好。

## 无监督学习

无监督学习面对的是**没有标签**的数据，目标是发现数据内在的结构。
它不告诉模型正确答案是什么，而是让模型自己去找规律。

无监督学习最常见的两类任务是聚类与降维。
聚类把相似样本分到同一组，例如把客户按消费行为分成若干群体，
每组内部相似、组之间差异明显。降维把高维特征压缩到低维空间，
既方便可视化，也能缓解维度灾难。常见算法有 K 均值聚类、层次聚类与主成分分析。

## 半监督学习

现实中带标签的数据往往很贵，而无标签数据很容易大量获取。
半监督学习介于监督与无监督之间：同时利用少量带标签样本和大量无标签样本训练模型。
典型做法是先在大量无标签数据上学习通用表示，再用少量标签做微调。

## 数据集划分

拿到带标签数据后，通常要把它划分成训练集、验证集和测试集三部分。

训练集用来拟合模型参数，模型在训练集上反复学习。
验证集用来挑选超参数和做模型选择，例如决定树的深度、正则化强度、
学习率大小。它参与调优，但**不直接参与参数拟合**。
测试集只在最后评估一次，用来估计模型在未见数据上的泛化能力。
测试集一旦被反复用来调参，它就不再是「未见数据」，评估结果会偏乐观。

常见划分比例是 60% 训练、20% 验证、20% 测试，数据量大时验证集和测试集的比例可以更低。
划分时要注意保持类别分布一致，类别极度不平衡时还要用分层抽样。

## 泛化能力与数据泄漏

泛化能力指模型在**没见过的数据**上表现如何，这是机器学习真正关心指标。
训练集表现好不等于泛化好，训练集上表现很差说明模型根本没学会。

数据泄漏是评估阶段最常见的错误：把测试集的信息以任何形式带进了训练过程。
例如在划分数据集之前先做了特征归一化，测试集的均值和方差就泄漏给了训练过程；
又例如用未来信息预测过去。数据泄漏会让离线评估结果虚高，上线后才发现模型不灵。

## 机器学习项目的典型流程

一个完整项目通常按以下顺序推进。

第一步是明确问题与评估标准：先想清楚要预测什么、预测错了代价多大、
用什么指标衡量好坏。指标定错，后面所有优化都是白费。

第二步是收集与清洗数据：处理缺失值、重复值、异常值，统一字段口径。
这一步往往最耗时，也最影响最终效果。

第三步是特征工程：把原始数据变成模型能用的特征，例如把日期拆成年月日、
把类别转成数值、对数值做归一化。特征质量往往比算法选择更重要。

第四步是划分数据集并训练模型：先用一个简单模型做基线，再逐步尝试更复杂的模型。

第五步是评估与调优：在验证集上比较不同模型和超参数，选出最优组合。

第六步是上线与监控：把模型部署到生产环境，持续监控线上表现。
线上数据分布会随时间变化，需要定期重新评估，必要时重新训练。
"""

_LESSON_OVERFIT = """\
## 过拟合

过拟合指模型在训练集上表现很好、在测试集上表现很差。
模型把训练集里的噪声和偶然规律也当成了普遍规律，记住了答案而没有学会方法。
典型表现是训练损失持续下降、验证损失先降后升。

过拟合常见原因有三个：模型容量过大、训练数据不足、训练轮数过多。
模型容量过大时，模型有足够自由度去硬记每一个训练样本；
训练数据不足时，样本无法代表真实分布，模型学到的规律以偏概全；
训练轮数过多时，模型在训练集上继续优化只会越来越贴合噪声。

## 欠拟合

欠拟合指模型连训练集都拟合不好，是过拟合的反面。
典型表现是训练损失和验证损失都很高，且两者差距不大。

欠拟合常见原因是模型容量过小、特征表达能力不足、训练不充分。
模型太简单时，无论怎么训练都无法捕捉数据中的复杂关系；
特征太少或特征质量太差时，模型缺少判断依据；训练轮数太少或学习率太小，模型还没学会就停了。

## 用学习曲线判别

学习曲线把训练集和验证集上的损失随训练轮数画出来，是判别过拟合与欠拟合的常用工具。
两条曲线都很高且贴近，说明欠拟合；
训练曲线很低、验证曲线明显更高并开始上升，说明过拟合；
两条曲线都低且贴近，说明拟合良好。

## 正则化

正则化在损失函数里加一项惩罚，限制模型参数的大小，是缓解过拟合的主要手段。

L1 正则化惩罚参数绝对值之和，会把不重要的特征权重压到零，因此具有特征选择效果，
得到的模型更稀疏。L2 正则化惩罚参数平方和，让权重整体变小但不会变成零，
是更常用的默认选择。正则化强度由超参数控制，强度越大模型越简单。

## 交叉验证

交叉验证把训练数据分成若干份，轮流用其中一份做验证、其余做训练，
最后把多轮结果平均。它让每一份数据都参与验证，评估结果更稳定，
在数据量不大时尤其有用。常见做法是五折或十折交叉验证。

## 早停

早停在训练过程中监控验证集表现，当验证损失连续若干轮不再下降时停止训练，
并回滚到表现最好的那一轮参数。早停相当于自动决定训练轮数，
既省时间又能避免训练过久导致的过拟合。

## 数据增强

数据增强通过对训练样本做不改变标签的变换来扩充数据，例如对图片做旋转、翻转、
裁剪、亮度调整。增强后的样本让模型看到更多变化，减少对特定样本的过拟合。
数据增强在图像任务中效果明显，在表格数据上则常用特征扰动或合成少数类样本。
"""

_LESSON_METRICS = """\
## 混淆矩阵

分类模型在二分类任务上的预测结果可以归成四类，组成混淆矩阵。

真正例 TP：实际为正、预测为正，模型判断正确。
假正例 FP：实际为负、预测为正，模型把负样本误判成正样本，也叫误报。
真反例 TN：实际为负、预测为负，模型判断正确。
假反例 FN：实际为正、预测为负，模型漏掉了正样本，也叫漏报。

混淆矩阵的四个格子是所有分类指标的计算基础。
真正例加假反例等于正样本总数，真正例加假正例等于模型预测为正的总数。

## 准确率

准确率是预测正确的样本占全部样本的比例，等于真正例加真反例除以总数。
它是最直观的指标，但在类别不平衡时具有误导性。

假设正样本只占全部样本的百分之一，模型什么都不学、直接把所有样本都判成负样本，
准确率就能达到百分之九十九，但这个模型一个正样本都找不出来，实际毫无价值。
因此在类别不平衡的场景下，不能只看准确率。

## 精确率

精确率衡量「模型说对的那些里面，有多少是真的对」，等于真正例除以真正例加假正例。
它关注的是误报代价：精确率低说明模型报了很多假警报。

垃圾邮件识别是典型的精确率敏感场景。把正常邮件误判成垃圾邮件，用户会漏掉重要信息，
代价很高，此时应优先保证精确率。

## 召回率

召回率衡量「真实的正样本里，有多少被模型找出来了」，等于真正例除以真正例加假反例。
它关注的是漏报代价：召回率低说明模型漏掉了大量正样本。

疾病筛查是典型的召回率敏感场景。漏掉一个真病人可能延误治疗，代价远高于把健康人
误判为疑似后复查一次，此时应优先保证召回率。

## 精确率与召回率的权衡

精确率和召回率通常此消彼长。模型判断正样本的门槛提高，只有很有把握才报正，
误报减少、精确率上升，但漏报增加、召回率下降；门槛放低，报正变得宽松，
召回率上升、精确率下降。

这个门槛就是分类阈值。默认阈值通常是零点五，但可以根据业务代价调整。
需要综合考虑两者时，可以画精确率-召回率曲线，观察不同阈值下的组合。

## F1 分数

F1 分数是精确率与召回率的调和平均数，等于两者乘积的两倍除以两者之和。
它同时兼顾误报和漏报，在两者都重要时作为单一指标使用。

调和平均的特点是更偏向较小的那个值：只要精确率或召回率有一个很低，F1 就会被拉低，
不会出现「一个很高、一个很低但 F1 还不错」的情况。

## ROC 曲线与 AUC

ROC 曲线以假正例率为横轴、真正例率为纵轴，描绘不同阈值下两者的变化。
真正例率就是召回率，假正例率等于假正例除以假正例加真反例，
表示负样本被误判为正的比例。

AUC 是 ROC 曲线下的面积，取值在零点五到一之间。
零点五相当于随机猜测，一表示完美分类。AUC 的好处是不依赖具体阈值，
并且对类别比例变化不敏感，适合在正负样本比例差异较大时比较模型。

AUC 也有局限：在正样本极其稀少时，ROC 曲线可能看起来很好，
因为假正例率的分母是庞大的负样本数，少量误报不会让曲线明显变差。

## PR 曲线与 PR-AUC

PR 曲线以召回率为横轴、精确率为纵轴。PR-AUC 是其下面积。
当正样本非常稀少时，PR 曲线比 ROC 曲线更能反映模型在正样本上的表现差异，
因为精确率的分母是预测为正的总数，对误报非常敏感。

## 类别不平衡时的指标选择

类别不平衡时应避免单独使用准确率，可按以下思路选择：

关注漏报代价时看召回率；关注误报代价时看精确率；两者都要兼顾时看 F1。
需要跨阈值比较模型整体排序能力时看 ROC-AUC 或 PR-AUC。
正样本极稀少时优先看 PR-AUC。

同时要注意指标必须与业务代价对齐。不同业务对误报和漏报的容忍度不同，
没有放之四海而皆准的指标，选择标准应当来自业务而不是习惯。

## 回归任务的评估指标

回归任务预测连续数值，常用指标与分类不同。

均方误差 MSE 是预测值与真实值差的平方的均值，对大误差惩罚更重。
均方根误差 RMSE 是 MSE 开平方，量纲与原数据一致，更容易解释。
平均绝对误差 MAE 是差的绝对值的均值，对异常值更稳健。
决定系数 R 平方衡量模型解释方差的比例，取值在零到一之间，
越接近一说明模型解释能力越强。

## 交叉验证在评估中的作用

单次划分验证集的结果受划分方式影响较大，尤其在数据量不大时。
用交叉验证把数据分成多份轮流验证并取平均，可以让评估结果更稳定，
也更能暴露模型在不同数据子集上的表现波动。

需要注意的是，交叉验证只用于模型选择与超参数调优。
最终报告的泛化能力仍应来自从未参与任何调优的测试集。

## 多分类任务的指标

二分类的指标可以直接推广到多分类，常见做法有三种平均方式。

宏平均先在每个类别上单独计算精确率、召回率或 F1，再对所有类别取算术平均。
它平等对待每个类别，稀有类别的表现会明显拉低总分，适合关注每个类别都不出错时使用。

微平均把所有类别的真正例、假正例、假反例先累加，再统一计算指标。
它按样本数加权，样本多的类别主导结果，适合关注整体表现时使用。

加权平均按每个类别的样本数加权再平均，介于宏平均与微平均之间。

三者差异在类别不平衡时最明显：宏平均对稀有类别敏感，
微平均则容易被多数类别掩盖问题。选择哪种取决于业务是否关心稀有类别。

## 阈值选择与业务代价

分类模型输出的是概率，最终判成哪一类要靠阈值。
默认阈值零点五隐含了一个假设：误报和漏报代价相同。
现实中这个假设很少成立，因此阈值应当按业务代价来定。

做法是先画出精确率-召回率曲线或 ROC 曲线，再根据业务能接受的误报率
或漏报率反查对应的阈值。例如风控场景要求漏报率低于百分之一，
就在曲线上找到满足该约束且精确率最高的点。

阈值一旦调整，精确率、召回率、F1 都会随之改变。
因此汇报指标时必须同时说明所用的阈值，否则数字无法复现、也无法比较。

## 评估中的常见错误

第一，只看单一指标。准确率在类别不平衡时失效，只看它会得出完全错误的结论。

第二，用测试集调参。测试集一旦参与模型选择，评估结果就偏乐观，
应当严格区分验证集与测试集的用途。

第三，在划分之前做预处理。归一化、缺失值填充等操作如果先于划分执行，
测试集的统计信息会泄漏给训练过程，应当在划分之后、仅用训练集拟合预处理参数。

第四，忽略评估结果的波动。单次评估结果受数据划分影响，
应当报告交叉验证的均值与标准差，或给出置信区间。

第五，指标与业务目标脱节。模型指标提升不等于业务收益提升，
应当同时跟踪线上业务指标，确认技术优化真正带来了价值。

## 线上与线下指标不一致

模型上线后，常出现线上指标明显低于离线评估的情况，常见原因有四个。

一是数据分布漂移：线上数据的分布随时间变化，训练时的分布不再代表当前情况。
二是特征口径不一致：离线用的特征与线上实时计算的特征有差异，
例如离线用了未来才产生的信息，或线上缺失值处理方式不同。
三是样本选择偏差：离线评估用的测试集与线上真实流量不同，
例如训练时只保留了有完整标签的样本，而线上大量样本没有标签。
四是标签延迟：线上标签要等很久才回来，短期评估用的标签不完整。

排查时应当先对齐特征口径，再检查分布是否漂移，最后才怀疑模型本身。

## 样本量对指标的影响

指标本身也是估计值，样本量越少，指标越不稳定。
在只有几十个正样本的测试集上，召回率百分之八十和百分之八十五的差别可能只是抽样噪声，
不代表模型真的有差异。

判断两个模型的指标差异是否显著，常用做法是交叉验证后比较均值与标准差，
或用自助法重采样多次计算指标，看差异是否稳定存在。
样本量很小时，与其追求小数点后的位数，不如扩大测试集或用交叉验证。

## 指标与模型选择的关系

指标决定模型选择的方向。选错指标，就会在错误的方向上优化。

以精确率为唯一指标时，模型会倾向于只报最有把握的正样本，漏报大量正样本；
以召回率为唯一指标时，模型会倾向于宽松报正，误报大量负样本。
两者都要时用 F1，需要跨阈值比较整体能力时用 AUC。

另外要注意，指标提升的幅度要结合业务量级看。
精确率从百分之九十提升到百分之九十一，在每天十万次调用、误报代价很高的场景下，
意味着每天少一千次误报，价值明显；但在每天只有几十次调用的场景下，可能并不重要。

## 评估报告应当包含什么

一份完整的评估报告至少应包含以下内容。

数据情况：测试集的样本量、正负样本比例、划分方式、是否分层抽样。
指标数值：主要指标及其阈值，必要时附精确率-召回率曲线或 ROC 曲线。
对比基线：与简单基线模型或上一版模型的对比，说明提升幅度。
稳定性：交叉验证的均值与标准差，或指标的信区间。
已知局限：模型在哪些子群体上表现较差，是否存在明显偏差。

只给一个孤立的指标数字，读者无法判断这个数字是否可信、是否稳定、是否值得上线。

## 不同任务类型的指标对照

不同任务类型关注的指标不同，不能混用。

二分类关注精确率、召回率、F1、ROC-AUC、PR-AUC，核心是误报与漏报的权衡。
多分类关注宏平均、微平均、加权平均下的精确率与召回率，核心是稀有类别是否被照顾到。
回归关注 MSE、RMSE、MAE、R 平方，核心是大误差是否需要重点惩罚。
排序与推荐关注精确率在固定召回率下的取值、平均精确率均值，
核心是前若干个结果里有多少是用户真正想要的。

选指标前先确认任务类型，再确认业务代价，最后才看哪个指标数字更好看。

## 指标随阈值变化的可视化

单看某个阈值下的指标数值容易误判，画出曲线能看得更全面。

精确率-召回率曲线展示不同阈值下两者的组合。曲线越靠近右上角越好。
如果两条曲线交叉，说明两个模型在不同阈值下各有优势，
此时应当根据业务能接受的误报或漏报水平来选，而不是只看某个点的数值。

ROC 曲线展示不同阈值下真正例率与假正例率的组合。
曲线越靠近左上角越好，对角线代表随机猜测。

校准曲线用于检查模型输出的概率是否可信：
如果模型说百分之八十把握，实际正确率也接近百分之八十，说明概率是校准的。
很多模型输出概率偏高或偏低，直接按零点五做阈值并不合理，
此时应当先做概率校准，再重新选择阈值。

## 小结

指标选择没有标准答案，取决于任务类型与业务代价。
类别不平衡时不要只看准确率；关注漏报看召回率，关注误报看精确率，
两者兼顾看 F1，跨阈值比较看 AUC；正样本极稀少时优先看 PR-AUC。

评估时必须严格区分验证集与测试集，划分之后再做预处理，
并报告指标的稳定性而不只是单点数值。
上线后还要持续监控，防止数据分布漂移让离线指标失去意义。
"""

__all__ = ["_LESSON_OVERVIEW", "_LESSON_OVERFIT", "_LESSON_METRICS"]


def _code_block() -> str:
    """一段有真实教学意义、可挖空的代码（不要为凑行数堆砌 `step_i = ...`）。

    之前这里用 `step_0 = value * 0 … step_17 = value * 17` 凑满 15 行，
    结果 LLM 直接照抄出题，挖空挖到第一行，题目变成"乘以 17 却答 value * 0"。
    """
    return (
        "```python\n"
        "def normalize_scores(raw_scores):\n"
        "    \"\"\"把分数归一化到 0-1 区间。\"\"\"\n"
        "    if not raw_scores:\n"
        "        return []\n"
        "    highest = max(raw_scores)\n"
        "    lowest = min(raw_scores)\n"
        "    span = highest - lowest\n"
        "    if span == 0:\n"
        "        return [0.0 for _ in raw_scores]\n"
        "    normalized = []\n"
        "    for score in raw_scores:\n"
        "        offset = score - lowest\n"
        "        ratio = offset / span\n"
        "        piece = round(ratio, 4)\n"
        "        normalized.append(piece)\n"
        "    return normalized\n"
        "```"
    )


def build_videos() -> list[Video]:
    return [
        Video(
            video_id="vid_01",
            chapter_id=CHAPTER_ID,
            course_id=COURSE_ID,
            title="1.1 机器学习概述与监督学习",
            duration_seconds=1500,  # 25 分钟
            mp4_url="https://example.com/videos/vid_01.mp4",
            sort_order=1,
            # 目标：1500–4000 字 → 12 不定项 + 4 论述；含 ≥15 行代码块 → 出 1 道代码填空
            content_md=f"# 机器学习概述\n\n{_LESSON_OVERVIEW}\n{_code_block()}\n",
            summary="监督学习与无监督学习的区别；训练集/验证集/测试集的划分原则。",
        ),
        Video(
            video_id="vid_02",
            chapter_id=CHAPTER_ID,
            course_id=COURSE_ID,
            title="1.2 过拟合与正则化",
            duration_seconds=1800,  # 30 分钟
            mp4_url="https://example.com/videos/vid_02.mp4",
            sort_order=2,
            # 目标：<1500 字 → 10 不定项 + 3 论述；无代码块 → 静默跳过代码填空
            content_md=f"# 过拟合与正则化\n\n{_LESSON_OVERFIT}\n",
            summary="过拟合与欠拟合的判别；L1/L2 正则化、交叉验证与早停的作用。",
        ),
        Video(
            video_id="vid_03",
            chapter_id=CHAPTER_ID,
            course_id=COURSE_ID,
            title="1.3 模型评估指标",
            duration_seconds=2100,  # 35 分钟
            mp4_url="https://example.com/videos/vid_03.mp4",
            sort_order=3,
            # 目标：>4000 字 → 15 不定项 + 5 论述
            content_md=f"# 模型评估指标\n\n{_LESSON_METRICS}\n",
            summary="准确率、精确率、召回率、F1 与 ROC-AUC 的适用场景；类别不平衡时的指标选择。",
        ),
    ]


def seed_upstream_courses(
    session: Session, *, missing_only: bool = False
) -> list[dict[str, object]]:
    """同步目录快照，保留已有章节、课件及其关联记录。"""
    rows = load_upstream_courses()
    if not missing_only:
        session.query(Course).filter(Course.course_id.in_(LEGACY_CATALOG_COURSE_IDS)).update(
            {Course.listed: False}
        )
    for row in rows:
        course = session.get(Course, row["course_id"])
        if course is None:
            session.add(Course(**row))
        elif not missing_only:
            for key, value in row.items():
                setattr(course, key, value)
    session.flush()
    return rows


def seed_demo_student(session: Session) -> None:
    """仅在首次导入时创建演示学员。保留已有密码、停用状态和个人资料。"""
    existing = session.query(Student).filter(Student.student_id == DEMO_STUDENT_ID).one_or_none()
    if existing is None:
        session.add(build_demo_student_row(now=cn_now_naive()))
    elif existing.mobile != DEMO_STUDENT_MOBILE:
        raise ValueError("演示学员编号已被其他账号占用，请改用 --materials-only")


def seed_demo_purchase(session: Session) -> None:
    """首次预置演示课；已退课的记录保留原状。"""
    row = (
        session.query(StudentCoursePurchase)
        .filter(
            StudentCoursePurchase.student_id == DEMO_STUDENT_ID,
            StudentCoursePurchase.course_id == COURSE_ID,
        )
        .one_or_none()
    )
    if row is None:
        session.add(
            StudentCoursePurchase(
                student_id=DEMO_STUDENT_ID,
                course_id=COURSE_ID,
                status=PurchaseStatus.ACTIVE,
                purchased_at=cn_now_naive(),
            )
        )


def seed(*, materials_only: bool = False) -> None:
    init_db()
    with SessionLocal() as session:
        upstream_rows = seed_upstream_courses(session, missing_only=materials_only)
        added = seed_course_materials(session, upstream_rows)
        if materials_only:
            session.commit()
            print(f"已检查 {len(upstream_rows)} 门目录课程，新增 {added} 节样例，已有课时保留。")
            return

        # 仅补缺少的演示数据。已有课件和其他学员的进度可能引用相同视频，不能先删后建。
        if session.get(Course, COURSE_ID) is None:
            session.add(
                Course(
                    course_id=COURSE_ID,
                    title="机器学习入门",
                    subject_level1="人工智能",
                    subject_level2="机器学习",
                    description="分组项目联调用示例课程",
                    cover_url="/covers/ai-ml.jpg",
                    listed=False,
                )
            )
            session.flush()

        chapter = session.get(Chapter, CHAPTER_ID)
        if chapter is None:
            session.add(
                Chapter(
                    chapter_id=CHAPTER_ID,
                    course_id=COURSE_ID,
                    document_id="doc_001",
                    title="第 1 章 机器学习基础",
                    content_md="# 第 1 章\n\n章节级课件内容（助教 RAG 数据源）。",
                    sort_order=1,
                )
            )
            session.flush()
        elif chapter.course_id != COURSE_ID:
            raise ValueError("演示章节已关联其他课程")

        videos = []
        for sample in build_videos():
            existing = session.get(Video, sample.video_id)
            if existing is None:
                session.add(sample)
                videos.append(sample)
            elif existing.course_id != COURSE_ID or existing.chapter_id != CHAPTER_ID:
                raise ValueError(f"演示课时 {sample.video_id} 已关联其他章节")
            else:
                # 刻意**不覆盖**已存在的课件：重复执行 seed 不能冲掉人工修订的正文
                # （`tests/test_course_materials.py` 有断言守护）。
                videos.append(existing)
        session.flush()

        now = now_cn_naive()
        for video in videos:
            progress = session.query(StudentVideoProgress).filter_by(
                student_id=STUDENT_ID, video_id=video.video_id
            ).one_or_none()
            if progress is None:
                session.add(
                    StudentVideoProgress(
                        student_id=STUDENT_ID,
                        video_id=video.video_id,
                        chapter_id=CHAPTER_ID,
                        completed_at=now,
                    )
                )
        print(f"新增目录课程样例 {added} 节")
        seed_demo_student(session)
        seed_demo_purchase(session)
        session.commit()

        print(f"已写入课程 {COURSE_ID} / 章节 {CHAPTER_ID} / 学生 {STUDENT_ID}（listed=False）")
        for video in videos:
            content = video.content_md or ""
            print(
                f"  {video.video_id} {video.title} | 时长 {video.duration_seconds // 60} 分钟"
                f" | 字数 {count_chars(content)} | 含长代码块 {has_long_code_block(content)}"
            )
        total_minutes = sum(v.duration_seconds for v in videos) // 60
        print(f"  三个视频合计 {total_minutes} 分钟（前端 45–120 分钟校验用）")
        print(f"  上游快照课程 {len(upstream_rows)} 门（四页去重后）")
        print(
            f"  演示学员 {DEMO_STUDENT_ID} | 登录手机号 {mask_phone(DEMO_STUDENT_MOBILE)}"
            "（口令在库里是 bcrypt 哈希；手机号对外展示一律脱敏）"
        )
        print(f"  已检查演示购课记录 {DEMO_STUDENT_ID} × {COURSE_ID}，保留已有状态")
        for row in upstream_rows:
            duration = row["duration_seconds"]
            duration_text = (
                f"{int(duration) // 60} 分钟" if duration is not None else "上游未提供时长"
            )
            print(
                f"    {row['course_id']} {row['title']} | {row['subject_level1']} / "
                f"{row['subject_level2']} | {row['lesson_num']} 课时"
                f" | {duration_text}"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本地联调种子数据")
    parser.add_argument(
        "--materials-only", action="store_true", help="只补目录与课件，不写账号、购课或进度"
    )
    seed(materials_only=parser.parse_args().materials_only)
