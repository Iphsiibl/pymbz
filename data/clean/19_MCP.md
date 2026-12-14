# 19_MCP

# MCP 的概念

# 1.1

# MCP 出现

MCP 的全称是Model Context Protocol,中文译为模型上下文协议。

它是由Anthropic 于2024 年11 月提出的一种开放标准,旨在为AI 应用(尤其是大语言模型)与外部数据源、工具及系统之间提供统一的连接方式。

MCP:ModelContextProtocol一句话:MCP 是一套让AI 标准化访问外部能力的协议。

MCP 的核心目标是“把外部能力以一种Agent 可理解、可发现、可调用的方式暴露出来”。

MCP 的价值是把复杂接口隔离在Agent 之外。

MCP:提供统一规则协议是实现这个目标的关键条件。

# 实战代码案例

目标实现:用户→Agent →LLM →MCP Client →MCP Server →数据/工具→返回答案功能:用户可以问:

# “查询我的学习情况”

# “计算我的课程完成率”

# “帮我创建学习任务”

# “根据我的情况制定学习计划”

## 技术栈

全部Python:

MCP Server

MCP Client

Agent

SQLite 数据库

OpenAI API(可替换)项目结构:

# ai-mcp-agent-demo

# server.py

# 在服务端封装了函数工具可理解、可发现、可调用

# database.py

# agent.py

# requirements.txt

# student.db

# SqlLite

运行链路:

# 用户

# agent.py

# MCP Client

# server.py

# SQLite

## 安装依赖

创建:requirements.txtmcp[cli]<2openaipython-dotenv安装:pip install -r requirements.txt

## 数据库

database.pyimport sqlite3DB = "student.db"def init_db():

conn = sqlite3.connect(DB)cursor = conn.cursor()cursor.execute("""CREATE TABLE IF NOT EXISTS students(id TEXT PRIMARY KEY,name TEXT,completed INTEGER,total INTEGER)cursor.execute("""CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,student_id TEXT,task TEXT)cursor.execute("""INSERT OR IGNORE INTO studentsVALUES(12,)conn.commit()conn.close()def get_student(student_id):

conn = sqlite3.connect(DB)cursor = conn.cursor()cursor.execute(SELECT *FROM studentsWHERE id=?

(student_id,),)row = cursor.fetchone()conn.close()if row:

return {"id": row[0], "name": row[1], "completed": row[2], "total": row[3]}return Nonedef add_task(student_id, task):

conn = sqlite3.connect(DB)cursor = conn.cursor()cursor.execute(INSERT INTO tasks(student_id,task)VALUES(?,?)(student_id, task),)conn.commit()conn.close()

## MCP Server

server.pyAI Learning MCP Server功能:

# Resource:提供学生信息查询能力

# Tool:提供学习进度计算能力

# Tool:提供创建学习任务能力

# Prompt:提供学习计划生成模板

运行:python server.py启动后,该程序会作为MCP Server等待Agent 通过MCP Client 调用。

from mcp.server.fastmcp import FastMCPimport databasedatabase.init_db()mcp = FastMCP("Learning MCP Server")@mcp.resource("student://{student_id}")def student_info(student_id: str):

查询学生信息Resource当AI 需要了解学生情况时:

例如,用户:

AI 可以读取:student://1001参数:

student_id: 学生编号返回:学生基本信息return database.get_student(student_id)@mcp.tool()def calculate_progress(completed: int, total: int):

计算课程完成率Tool参数:

completed: 已完成课程数量total:

总课程数量返回:

注意:

Tool 可能被AI 主动调用。

不是普通Python 函数调用。

if total <= 0:

return {"error": "课程总数必须大于0"}progress = round(completed / total * 100, 2)return {"progress": progress}create_task@mcp.tool()def create_task(student_id: str, task: str):

创建学习任务Tool参数:

student_id:

学生编号task:

任务内容返回:

企业场景:

这里可以替换为:

- 创建订单- 发送通知- 创建审批流程database.add_task(student_id, task)return {"status": "success"}@mcp.prompt()def study_plan(name, progress):

学习计划Prompt 模板输入:

name: 学生姓名progress:

当前学习完成率输出:

一段标准Prompt提供给LLM 生成学习计划return f"""你是一名专业AI 学习导师。

学生姓名:

当前课程完成率:

请制定未来7 天学习计划。

要求:

# 分析当前学习情况

# 制定每天学习任务

# 指出需要加强的知识点

# 给出学习建议

if __name__ == "__main__":

print("Learning MCP Server Started...")

mcp.run()

## Agent

这里我们实现一个简单Agent。

Agent.pyAI Learning Agent功能:

# 启动MCP Server

# 创建MCP Client

# 连接MCP Server

# 获取MCP Server 提供的工具

# 根据用户输入调用对应工具

运行方式:

python agent.py调用流程:

用户

Agent

MCP Client

MCP Server

Tool 执行

返回结果import asynciofrom mcp import ClientSessionMCP stdio 通信客户端stdio 表示标准输入输出通信方式当前案例中:

Agent 通过启动本地Python 进程的方式连接server.py即:

agent.py

server.pyfrom mcp.client.stdio import stdio_client, StdioServerParametersOpenAI 客户端当前代码中暂未使用在完整Agent 中:

用户问题

LLM

自动选择MCP Tool这里预留,后续可以接入大模型from openai import OpenAIclient = OpenAI()async def main():

启动参数python server.pyserver_params = StdioServerParameters(command="python", args=["server.py"])用于读取Server 返回的数据用于向Server 发送请求async with stdio_client(server_params) as (read,write,):

Sessionasync with ClientSession(read, write) as session:

await session.initialize()tools = await session.list_tools()resources = await session.list_resource_templates()prompts = await session.list_prompts()print("MCP Tools:")for t in tools.tools:

print(t.name)print("MCP resources:")for r in resources:

print(r)print("MCP prompts:")for p in prompts:

print(p)question = input("\n 请输入问题:")

LLM 分析

if "进度" in question:

result = await session.call_tool()print(result)elif "任务" in question:

result = await session.call_tool()print(result)else:

print("暂时无法处理")if __name__ == "__main__":

asyncio.run(main())

## 运行

# 先启动Agent:python agent.py

输出:MCP Tools:

# calculate_progress

# create_task

输入:我的课程进度是多少?

# 返回:progress:40

# 输入:帮我创建一个学习任务

# 返回:status:success

## 当前demo 现阶段能力

现在这个版本更准确地说:MCP Client Demo或者:规则驱动Agent + MCP它的价值是:生先理解MCP 通信机制。

下一步升级应该改agent.py:

把:if "进度" in question:

替换成:

用户问题

发送给LLM

把MCP tools 描述告诉LLM

LLM 返回:

我要调用LLM参数:

completed:12,total:30

MCP Client 执行Tool

结果交给LLM

GPT 回答用户这一步完成后,才是真正意义上的:LLM Agent + MCP。

3. MCP 核心架构(面试题)

## 四个角色

### MCP Host

例如:

Claude Desktop桌面应用

ChatGPT职责:

# 管理用户交互

# 调用LLM

# 管理MCP Client

### MCP Client

# 作用:连接MCP Server

# 通信协议处理

类比:电话

### MCP Server

开发者提供,负责暴露:

# Tool

# Resource

# Prompt

类比:能力中心

## 完整结构

# 用户

# MCP Host

# MCP Client

# ----------------

# MCP Server

# MCP Server

# ----------------

# 数据库API 文件系统

# MCP Host

# 的理解

严格来说MCP Host 是一个比Agent 更大的范围。比如我们的大健康问答助手这个项目,这个项目里面包括了很多Agent 而这些Agent 可能要找到MPC client --->MCP ServerMCP Host 是“住着Agent 的房子”,MCP Client 是“房子里的电话”,MCP Server 是“外面的服

# 务商”

5. MCP 三大核心能力(面试)

## Tool

类似:API 接口。

例如:create_order()send_email()calculate_score()例如:

创建订单删除数据发送消息

# 5.2

# Resource

给AI 提供数据。

例如:

# student://10001

# customer://8888

特点:只读。

## Prompt

提供标准提示模板。

例如:生成学习计划

# 生成销售报告

# 生成总结

## 三者区别

类型作用类比Tool执行动作POSTResource 提供数据GETPrompt提供模板Prompt 工程记忆:

Tool 负责干活Resource 负责提供资料Prompt 负责指导思考

# MCP 调用流程

重点:AI 为什么会自动调用工具?

## Step1 建立连接

# Client

# Server

## 建立会话

## Step2 initialize

# 交换信息:Server:我是学习助手

# 支持:Tool Resource

# Prompt

## Step3

# 能力发现

Client 请求:

# tools/list

Server 返回:

## Step4 调用工具

例如:我完成30%,总课程100 节

# 从Demo 到企业系统

## 企业架构

# Agent

# MCP

# Business Service

# 业务处理流程

# -----------------------

# DB

# API

# ERP

8. MCP 部署方式(了解)stdio:MCP Client 和MCP Server 在本地通过标准输入输出进行通信。

HTTP:MCP Client 和MCP Server 通过网络进行通信。

## Stdio

Claude(MCP Client)

- stdin / stdout
本地MCP Server

本地文件它的工作过程:

1.用户在Claude 中提出需求,例如:读取某个文件。

2.Claude 启动本地MCP Server。

3.Claude 通过标准输入(stdin)向MCP Server 发送请求。

4.MCP Server 处理请求。

5.MCP Server 通过标准输出(stdout)返回结果。

6.Claude 获取结果并展示给用户。

特点:

1.MCP Server 通常运行在本地。

2.不需要单独部署HTTP 服务。

3.Client 通常负责启动和管理Server 进程。

4.适合本地工具集成。

典型场景:

1.本地文件助手。

2.IDE 插件。

3.本地数据库查询。

4.本地代码分析工具。

# 8.2

# HTTP

例如,发了一个面向大学生的AI Agent 平台,希望多个用户都能使用同一个MCP 服务。

它的工作过程:

1.用户向Agent 服务发送请求。

2.Agent 分析用户意图,判断是否需要调用工具。

3.Agent 通过HTTP 向MCP Server 发起请求。

4.MCP Server 调用底层业务系统。

5.业务系统返回处理结果。

6.MCP Server 将结果返回给Agent。

7.Agent 整理结果并回复用户。

特点:

1.MCP Server 可以独立部署在服务器上。

2.Client 和Server 可以运行在不同机器上。

3.多个Agent 可以连接同一个MCP Server。

4.更适合远程访问和生产环境。

补充:现在MCP 的HTTP 传输主要使用Streamable HTTP,它支持通过HTTP 进行请求和响应,也支持流式通信。

# MCP 工程设计规范

## Tool 设计原则

原则1: 一个Tool 只做一件事。

错误:manage_user()正确:

create_user()update_user()delete_user()原则2:名称使用动作推荐

# get_xxx

# create_xxx

# calculate_xxx

# send_xxx

原则3:描述必须明确

# 错误:处理用户

# 正确:查询学生当前课程完成情况

# 10.MCP 的访问权限问题

MCP 暴露的工具或者资源是不是所有人都可以去访问的?

可能要权限控制。和之前访问fastapi 接口的思想是一样的要鉴权,之前使用jwt 实现鉴权。

MCP 提供的工具的权限如何控制,了解概念OAuth

## HTTP:远程权限管理

- 如:Resource Owner(资源所有者):你(你拥有微信头像、昵称等数据)。
- Client(客户端):第三方小说App(掌阅)(它想获取你的头像和昵称来创建账号)。
- Authorization Server(授权服务器):微信授权中心(负责弹出“是否允许授权”的页面,并发放令牌)。
- Resource Server(资源服务器):微信用户信息API 服务器(存储着你的头像和昵称的真实数据库)。
用户可以通过登录系统进行身份认证。

使用OAuth 2.1 等机制传递访问令牌。

MCP Server 验证令牌和权限范围。

适合多用户、多租户、企业级应用。

# 11.作业

## 基础

扩展学习助手新增:

Tool:

查询成绩

删除任务Resource:

课程信息

## 进阶

连接:SQLite实现:学生表

# 课程表

# 任务表

## 挑战

设计:企业AI 助手MCP功能:

查询客户

创建订单

发送通知
