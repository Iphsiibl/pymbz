# 18_大模型Agent_Skills

# 什么是Agent Skill

## 从LLM 到Agent

普通大模型工作方式:用户问题→模型回答→结束特点:一次性。

## Agent

工作方式:用户目标→任务拆解→调用工具→执行流程→验证结果→完成任务就是工作流的方式去进行特点:持续完成工作。

## Agent 遇到的新问题

# 当任务越来越复杂例如:“帮我开发一个用户管理模块”

需要做的事情有:

# 分析需求

# 设计数据库

# 编写代码

# 测试

# 部署

问题出现:

### 问题1:AI 不会稳定执行流程

第一次:很好。

第二次:遗漏步骤。

第三次:换一种方式。

### 问题2:Prompt 越来越复杂

# 以前:帮我写代码

现在:你是一名高级工程师,请遵循公司的代码规范,先分析需求,再设计方案,必须考虑异常,必须写测试,必须...Prompt 变成:“人工操作手册”。

# 1.4

# Skill 出现

核心思想:不要每次告诉AI 怎么做,而是给AI 一套可复用的方法。

Skill 就是:AI 完成某类任务的方法论,可以把Skill 写好保存起来。

类比:员工入职。

没有Skill:新人:“帮我做代码审查” 不知道流程。

# 有Skill 给他:《代码审查SOP》

SOP:[Standard Operating Procedure] 标准操作流程里面:

# 检查安全

# 检查规范

# 检查性能

# 输出报告

## Skill 是什么?

一句话:Skill 是一个可以被Agent 自动发现、调用和执行的能力模块。

包含三个核心:能力描述+ 执行流程+约束规则(面试)

# 有些工程师会收集自己的能力库

# 就是积累Skills

# Skill Demo

## 场景:自动代码审查

公司需求:希望AI 每天自动Review 代码。

要求:必须检查:

# 安全漏洞

# 代码质量

# 性能问题

输出:统一报告。

# 2.2

# 没有Skill

# 用户:帮我Review 这段代码

代码:

def get_user(id):

sql = "select * from user where id=" + idreturn db.execute(sql)AI 可能,回答:

存在SQL 注入风险建议使用参数化查询看起来正确。

但是问题,下一次可能遗漏:

# 权限问题

# 性能问题

# 异常处理

为什么?因为:AI 没有固定流程。

## 创建Code Review Skill

目录:

code-reviewer/SKILL.mdSKILL.md---name: code-reviewerdescription:

Review source code for security,quality and performance issues.---系统化审查代码,发现潜在问题,输出Review 报告。

# 阅读代码

# 分析安全问题

# 分析质量问题

# 分析性能问题

# 输出报告

必须:

- 标记严重等级- 指出代码位置- 给修改建议禁止:

- 只给评价- 不说明原因

### user_service.py

def get_user(id):

sql = "select * from user where id=" + idreturn db.execute(sql)def delete_user(id):

sql = f"delete from user where id={id}"return db.execute(sql)

### Skills/code-reviewer/Skill.md

---name: code-reviewerdescription:

Review source code for security,quality and performance issues.---系统化审查代码,发现潜在问题,输出Review 报告。

# 阅读代码

# 分析安全问题

# 分析质量问题

# 分析性能问题

# 输出报告

必须:

- 标记严重等级- 指出代码位置- 给修改建议禁止:

- 只给评价- 不说明原因

### Skills/sql-optimizer/Skill.md

---name: sql-optimizerdescription:

用于分析SQL 语句,优化数据库查询性能。

---优化SQL 性能。

# 分析SQL 结构

# 查找性能问题

# 给出优化方案

必须:

- 说明原因- 给优化建议

### Skills/test-generator/Skill.md

---name: test-generatordescription:

用于根据代码生成单元测试。

---生成高质量测试代码。

# 分析代码逻辑

# 找出边界情况

# 设计测试案例

# 输出测试代码

必须覆盖:

- 正常情况- 异常情况- 边界情况

### skill_registry.py

import osimport yamlcode-reviewer/SKILL.mdtest-generator/SKILL.mdSKILL_PATH = r"D:\projects\项目阶段\Agent-skills\skills"def load_all_skills():

加载所有Skill 信息功能:

# 扫描skills 目录

# 找到每个Skill 的SKILL.md 文件

# 解析SKILL.md 顶部的Frontmatter 信息

# 提取Skill 名称、描述、文件路径

返回:

skills 列表示例返回:

skills = []code-reviewer/test-generator/for folder in os.listdir(SKILL_PATH):

skill_file = os.path.join(SKILL_PATH, folder, "SKILL.md")if os.path.exists(skill_file):

content = f.read()frontmatter = content.split("---")[1]data = yaml.safe_load(frontmatter)先发现Skillskills.append()return skillsdef build_skill_description(skills):

将Skill 列表转换成给LLM 看的描述文本作用:Skill Router 需要知道:

当前系统有哪些Skill。

例如:

code-reviewer:

检查代码安全和质量test-generator:

生成单元测试这些信息会发送给LLM,用于判断应该选择哪个Skill。

参数:

skills: load_all_skills()返回的Skill 列表返回:

格式化后的Skill 描述文本result = ""for skill in skills:

result += f"""Skill 名称:

说明:

-----------------return result

### main.py

import osimport jsonfrom langchain_openai import ChatOpenAIfrom langchain_core.messages import SystemMessage, HumanMessagefrom skill_registry import load_all_skills, build_skill_descriptionllm = ChatOpenAI(model="deepseek-chat",temperature=0.3,)skills = load_all_skills()skill_info = build_skill_description(skills)user_task = """帮我检查一下这个用户查询代码有没有问题router_prompt = f"""你是Skill Router。根据用户任务选择最合适Skill。

可用Skill:

用户任务:

只返回JSON:

router_result = llm.invoke([SystemMessage(content=router_prompt)])choice = json.loads(router_result.content)selected_skill = choice["skill_name"]print("选择Skill:", selected_skill)skill = Nonefor item in skills:

if item["name"] == selected_skill:

skill = f.read()break如果不用debug 就可以写相对路径code_path = r"D:\projects\项目阶段\Agent-skills\project\user_service.py"code = f.read()execution_prompt = f"""你是一个Agent。

请按照Skill 执行任务。

Skill:

==================================用户任务:

代码:

==================================输出最终报告。

result = llm.invoke([SystemMessage(content=execution_prompt)])print("\n==========结果==========\n")print(result.content)

### 运行结果

选择Skill: code-reviewer==========结果==========- `get_user(id)`- `delete_user(id)`---- **位置**:`get_user` 第2 行```pythonsql = "select * from user where id=" + id```- **原因**:`id` 通过字符串拼接直接进入SQL 语句。若`id` 来自用户输入(如`1 or 1=1`、`1; drop table user--`),攻击者可读取、篡改甚至删除任意数据。这是最典型的注入点。

- **建议**:使用参数化查询(预编译),让数据库驱动负责转义:

```pythondef get_user(id):

sql = "select * from user where id = %s"return db.execute(sql, (id,))```> 占位符按驱动调整:MySQL 用`%s`,SQLite 用`?`,PostgreSQL 用`%s`。

- **位置**:`delete_user` 第2 行```pythonsql = f"delete from user where id={id}"```- **原因**:f-string 拼接同样存在注入风险。删除语句被注入后果更严重,可能造成**全表删除**(如`id = "1 or 1=1"`)。

- **建议**:同样改为参数化查询:

```pythondef delete_user(id):

sql = "delete from user where id = %s"return db.execute(sql, (id,))```---- **位置**:两个函数均未校验`id`- **原因**:`id` 未做类型/范围检查,非整数、空值、超长字符串都会直接进入SQL。即使参数化后,也应在入口处拒绝非法输入。

- **建议**:

```pythonif not isinstance(id, int) or id <= 0:

raise ValueError("invalid id")```- **位置**:`delete_user`- **原因**:删除是破坏性操作,代码中没有任何鉴权、软删除或审计记录,误删/越权删除无法追溯。

- **建议**:加入调用方鉴权;考虑软删除(`is_deleted` 标记)或记录操作日志。

---- **位置**:`get_user` 第2 行- **原因**:`select *` 会带出密码哈希、手机号等敏感字段,且表结构变更时接口行为不稳定。

- **建议**:显式列出所需字段,如`select id, name, email from user where id = %s`。

- **位置**:两个函数- **原因**:`db.execute` 抛出的数据库异常会直接向上冒泡,可能泄露SQL 细节或导致调用方崩溃。

- **建议**:捕获并转换为业务异常,同时记录日志,避免把原始SQL 暴露给上层。

---- **位置**:参数名`id`- **原因**:`id` 是Python 内置函数名,作为参数名会遮蔽内置`id()`,降低可读性并可能引入隐患。

- **建议**:改为`user_id`。

- **位置**:两个函数- **原因**:无类型注解、无docstring,调用方难以判断返回值语义(单条?列表?受影响行数?)。

- **建议**:补充类型注解与简短说明。

---```pythondef get_user(user_id: int):

if not isinstance(user_id, int) or user_id <= 0:

raise ValueError("invalid user_id")sql = "select id, name, email from user where id = %s"return db.execute(sql, (user_id,))def delete_user(user_id: int):

if not isinstance(user_id, int) or user_id <= 0:

raise ValueError("invalid user_id")sql = "delete from user where id = %s"return db.execute(sql, (user_id,))```---

- 等级| 数量| 关键问题|
- -----|------|----------|
- 严重| 2 | 两处SQL 注入|
- 高| 2 | 无输入校验、删除无鉴权/审计|
- 中| 2 | `select *`、无异常处理|
- 低| 2 | 命名、缺文档|
验与删除操作的鉴权/审计。

## 使用Skill

# 用户:帮我Review 这段代码

Agent:

第一步:识别,这是代码审查任务第二步:匹配code-reviewer Skill第三步:加载Workflow Constraints第四步:执行。

输出:

代码审查报告

# 安全问题

CriticalSQL Injection建议使用参数化查询

# 质量问题

缺少输入校验

# 性能问题

暂无

# Demo 总结

Skill 带来的变化:

# 没有Skill

# 有Skill

# 流程

# 随机

# 固定

# 经验

# 依赖Prompt

# 沉淀Skill

# 输出

# 不稳定

# 标准化

# 复用

# 低

# 高

核心:Skill 不是让AI 更聪明,而是让AI 更可靠。

# Agent 如何调用Skill

# 4.1

# 调用流程

完整过程:

用户请求→任务识别→判断是否需要Skill→Skill 匹配→加载Skill→执行Workflow→返回结果

## Skill 发现机制

Agent 看到,用户:帮我检查代码安全问题分析关键词:

检查

代码

安全匹配:security-review Skill

## 为什么不会加载所有Skill?

假设企业有:1000 个Skill。

如果全部加载:成本巨大。

所以采用:渐进式加载。

流程:先加载Skill 名称和描述→发现匹配→加载详细内容优势:

节省Token

提升效率

支持大量Skill

# Skill 内部结构

一个完整Skill:

my-skill/SKILL.mdscripts/存放真正执行的程序,现成的的课执行程序references/Skill 执行时需要参考的知识,比如,公司代码规范:coding-standard.mdassets/存放资源文件例如报告模板:review-template.md

# 5.1

# SKILL.md

核心文件。

结构:

---name:

description:

---目标流程约束

## Frontmatter

前置元数据,简单理解就是写在文件最顶部,用来描述这个文件“基本信息”的一段配置数据。

例如:

---name: code-reviewerdescription:

Review code quality and security.---作用:nameSkill 身份。

description决定:什么时候调用。

## Workflow

Workflow 是Skill 灵魂。

优秀Workflow:

不是:帮用户完成任务而是:

# 收集输入

# 分析问题

# 执行步骤

# 验证结果

# 输出结果

# 如何设计一个优秀Skill

## 原则1:单一职责

错误:万能开发助手Skill正确:

代码审查Skill测试生成Skill需求分析Skill

## 原则2:明确触发条件

差:帮助处理代码好:

用于审查代码安全问题,检查漏洞和质量风险

## 原则3:流程必须可执行

差:做好代码审查好:

# 1.扫描安全问题

# 2.检查规范

# 3.分析性能

# 4.生成报告

# 总结

为什么需要Skill:AI 缺少稳定做事流程。

Skill 是什么:AI 的可复用工作方法。

Skill 核心组成(面试):

# Description

# 能力描述

# Workflow

# 工作流程

# Constraints

# 约束规则

优秀Skill:让AI 像一个经过培训的员工。

# 课堂作业:设计一个企业级需求分析Skill

# 8.1

# 作业背景

你是一名AI Agent 架构师。

某公司希望使用Agent 自动完成产品需求分析工作。

过去:产品经理提交需求后,需要人工整理:

用户是谁

要解决什么问题

需要哪些功能

如何设计业务流程

有哪些风险现在希望设计一个:Requirement Analysis Skill(需求分析Skill)让Agent 自动完成需求分析。

## 用户输入

用户可能输入:

例如:我要开发一个校园二手交易平台或者:我要开发一个在线医疗预约系统或者:我要开发一个企业内部知识库系统

# 8.3

# Skill 目标

设计一个Skill,使Agent 能够:

根据用户需求:自动生成结构化需求分析报告。

## 输出要求

Agent 必须输出:

### 项目概述

包括:

项目目标

解决的问题

目标用户

### 用户角色分析

例如:

角色描述核心需求学生发布商品方便交易管理员管理平台维护秩序

### 核心功能分析

例如:

用户系统商品管理订单系统支付系统评价系统要求说明:

功能名称

功能说明

优先级

### 业务流程设计

例如:

用户注册

浏览商品

提交订单

支付

评价

### 非功能需求

分析,包括:

性能

安全

可用性

扩展性

### 风险分析

例如:

风险影响建议用户数据泄露高增加权限控制并发不足中增加缓存

### 技术建议

包括:

前端方案

后端方案

数据库建议

AI 能力建议

## Skill 设计要求

需要创建:

目录:

requirement-analysis/SKILL.mdreferences/requirement-template.mdassets/report-template.md

# 8.6

# SKILL.md 要求

必须包含:

### Frontmatter

填写:

---name:

description:

---要求:

description 必须说明:

Skill 用途

适用场景

触发条件

### Goal

说明:这个Skill 解决什么问题。

例如:

帮助产品经理分析用户需求,生成结构化需求分析报告。

### Workflow

必须设计不少于5 个步骤。

例如:

Step1:

理解用户需求Step2:

识别目标用户Step3:

拆解业务功能Step4:

分析业务流程Step5:

生成需求报告

### Constraints

必须设计约束。

例如:

必须:

- 输出结构化报告- 明确用户角色- 给出风险分析禁止:

- 直接开始写代码- 缺少业务分析- 输出空泛建议

## references 设计任务

创建:references/requirement-template.md内容:

定义需求分析标准。

例如:

需求分析必须包含:

# 用户角色

# 功能列表

# 业务流程

# 风险分析

# 技术建议

目的理解:references 用于给Skill 提供专业知识。

## assets 设计任务

创建:assets/report-template.md定义输出格式。

例如:

目的理解:assets 用于规范输出结果。

## Agent 测试任务

完成Skill 后使用以下三个需求测试:

### 测试1

输入:我要开发一个大学生社交平台检查:是否输出:

学生用户

内容发布

社交关系

### 测试2

输入:我要开发一个企业AI 知识库检查是否输出:

企业员工

知识管理

权限控制

### 测试3

输入:我要开发一个生鲜电商平台检查是否输出:

用户

商家

配送

库存
