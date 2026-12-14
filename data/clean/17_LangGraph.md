# 17_LangGraph

# 为什么需要LangGraph?

和之前的LangChain 的前缀是一样的最开始一个个人项目, 后面这个作者成立一家公司运营,这家公司就是LangChain(公司的名字),LangGraph 也是这家公司的。

可以把LangGraph 理解为:专门用来管理AI Agent 工作流程的框架。

它主要解决一个问题:当AI 需要完成一件复杂的事情,需要经过多个步骤、调用多个工具、根据结果做不同判断时,如何让整个过程有序、可控地运行。

## 为什么需要LangGraph?

先看一个简单的例子。

假设你要开发一个AI 旅游助手,用户说:帮我规划一个去上海的三日游。

AI 需要完成以下工作:

理解用户的旅游需求。

查询上海的景点。

查询景点附近的酒店。

根据景点和酒店的位置规划路线。

如果预算超标,重新调整方案。

最后生成旅游攻略。

这不是简单地让大模型回答一个问题,而是一个包含多个步骤的工作流程。

如果只使用普通的大模型API,我们需要自己编写大量代码来控制:

下一步应该执行什么?

上一步执行结果如何传递给下一步?

如果某一步失败了怎么办?

如果需要重新执行某一步怎么办?

如果需要人工确认怎么办?

这些问题就是LangGraph 想要解决的。

# 1.2

LangGraph 是怎么解决的?

它把整个AI 工作流程抽象成三个核心概念:

1节点(Node)节点就是一个具体的任务。

例如:

查询景点

查询酒店

规划路线

生成攻略每个节点可以调用大模型,也可以执行Python 代码或调用外部工具。

2边(Edge)边就是节点之间的连接,决定任务执行的先后顺序。

例如:查询景点→查询酒店→规划路线→生成攻略。

还可以设置条件:如果预算超标,就返回重新规划;如果预算合理,就继续生成攻略。

3状态(State)状态可以理解为整个工作流程共享的记事本,本质就是每个环节产生的数据例如:

用户的旅游需求:用户的输入数据

查询到的景点

酒店信息

当前预算

已完成的任务每个节点都可以读取状态,也可以更新状态,让后续节点使用。

# 1.3

LangGraph 和普通Agent 有什么区别?

可以这样理解:

普通AgentLangGraph让AI 自主决定下一步做什么可以明确设计执行流程简单任务比较方便复杂任务更容易管理流程控制相对有限支持条件分支、循环状态管理需要自己处理提供统一的状态管理机制复杂流程不容易控制支持暂停、恢复和人工介入注意:LangGraph 并不是用来替代大模型的,它也不是一个大模型。它是帮助我们组织和管理Agent 工作流程的工具。

# 1.4

# 最后用一句话总结

大模型负责思考和决策,工具负责执行具体任务,而LangGraph 负责组织、协调和管理整个执行过程。

如果把开发一个AI Agent 比作管理一个团队:

大模型:团队里的聪明员工。

工具:员工可以使用的各种工具。

LangGraph:团队的工作流程和任务调度系统。

所以,当你开发的Agent 只是简单地问答、调用一两个工具时,不一定需要LangGraph。

但当Agent 开始涉及多步骤任务、复杂判断、循环执行、长期状态管理和人工审批时,LangGraph 就会非常有价值。

一句话理解:LangGraph 帮助我们把复杂的AI 任务组织成一个可执行、可控制的工作流。

## 为什么不直接使用Python 基础的语法完成呢?

Python 本身完全可以实现复杂流程。

RAG 流程:检索(知识图谱/向量库/myql)--->增强生成(调用大模型)---->给到用户例如:

question_type = classify(question)if question_type == "knowledge":

context = retrieve(question)else:

context = query_database(question)while not is_good_enough(context):

question = rewrite(question)context = retrieve(question)answer = generate(context)这段代码本身并没有问题。但随着项目变复杂,我们还需要考虑:

### 如何统一管理不同步骤之间的数据?

例如,第一步识别出用户要查询考试时间,第二步查询数据库,第三步生成回答。

每个步骤都需要用到前面步骤产生的数据。普通Python 可能需要不断传递参数:

question_type = classify(question)data = query_database(question, question_type)result = check_data(data, question)answer = generate_answer(question, data, result)步骤变多以后,参数可能越来越多,难以管理,容易传递错误,所以要花时间去检测,但是如果每个函数传递的参数统一那就可以避免这种问题的出现了,此时LangGraph 就提供了一个状态管理机制来解决这个问题。

LangGraph 可以通过一个共享的State(状态)保存流程中需要的数据:

state = {每个节点(暂时理解为函数)都可以读取状态中的数据,并更新自己负责的字段。可以把State 理解为:整个工作流程共享的一份数据记录。

1.5.2 如何追踪每个节点的执行情况?(了解)假设用户发现答案不对,你需要排查问题出在哪里。是问题分类错了?数据库没查到数据?还是最后生成的回答有误?

如果整个流程只是一大段代码,排查起来可能比较困难。使用LangGraph,可以将每个处理步骤组织成独立的节点,并结合运行日志、追踪工具(langsmith)等观察:

- 哪个节点执行了?
- 节点输入和输出是什么?
- 哪个步骤报错了?
- 为什么流程走到了这个分支?
简单说,就是让你更容易定位问题发生在哪一步。

注意:节点化本身不代表自动记录了所有细节,具体追踪能力取决于日志和监控配置。

# 理解LangGraph 的三个核心概念

# 面试:LangGraph

核心组件有那三个?

## LangGraph 的基本组成

LangGraph 的核心思想可以概括为:

State + Node(函数)+ Edge(边)= 可执行的工作流图State:流程中需要传递的数据。

Node:负责完成具体任务的节点。

Edge:决定节点之间的执行关系。

例如:

# State

用户问题→[分类节点]

# 条件边判断

# ↙

# ↘

# ↘

# ↙

图不仅描述有哪些任务,还描述任务之间的关系。

## 案例需求

我们要实现一个简化的AI 学习助手。

系统需要:

- 接收用户问题。
- 判断问题类型。
- 知识问题进入知识检索节点。
- 教务问题进入数据库查询节点。
- 检查查询结果是否需要优化。
- 不满足要求时改写问题并重试。
- 满足要求后生成答案。
为了让示例能够独立运行,我们使用模拟数据和确定性的质量判断逻辑。后续可以将模拟节点替换成真实的大模型、向量数据库和业务系统。

## 完整代码

安装依赖:

# pip install -U langgraph

# 第一次见到是内存记忆管理

完整代码:

from typing import TypedDictfrom langgraph.graph import StateGraph, START, ENDclass AgentState(TypedDict, total=False):

question: strquestion_type: strcontext: stranswer: strneed_optimize: boolretry_count: intdef classify_question(state: AgentState):

question = state["question"]if "课程" in question or "考试" in question:

return {"question_type": "academic"}return {"question_type": "knowledge"}def retrieve_knowledge(state: AgentState):

return {"context": "知识库:LangGraph 用图管理AI 任务流程。"}def query_database(state: AgentState):

return {"context": "教务系统:本课程考试时间为11 月15 日。"}def check_quality(state: AgentState):

retry_count = state.get("retry_count", 0)return {"need_optimize": retry_count < 1}def rewrite_question(state: AgentState):

retry_count = state.get("retry_count", 0)return {def generate_answer(state: AgentState):

return {"answer": f"根据查询结果:{state['context']}"}builder = StateGraph(AgentState)初始化状态图builder.add_node("classify", classify_question)builder.add_node("retrieve", retrieve_knowledge)builder.add_node("query_db", query_database)builder.add_node("check", check_quality)builder.add_node("rewrite", rewrite_question)builder.add_node("generate", generate_answer)要通过边来组织builder.add_edge(START, "classify")def route_by_type(state: AgentState):

if state["question_type"] == "knowledge":

return "go_retrieve"return "go_query_db"builder.add_conditional_edges(函数route_by_typeroute_by_type,)builder.add_edge("retrieve", "check")builder.add_edge("query_db", "check")def route_by_quality(state: AgentState):

if state["need_optimize"]:

return "go_rewrite"return "go_generate"builder.add_conditional_edges(route_by_quality,)builder.add_edge("rewrite", "classify")builder.add_edge("generate", END)graph = builder.compile()result = graph.invoke()print(result["answer"])print("重试次数:", result["retry_count"])根据代码画出上面的流程预期输出:

根据查询结果:教务系统,本课程考试时间为11 月15 日。

# 重试次数:1

注意:这里的检索、质量检查和答案生成均为教学模拟,并未真正连接数据库或调用大模型。

# 进一步理解LangGraph

3.1 LangGraph 能解决什么问题?(面试问题)

### 流程组织

将复杂任务拆分成明确的节点,避免所有逻辑集中在一个大函数中。

### 状态管理

通过统一的State 结构组织不同节点之间的数据传递。

### 条件路由

# 条件路由可以产生条件边

可以根据分类结果、业务规则或模型判断选择不同执行路径。

### 循环与重试

# 产生循环边

支持将流程连接成循环,并根据条件决定何时继续或退出。

## State、Checkpointer 和记忆的区别

这三个概念在实际开发中容易混淆。

State:当前执行流程的数据,一般是我们自己定义好的数据Checkpointer:保存图执行过程中的状态快照,以便后续继续执行、恢复或检查。

对话记忆:前面的langchain 中的状态数据有messages[ HumanMessages,AIMessages,ToolMessages]让应用在不同轮次的交互中利用历史消息或提炼后的用户信息。

例如,学生今天询问考试时间,明天又询问复习计划。

如果希望系统能够利用昨天的对话,需要进一步设计对话历史、存储方式和记忆检索策略,而不能仅依赖一个普通的State定义。

### 如何处理中断、恢复与人工审批?

中断恢复:比如一个任务需要1 小时执行到30 分钟的时候出现异常中断了,需求是重新执行的时候要从之前的中断之前前的最后一个成功点的基础上继续执行,而不是从0 开始人工审批:一个任务执行到中途的某个环节需要人工审批,人工审批之后才能继续后续的任务。

比如:生成文章而且可以发布的一个Agent , 根据主题生成文章---->自己做一遍质量检查---->现在生成叫做草稿,这个草稿内容需要人工审批---->人工审批通过之后--->继续发布任务假设AI 学习助手不只是查询考试时间,还可以帮用户报名考试。用户点击“报名”后,系统可能需要先让用户确认,再真正提交报名。

流程就会变成:

- AI 收集报名信息。
- 系统检查信息是否完整。
- 暂停流程,等待用户(管理员)确认。
- 管理员确认后,继续提交报名。
如果涉及退款、转账等高风险操作,也可能需要人工审核,LangGraph 支持通过中断机制暂停执行,并在满足条件后恢复流程,这就像办事办到需要签字的环节时,先停下来等人确认,确认之后再继续办理。

### 如何保存执行状态并在之后继续运行?

假设AI 已经完成了报名信息收集,但需要等用户第二天审批,如果程序关闭了,第二天重新启动时,系统还需要知道:

- 用户之前填写了什么?
- 已经执行到了哪一步?
- 是否已经审批?
- 接下来应该执行什么?
LangGraph 可以配合Checkpointer(检查点机制)保存特定会话的图状态,在正确配置持久化存储和会话标识后,支持之后恢复执行。

需要注意:State 是运行流程中的状态数据,Checkpointer 则负责保存检查点;它们不是一回事。恢复执行也不意味着所有外部操作都会自动回滚或重做,因此实际业务还需要考虑重复提交等问题。

# 其实上中断恢复在langchain 中讲过类似的代码

### 人工审批代码案例

# 把状态数据缓存到mysql 中

import pymysqlfrom contextlib import contextmanagerfrom typing import Iterator, TypedDictfrom pymysql.cursors import DictCursorfrom langgraph.graph import StateGraph, START, ENDfrom langgraph.types import interrupt, Commandfrom langgraph.checkpoint.mysql import base as mysql_basefrom langgraph.checkpoint.mysql.pymysql import PyMySQLSaverDB_URI = "mysql://root:1234@127.0.0.1:3306/langgraph_demo"TARGET_COLLATION = "utf8mb4_unicode_ci"patched_select_sql = mysql_base.SELECT_SQL.replace((f"COLLATE {TARGET_COLLATION} PATH '$'"),)if patched_select_sql == mysql_base.SELECT_SQL:

raise RuntimeError()from typing import Generatorfrom contextlib import contextmanagerclass CompatiblePyMySQLSaver(PyMySQLSaver):

@staticmethoddef _select_sql(where: str) -> str:

return patched_select_sql.replace("{WHERE}", where)@classmethod@contextmanagerdef from_conn_string(cls, conn_string: str) -> Generator["CompatiblePyMySQLSaver", None, None]:

with pymysql.connect() as conn:

with conn.cursor(DictCursor) as cur:

cur.execute(f"SET SESSION collation_connection = '{TARGET_COLLATION}'")yield cls(conn)class ArticleState(TypedDict, total=False):

topic: strarticle: strapproval_status: strapproval_comment: strstatus: strdef generate_article(state: ArticleState):

AI 生成文章。

当前使用模拟数据,实际项目中可以替换成大模型调用。

topic = state["topic"]article = f"""这是一篇关于{topic}的文章。

本文将从背景、现状和未来发展三个方面进行分析。

随着技术不断发展,相关应用场景也在不断扩大。

未来,{topic}将拥有更多的发展机会。

print("\n========== 文章生成完成==========")print(article)return {def human_review(state: ArticleState):

人工审批节点。

interrupt() 暂停工作流,等待管理员提交审批结果和审批意见。

print("\n========== 等待人工审批==========")使用interrupt 函数中断工作流approval = interrupt()result = approval["result"]comment = approval["comment"]print("\n========== 收到审批结果==========")print("审批结果:", result)print("审批意见:", comment)if result == "同意":

return {else:

return {def publish_article(state: ArticleState):

发布文章节点。

实际项目中可以调用公众号或网站发布接口。

print("\n========== 发布文章==========")print(state["article"])print("\n 文章发布成功!")return {"status": "已发布"}def reject_article(state: ArticleState):

拒绝发布节点。

print("\n========== 文章审核未通过==========")print("拒绝原因:", state["approval_comment"])return {"status": "已驳回"}def approval_router(state: ArticleState):

if state["approval_status"] == "已同意":

return "go_publish"return "go_reject"builder = StateGraph(ArticleState)builder.add_node("generate", generate_article)builder.add_node("review", human_review)builder.add_node("publish", publish_article)builder.add_node("reject", reject_article)builder.add_edge(START, "generate")builder.add_edge("generate", "review")builder.add_conditional_edges()builder.add_edge("publish", END)builder.add_edge("reject", END)def main():

print("\n========== AI 文章审批系统==========")其实就是之前说的会话idthread_id = input("请输入工作流thread_id:").strip()if not thread_id:

print("thread_id 不能为空!")returnconfig = {"configurable": {"thread_id": thread_id}}with CompatiblePyMySQLSaver.from_conn_string(DB_URI) as checkpointer:

如果数据库中没有数据表就会自动创建checkpointer.setup()graph = builder.compile(checkpointer=checkpointer)print("\n 请选择操作:")print("1. 创建文章并启动审批")print("2. 恢复工作流并进行人工审批")print("3. 查看当前工作流状态")要做什么操作choice = input("\n 请输入操作编号:").strip()if choice == "1":

topic = input("请输入文章主题:").strip()if not topic:

print("文章主题不能为空!")returnresult = graph.invoke({"topic": topic}, config=config)print("\n========== 工作流执行结果==========")print(result)print("\n 工作流已暂停,等待管理员审批。")elif choice == "2":

snapshot = graph.get_state(config)if not snapshot.next:

print("\n 当前工作流没有待恢复的任务!")returnif snapshot.values.get("approval_status") != "待审批":

print("\n 当前工作流不处于待审批状态!")print("当前状态:", snapshot.values.get("approval_status"))returnprint("\n========== 管理员审批==========")print("待审批文章:")print(snapshot.values.get("article", ""))print("\n 请选择审批结果:")print("1. 同意")print("2. 拒绝")approval_choice = input("\n 请输入审批编号:").strip()if approval_choice == "1":

approval_result = "同意"elif approval_choice == "2":

approval_result = "拒绝"else:

print("无效的审批编号!")returnapproval_comment = input("\n 请输入审批意见:").strip()if not approval_comment:

print("审批意见不能为空!")returnresult = graph.invoke(Command(resume={"result": approval_result, "comment": approval_comment}),config=config,)print("\n========== 审批完成==========")print("最终工作流状态:")print(result)elif choice == "3":

snapshot = graph.get_state(config)print("\n========== 当前工作流状态==========")print("\nState:")print(snapshot.values)print("\n 下一步执行节点:")print(snapshot.next)print("\n 审批状态:")print(snapshot.values.get("approval_status", "暂无"))print("\n 工作流是否暂停:")print(bool(snapshot.next))else:

print("无效的操作编号!")if __name__ == "__main__":

main()

# 4

# 课堂作业

## 课堂练习

请基于已有代码,完成以下任务。

练习一:增加一种问题类型新增一种“规划问题”。

当用户询问“帮我制定一周学习计划”时,进入planning 节点。

要求:

定义一个新的节点函数。

将节点注册到图中。

修改分类逻辑。

修改条件边的映射。

练习二:增加重试上限将最大重试次数设置为2 次。

要求:

使用retry_count 记录次数。

超过限制后停止重试。

给出合理的失败提示或降级回答。

练习三:设计一个新的Agent 流程任选一个场景:

AI 客服

智能学习助手

文档问答

企业报销助手画出流程图,标记State、Node、Edge,并说明每个节点负责什么。

## 总结

记住以下六点:

- LangGraph 用于组织和执行有状态的工作流。
- State 描述流程需要传递的数据。
- Node 负责执行具体任务。
- Edge 决定节点之间的执行关系。
- 条件边实现分支,循环边实现重复执行。
compile() 构建可执行图,invoke() 启动一次图执行。

最终目标:不仅能够看懂LangGraph 代码,还能够根据业务需求独立设计工作流。

4.3 LangChain 与LangGraph 的区别(面试题)

# 对比

# LangChain

# LangGraph

# 主要定位AI 应用组件与集成

# 有状态工作流与Agent 执行

典型用途模型调用、工具、检索、Prompt 多步骤任务、条件路由、循环

# 流程组织可通过代码或其他方式组合

# 通过节点和边显式定义图

状态管理取决于所使用的组件和应用设计通过State 组织节点间的数据传递

# 持续执行需要结合相应机制

# 支持结合Checkpointer 等能力

两者不是互相替代的关系,可以结合使用。

例如,LangChain 可以提供模型调用和检索组件,LangGraph 则负责安排它们在什么条件下执行。

5. LangChain 是什么(可以整理成面试题)?

可以将LangChain 理解为构建大模型应用的一组组件和集成工具。

它可以帮助我们:

- 调用OpenAI、DeepSeek 等模型。
- 组织Prompt 和消息。
- 调用工具与外部API。
- 接入检索器和向量数据库。
- 构建RAG 应用。
例如:

from langchain_openai import ChatOpenAImodel = ChatOpenAI(model="你的模型名称",api_key="你的API 密钥",base_url="你的模型服务地址",)response = model.invoke("什么是人工智能?")print(response.content)这段代码展示的是模型调用过程。

注意:这里使用OpenAI 兼容接口作为示例,具体参数取决于模型服务提供商。

核心理解:LangChain 帮助我们构建AI 应用的各个功能模块。

# 6

# LangSmith

不是用来“做功能”的,而是用来“看你做得对不对”的

## 它到底是干嘛的?

你可以把它理解成:AI 系统的“监控+ 调试平台”

## 它解决什么问题?

当你用:

LangChain

LangGraph

RAG

Agent你一定会遇到问题:

为什么这个回答是错的?

是Prompt 问题?还是检索问题?

到底走了哪条流程?

哪一步变差了?

# LangSmith 专门解决这些问题

## 它能做什么

可以看到完整链路:

用户问题

- Prompt
- LLM 调用
- 检索内容
- 最终答案
就像:AI 版“调用链日志”6.3.1 调试(Debug)你可以看到:

每一步输入是什么

每一步输出是什么

Prompt 长什么样

模型返回了啥哪一步错,一眼就知道6.3.2 评估(Evaluation)你可以:

# 对比不同Prompt 效果

# 批量测试问题

# 自动打分

# 这个非常适合:做产品优化

6.4 结合刚刚那个案例(重点)

# 你的流程是:分类→检索→判断→改写→再检索→生成答案

### 没有LangSmith

❌你只看到:print(answer)

# 完全不知道中间发生了什么

### 有LangSmith

可以看到

# 输入:用户问题

# 输出:knowledge

# 返回:3 条文档

# 结果:不合格

# 新问题:xxx

# 返回:更好的内容

整个流程透明化
