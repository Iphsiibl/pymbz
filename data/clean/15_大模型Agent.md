# 15_大模型Agent

# Agent 到底是什么

需求:“帮我查一下今天北京的天气,如果下雨,提醒我带伞;如果不下雨,就告诉我不用带伞。”“如果我们现在让大模型完成这个需求,它需要做什么?”在大模型不去查询天气的情况是无法完成任务的。因为单纯的大模型只是能生成内容,而且是基于概率生成的。

“那大模型自己知道今天北京的实时天气吗?”内部做了工具调用。

于是我们给它一个工具:

weather_tool("北京")工具返回:

用户目标

“北京今天需要带伞吗?”

大模型Reasoning

“我需要知道天气”

Weather Tool

获取天气信息

环境反馈小雨/ 18°C

大模型再次推理

“今天需要带伞”

输出“到这里,我们其实已经碰到了Agent 最核心的东西。”不是因为我们调用了一个天气API。

而是因为:大模型根据目标判断自己需要什么信息→主动选择工具→获取环境反馈→根据反馈再次决策→最终完成目标。

所以Agent 的本质不是简单地调用大模型,而是利用大模型进行决策,通过工具与外部环境交互,并根据环境反馈不断调整行动,最终完成目标。

可以抽象成:

## 整个流程串起来

我们用一个完整例子:

用户:“帮我查北京今天的天气,如果下雨提醒我带伞。”Goal用户想知道北京今天是否需要带伞

Perception(环境感知)目前已知:北京、今天目前未知:北京今天的实际天气

Reasoning(推理与决策)要判断是否需要带伞,需要先获取天气信息

Action(行动)查询北京天气

Tool(工具)get_weather("北京")

Environment(环境)---> 调用工具得到环境信息天气情况

Observation(观察/反馈)18°C、小雨、降雨概率80%

Perception(环境感知)Agent 理解这些天气信息

Reasoning(推理与决策)小雨+ 80%降雨概率→建议带伞

Action回答用户Reasoning/ˈriːzənɪŋ/

# 1.2

和普通AI 的区别(重点!)类型能力ChatGPT 只能聊天Agent能做事(查资料/ 调接口/ 执行任务)

## 代码案例

- 创建虚拟环境
conda create -n langchain_envpython=3.11-yconda activate langchain_env安装langchain 需要的依赖这次的安装没有指定版本号,让pip 工具自己去匹配版本。

pipinstall-Ulangchainlangchain-corelangchain-communitylangchain-openailangchain-google-genaipython-dotenvrequests

- 本次我们的demo 中要使用工具,工具的本质就是一个函数
在Agent 中它如何知道一个函数要作为工具使用?此时就需要使用到注解(装饰器),就是使用@tool在函数上使用即可。

import osfrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain_core.tools import toolfrom langchain.agents import create_agentload_dotenv()llm = ChatOpenAI(model="deepseek-chat", api_key=api_key, base_url=api_base, temperature=0)@tooldef calculator(a: float, b: float) -> float:

计算两个数字的和。

return a + bagent = create_agent(model=llm,tools=[calculator],system_prompt="""你是一个计算助手。

当用户需要进行加法计算时,请调用calculator 工具。

)result = agent.invoke({"messages": [{"role": "user", "content": "帮我计算100 + 200"}]})for message in result["messages"]:

print(message.type, ":", message.content)human : 帮我计算100 + 200ai :

tool : 300.0ai : 100 + 200 = **300**1human : 帮我计算100 + 200用户发给Agent 的问题。对应你的代码:{"role": "user", "content": "帮我计算100 + 200"}2ai : 这一行比较特殊。它表示:Agent 做出了一次响应。但为什么后面什么内容都没有?

因为这一次AI 的“响应”不是给用户看的文字,而是:决定调用哪个工具。

3tool : 300.0 这就是:工具真正执行后的结果。

4ai : 100 + 200 = **300**这一行就是:LLM 拿到工具返回的300.0 后,再次进行处理,生成最终给用户看的回答。

# Agent 核心组成

## 四大核心模块

1大脑(LLM)

决策中心

理解任务2工具(Tools)

调接口/ 查数据库/ 执行代码

例如:

o天气APIo搜索引擎3记忆(Memory)

短期记忆(上下文),比如可以直接在内存中记性

长期记忆,将对话记忆到mysql ,redis 等等(本质就是持久化聊天记录)4行动(Action)

调用工具

输出结果一句话总结:Agent = 会思考+ 会调用工具+ 会执行任务的AIimport osimport requestsfrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain_core.tools import toolfrom langchain.agents import create_agentload_dotenv()llm = ChatOpenAI(model="deepseek-chat", api_key=api_key, base_url=api_base, temperature=0)@tooldef get_weather(city: str) -> str:

查询指定城市当前天气。

url = f"https://wttr.in/" f"{city}?format=j1"response = requests.get(url, timeout=10)response.raise_for_status()data = response.json()current = data["current_condition"][0]temperature = current["temp_C"]weather = current["weatherDesc"][0]["value"]humidity = current["humidity"]return f"""城市:{city}温度:{temperature}°C天气:{weather}湿度:{humidity}%agent = create_agent(model=llm,tools=[get_weather],system_prompt="""你是一个天气助手。

当用户询问天气时,必须调用天气工具。

获取天气以后,用中文给用户解释结果。

)result = agent.invoke()print(result["messages"][-1].content)

# Agent 是怎么工作核心流程

## 标准执行流程

用户提问

大模型分析

决定是否调用工具

调用工具

拿到结果

整理输出

## 举例

用户说:帮我查北京天气并推荐穿搭Agent 流程:

# 判断需要天气数据

# 调天气API

# 分析温度

# 给出穿搭建议

import osimport requestsfrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain_core.tools import toolfrom langchain.agents import create_agentload_dotenv()llm = ChatOpenAI(model="deepseek-chat",temperature=0.3,)@tooldef get_weather(city: str) -> str:

查询城市天气。

url = f"https://wttr.in/" f"{city}?format=j1"response = requests.get(url, timeout=10)data = response.json()current = data["current_condition"][0]return f"""城市:{city}温度:

天气:

湿度:

agent = create_agent(model=llm,tools=[get_weather],system_prompt="""你是天气和穿搭助手。

当用户询问某个城市天气时:

# 调用天气工具

# 分析天气

# 根据温度和天气情况

给出穿衣建议最终使用中文回答。

)question = input("请输入问题:")result = agent.invoke({"messages": [{"role": "user", "content": question}]})print("\nAI:")print(result["messages"][-1].content)Agent思考调用Tool获取数据根据数据生成答案

# Agent Memory

Agent 的记忆功能实现,本次实现直接记忆保存到内存中,实际的开发中可以缓存到redis 中是比较常见的。

import osfrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain.agents import create_agentfrom langgraph.checkpoint.memory import InMemorySaverload_dotenv()llm = ChatOpenAI(model="deepseek-chat",temperature=0.7,)memory = InMemorySaver()agent = create_agent(model=llm,tools=[],checkpointer=memory,system_prompt="""你是一个友好的聊天助手。

)config = {"configurable": {"thread_id": "user-001"}}while True:

question = input("\n 你:")if question == "exit":

breakresult = agent.invoke()print("\nAI:", result["messages"][-1].content)

# Agent 类型

常见的Agent

## 工具型Agent

会调用API

最常见import osfrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain_core.tools import toolfrom langchain.agents import create_agentload_dotenv()llm = ChatOpenAI(model="deepseek-chat",temperature=0,)@tooldef calculator(a: float, b: float, operation: str) -> float:

数学计算工具。

operation:

addsubtractmultiplydivideif operation == "add":

return a + bif operation == "subtract":

return a - bif operation == "multiply":

return a * bif operation == "divide":

if b == 0:

raise ValueError("不能除以0")return a / braise ValueError("不支持的运算")@tooldef query_order(order_id: str) -> str:

查询订单信息。

orders = {order = orders.get(order_id)if not order:

return "订单不存在"return f"商品:{order['product']}\n" f"状态:{order['status']}"agent = create_agent(model=llm,tools=[calculator, query_order],system_prompt="""你是一个综合助手。

你可以:

# 进行数学计算

# 查询订单

根据用户问题自动选择正确工具。

)while True:

question = input("\n 请输入问题:")if question == "exit":

breakresult = agent.invoke({"messages": [{"role": "user", "content": question}]})print("\nAI:", result["messages"][-1].content)请输入问题:帮我计算100 * 200AI:100 × 200 = **20000**请输入问题:10001 订单是什么状态?

AI:订单10001 的状态是:**已发货**(商品:iPhone)

- 体现了Agent 会自动决策调用不同工具
- 工具越多,Agent 能做的事情越多。
# 5.2

# Loop Agent

需求:

现在我们要做一个“智能计算助手”。

用户输入:“计算25 × 8,然后加上100,最后除以5。”系统最终需要告诉用户答案。

要求:所有数学计算,都必须交给一个外部计算器完成,大模型自己不能计算。

发现:因为大模型需要和“计算器”这个外部环境进行交互。

工具:

@tooldef calculator(a: float, b: float, operation: str) -> float:

...引出一个非常重要的问题:工具什么时候调用?

例如用户输入:计算25 × 8,然后加上100,最后除以5。

真正需要发生的是:

LLM

决定:先乘法

calculator(25, 8, multiply)

得到200

LLM

决定:下一步加法

calculator(200, 100, add)

得到300

LLM

决定:下一步除法

calculator(300, 5, divide)

得到60

LLM

最终回答这里面谁决定下一步做什么?

LLM谁真正执行计算?

函数工具执行完以后,结果去哪了?

LLM 重新交给大模型。

于是Agent 的核心循环自然就出来了:

LLM决策Action

Tool执行动作Observation

LLM继续决策...这就是Agent Loop。

Agent 并不是“调用了一次大模型”。

而是:让大模型决策→执行动作→获得环境反馈→再让大模型决策→......直到任务完成。

import osfrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain_core.tools import toolload_dotenv()llm = ChatOpenAI(model="deepseek-chat",temperature=0,)最终agent 调用的时候会自主决策operation 是什么操作@tooldef calculator(a: float, b: float, operation: str) -> float:

执行数学计算。

if operation == "add":

return a + bif operation == "subtract":

return a - bif operation == "multiply":

return a * bif operation == "divide":

if b == 0:

raise ValueError("不能除以0")return a / braise ValueError(f"不支持的运算:{operation}")工具保存到字典中tools = {"calculator": calculator}llm = llm.bind_tools(list(tools.values()))question = input("请输入任务:")messages = [{"role": "user", "content": question}]while True:

print("\n==============================")print("LLM 思考...")print("==============================")response = llm.invoke(messages)messages.append(response)if not response.tool_calls:

print("\n==============================")print("✅Agent 完成任务")print("==============================")print(response.content)breakfor tool_call in response.tool_calls:

tool_name = tool_call["name"]tool_args = tool_call["args"]print("\n==============================")print("Action")print("==============================")print(f"工具:{tool_name}")print(f"参数:{tool_args}")tool = tools[tool_name]tool_result = tool.invoke(tool_args)print("\n==============================")print("Observation")print("==============================")print(tool_result)messages.append()print("\n➡将Observation 返回给LLM...")请输入任务:计算25 × 8,然后加上100,最后除以5==============================LLM 思考...============================================================Action==============================工具:calculator参数:{'a': 25, 'b': 8, 'operation': 'multiply'}==============================Observation==============================200.0➡将Observation 返回给LLM...==============================LLM 思考...============================================================Action==============================工具:calculator参数:{'a': 200, 'b': 100, 'operation': 'add'}==============================Observation==============================300.0➡将Observation 返回给LLM...==============================LLM 思考...============================================================Action==============================工具:calculator参数:{'a': 300, 'b': 5, 'operation': 'divide'}==============================Observation==============================60.0➡将Observation 返回给LLM...==============================LLM 思考...============================================================✅Agent 完成任务==============================计算结果:

1. 25 × 8 = **200**2. 200 + 100 = **300**3. 300 ÷ 5 = **60**

# 5.3

# 搜索Agent

可以帮我们实现网络搜索。

https://app.tavily.com/playground也可以用其他方式替代。

import osfrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain.agents import create_agentfrom langchain_tavily import TavilySearchTAVILY_API_KEY = "tvly-xxxxxxxxcCXYodG1ARY5za79FCl"load_dotenv()llm = ChatOpenAI(model="deepseek-chat",temperature=0,)search = TavilySearch(max_results=5, tavily_api_key=TAVILY_API_KEY)agent = create_agent(model=llm,tools=[search],system_prompt="""你是一个搜索助手。

当用户的问题需要最新信息时,请调用搜索工具。

根据搜索结果回答问题。

不要编造搜索结果。

)question = input("请输入问题:")result = agent.invoke({"messages": [{"role": "user", "content": question}]})print("\nAI:")print(result["messages"][-1].content)

# Agent 进阶

## RAG + Agent

检索增强生成

企业知识库import oslangchain-huggingfacefrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain_core.documents import Documentfrom langchain_core.tools import toolfrom langchain_chroma import Chromafrom langchain_huggingface import HuggingFaceEmbeddingsfrom langchain.agents import create_agentload_dotenv()llm = ChatOpenAI(model="deepseek-chat",temperature=0,)text = f.read()documents = [Document(page_content=text)]embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/" "paraphrase-multilingual-MiniLM-L12-v2")vector_store = Chroma.from_documents(documents, embedding=embeddings, collection_name="company_knowledge")retriever = vector_store.as_retriever(search_kwargs={"k": 3})@tooldef search_company_knowledge(question: str) -> str:

查询公司内部知识库。

docs = retriever.invoke(question)if not docs:

return "知识库没有找到相关信息"return "\n\n".join(doc.page_content for doc in docs)agent = create_agent(model=llm,tools=[search_company_knowledge],system_prompt="""你是企业内部知识库助手。

当用户询问公司制度、报销、员工规定等问题时,必须先查询知识库。

只能根据知识库回答。

如果知识库没有答案,请明确告诉用户。

)question = input("请输入问题:")result = agent.invoke({"messages": [{"role": "user", "content": question}]})print("\nAI:")print(result["messages"][-1].content)

# 智能客服实战案例

智能客服

自动运营

数据分析助手

AI 销售助手用户

Customer Agent

订单查询物流查询售后政策

数据库物流API知识库import osfrom dotenv import load_dotenvfrom langchain_openai import ChatOpenAIfrom langchain_core.tools import toolfrom langchain.agents import create_agentload_dotenv()llm = ChatOpenAI(model="deepseek-chat",temperature=0.2,)@tooldef query_order(order_id: str) -> str:

查询订单信息。

orders = {order = orders.get(order_id)if not order:

return "订单不存在"return f"""订单号:

商品:

状态:

物流公司:

@tooldef refund_policy() -> str:

查询退款政策。

return """商品签收后7 天内,在商品保持完好的情况下,可以申请7 天无理由退货。

退款申请需要经过审核。

@tooldef transfer_to_human(reason: str) -> str:

转接人工客服。

return "已经为您提交人工客服请求。\n" f"转人工原因:{reason}"agent = create_agent(model=llm,tools=[query_order, refund_policy, transfer_to_human],system_prompt="""你是一名企业智能客服。

你可以:

# 查询订单

# 查询退款政策

# 转人工客服

处理用户问题时:

- 如果是订单问题,查询订单- 如果是退款问题,查询退款政策- 如果用户明确要求人工客服,调用转人工工具不要编造订单信息。

不要编造公司政策。

使用中文回答。

)while True:

question = input("\n 用户:")if question == "exit":

breakresult = agent.invoke({"messages": [{"role": "user", "content": question}]})print("\n 客服:", result["messages"][-1].content)
