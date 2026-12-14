# 05_SqlLite 与  NLtoSql

# 回顾知识点

- 大模型的通识
- 基本的历史
- 大模型参数很大
# 训练数据集很大

- Transformer 架构(谷歌提出)是后续的各种大模型的基础
- MVC 架构:具备代码分类分层意识
- 高内聚:完成相似功能的代码放到一起(真对多个文件来看)
# 一个类型主要完成一件事

# 一个函数完成一个功能

- 低耦合:降低代码之间的耦合度(依赖程度),A 调用了B
# 如果B 改变了导致A 随之大量

# 则说明他们之间的耦合度高

- 可扩展:后续要增加新的模块功能的时候方便
# 微服务概念:各模块运行在不同的进程中

单体架构:

所有模块的代码都是在一起的,而且是运行在一个进程中

# SQLite 是什么?

Mysql 如果和SqlLite 对比是一个重量型的数据库。

SqlLite 是一种轻量级的数据库,不需要安装任何软件可以使用,sql 语句和mysql 的是95% 相似。

## 什么是SQLite?

SQLite 是一个轻量级、嵌入式关系型数据库。

与MySQL 最大的区别之一:MySQL 通常需要启动一个数据库服务器,而SQLite 不需要。SQLite 的数据库本质上就是一个文件。

例如:student.db这个文件里面就保存了:

数据库student 表class 表score 表...程序直接操作这个文件即可。

## SQLite 的特点

可以总结成5 个关键词:

# 特点

# 说明

# 轻量

# 数据库非常小

# 嵌入式不需要独立数据库服务器

# 零配置安装后基本可以直接使用

# 单文件数据库可以保存成一个.db 文件

# SQL

支持标准SQL 的大量核心功能,支持mysql 的语言一个非常直观的对比:

MySQLJava 程序/ python

MySQL 驱动

MySQL 服务器ip 地址:端口root密码

数据库SQLiteJava 程序

SQLite 驱动就是一个程序代码

student.db

## SQLite 的使用场景

SQLite 适合什么?

### 场景一:桌面软件

例如:

学生管理软件进销存软件记账软件本地办公软件程序直接把数据保存到:data.db

### 场景二:移动端

SQLite 在移动端非常常见。

例如:

手机App

SQLite

本地数据例如:聊天记录、缓存数据、用户设置、离线数据

### 场景三:嵌入式设备

例如:智能设备、车载系统、IoT 设备、树莓派(是一台信用卡大小的单板计算机(SBC))、智能终端

# IOT 是物联网比如用在智慧农业里面的孪生系统

这些设备往往:

内存有限

CPU 性能有限

不需要复杂的数据库服务器SQLite 就非常合适。

### 场景四:开发测试

快速的把一个项目以最简单的形式做出来(基础版本)比如你要开发一个最小MVP 作为想法的验证,就可以使用

# SqlLite

例如我们开发一个python 项目。

生产环境:MySQL但是开发阶段:SQLite这样可以降低环境配置成本。

### 场景五:单机小型系统

例如:个人记账系统、课程管理系统、单机考试系统、本地库存系统这种系统用户数量比较少,SQLite 完全可以胜任。

## SQLite 不适合什么?

SQLite 并不是“比MySQL 更好的数据库”。它们解决的问题不同。

例如:

1000 个人同时访问

大型Web 系统

MySQL / PostgreSQLSQLite 更适合:

一个程序

本地数据

SQLite可以总结成:SQLite 擅长“本地、轻量、嵌入式”;MySQL 擅长“服务器、多用户、高并发”。

## 安装准备流程

### 安装SQLite

直接使用官方SQLite 命令行工具。

准备:sqlite3(python 自带了)可以在终端执行:sqlite3如果看到:

SQLite version ...Enter ".help" for usage hints.sqlite>

### ✅不需要安装SQLite 数据库服务

SQLite 是无服务器的(Serverless),和MySQL、PostgreSQL 完全不同:

特性SQLiteMySQL/PostgreSQL独立服务进程❌不需要✅需要(mysqld/postgres)安装数据库服务❌不需要✅需要安装配置启动后台服务❌不需要✅systemctl start mysql配置用户/密码❌不需要✅需要设置监听端口❌不需要(无网络)✅3306/5432 端口连接方式直接读写文件通过网络连接

### 创建数据库

SQLite 数据访问层=================功能说明:

# 使用Python 标准库sqlite3 操作SQLite 数据库。

# 提供数据库连接方法。

# 提供数据库表结构初始化方法。

# 提供种子数据初始化方法。

5. 提供数据库统一就绪入口ensure_ready()。

数据库表结构:

- 具体DDL(CREATE TABLE)统一维护在schema.sql 文件中。

- 本文件不直接编写CREATE TABLE SQL,避免数据库结构分散在多个文件中。

数据库文件位置:

- 当前Python 文件所在目录下的yuejiao.db- schema.sql 与本文件位于同一目录。

注意:

- SQLite 数据库文件会在第一次连接时自动创建。

- 如果yuejiao.db 不存在,sqlite3.connect() 会创建一个新的空数据库。

- 因此,运行本项目时应确保使用的是正确的工作目录和数据库文件。

from __future__ import annotationsimport osimport sqlite3from datetime import datetime, timezoneBASE_DIR = os.path.dirname(os.path.abspath(__file__))DB_PATH = os.path.join(BASE_DIR, "yuejiao.db")里面写了数据的crud 等,数据表的创建删除等等后续直接执行该脚本SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")def get_db_path() -> str:

获取当前项目实际使用的SQLite 数据库路径。

返回:

str: yuejiao.db 的绝对路径。

说明:

其他模块如果需要知道数据库文件位置,应调用本方法,而不是自己重新拼接数据库路径。

return DB_PATHdef get_connection() -> sqlite3.Connection:

创建并返回一个SQLite 数据库连接。

返回:sqlite3.Connection:

SQLite 数据库连接对象。

配置:

# row_factory 设置为sqlite3.Row。

这样查询结果既可以通过下标访问:row[0]也可以通过字段名访问:

row["username"]

# 开启SQLite 外键约束。

SQLite 默认情况下不一定启用FOREIGN KEY,因此每次建立连接后都显式执行:PRAGMA foreign_keys = ON注意:

调用方负责在使用完成后关闭连接。

推荐使用:

with get_connection() as conn:

或者使用try/finally 确保连接关闭。

conn = sqlite3.connect(DB_PATH)conn.row_factory = sqlite3.Rowconn.execute("PRAGMA foreign_keys = ON")return conndef init_db() -> None:

初始化数据库表结构。

工作流程:

# 读取schema.sql。

# 创建数据库连接。

# 执行schema.sql 中的全部SQL。

# 提交事务。

# 关闭数据库连接。

说明:数据库表结构统一维护在schema.sql 中,因此修改表结构时主要修改schema.sql。

注意:schema.sql 中通常应该使用:

CREATE TABLE IF NOT EXISTS ...这样程序重复启动时不会因为表已经存在而报错。

schema = f.read()conn = get_connection()try:

conn.executescript(schema)conn.commit()finally:

conn.close()def row_to_dict(row: sqlite3.Row | None) -> dict | None:

将SQLite 查询结果sqlite3.Row 转换成普通Python 字典。

参数:row:

sqlite3.Row 对象。

如果没有查询到数据,可以传入None。

返回:dict:

查询结果对应的字典。

None:

当传入row 为None 时返回None。

示例:

row = conn.execute((1,)).fetchone()user = row_to_dict(row)最终结果类似:

...这个方法主要用于:

SQLite Row -> Python dict -> JSON/API 响应if row is None:

return Nonereturn {k: row[k] for k in row.keys()}def now_str() -> str:

获取当前UTC 时间,并转换为字符串。

返回格式:YYYY-MM-DD HH:MM:SS示例:

2026-08-31 01:30:00说明:

使用timezone.utc 统一使用UTC 时间,可以避免服务器部署在不同时区时产生时间混乱。

注意:

数据库中的CURRENT_TIMESTAMP 同样通常使用UTC 时间。

return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")def seed_if_empty() -> None:

初始化数据库演示/基础种子数据。

逻辑:

# 查询sys_user 表当前是否已经存在数据。

# 如果已经存在数据,则认为数据库已经初始化过,直接返回,不重复插入。

# 如果没有数据,则依次插入:

- 系统用户- 课程与项目- 活动与讲座- 意向客户- 学生成绩- 请假申请- 心理画像说明:该方法主要用于开发环境、演示环境快速生成基础数据。

注意,当前判断条件是:sys_user 中存在至少一条数据只要sys_user 不为空,就不会再次执行整个种子数据初始化。

conn = get_connection()try:

cur = conn.execute("SELECT COUNT(*) AS c FROM sys_user")if cur.fetchone()["c"] > 0:

return学生用户员工用户员工角色,例如:

- 普通员工- 领导当前使用"hash" 作为演示占位值。

正式生产环境应使用真正的密码哈希算法,例如bcrypt / Argon2 等,而不能保存明文密码。

users = [(None,),(None,),(None,),(),(),(),conn.executemany(INSERT INTO sys_user (username,password_hash,real_name,user_type,employee_role,department,contact_info)VALUES (?, ?, ?, ?, ?, ?, ?)users,)目标人群/学历要求courses = [(),(),(),(),(),(),(),(),(),conn.executemany(INSERT INTO course_project (project_name,category,description,target_audience)VALUES (?, ?, ?, ?)courses,)events = [(100,),(50,),(80,),conn.executemany(INSERT INTO event_lecture (event_name,event_type,start_time,location,max_participants)VALUES (?, ?, ?, ?, ?)events,)leads = [(4,),(4,),(4,),conn.executemany(INSERT INTO crm_lead (customer_name,contact_info,background_info,follow_up_history,status,owner_employee_id)VALUES (?, ?, ?, ?, ?, ?)leads,)学生用户在sys_user 表中的ID。

课程名称。

score:

学生成绩,允许使用小数。

所属学期。

scores = [(1, "英语", 88.5, "2026 春季"),(1, "数学", 76.0, "2026 春季"),(2, "英语", 92.0, "2026 春季"),conn.executemany(INSERT INTO student_score (student_id,course_name,score,semester)VALUES (?, ?, ?, ?)scores,)对应student_zhang。

对应emp_teacher。

当前状态为“待审批”。

conn.execute("""INSERT INTO student_admin_service (student_id,service_type,start_time,end_time,reason,status,approver_id)VALUES (1,)当前最新情绪标签。

情绪评分。

历史情绪记录。

conn.execute("""INSERT INTO student_psych_profile (student_id,latest_emotion_tag,emotion_score,emotion_history)VALUES (1,20,)conn.commit()finally:

conn.close()def ensure_ready() -> None:

确保数据库已经完成初始化并具备基础数据。

执行顺序:

第一步:

init_db()初始化数据库表结构。

第二步:

seed_if_empty()如果数据库没有用户数据,则写入种子数据。

项目启动时只需要调用:ensure_ready()即可完成数据库初始化。

init_db()seed_if_empty()ensure_ready()如果文件不存在,SQLite 会自动创建。

然后:.databases可以查看当前数据库。

# 千问大模型调用

要在代码中去调用大模型,访问大模型的api 接口百炼大模型平台:

https://bailian.console.aliyun.com/cn-beijing?spm=5176.12818093_47.resourceCenter.2.256e2cc91u0bMu&tab=model#/model

# -market

上面的api_key 要调用,考虑到安全问题,如何处理存储?

# 最优的方案是直接配置到系统的环境变量中

## 配置到环境变量中

## 调用代码

from openai import OpenAIimport osapi_base = "https://dashscope.aliyuncs.com/compatible-mode/v1"client = OpenAI(api_key=api_key,base_url=api_base,timeout=60.0,)while True:

question = input("\n 请输入你的问题:")if question == "exit":

breakresponse = client.chat.completions.create(model="qwen-plus",messages=[{"role": "user", "content": question}],)print("\n 模型回答:")print(response.choices[0].message.content)

# DeepSeek 的调用

# Deepseek

# 的api_key 的获取地址

https://platform.deepseek.com/api_keysfrom openai import OpenAIimport osclient = OpenAI(api_key=api_key,base_url="https://api.deepseek.com",timeout=60.0,)while True:

question = input("\n 请输入你的问题:")if question == "exit":

breakresponse = client.chat.completions.create(model="deepseek-flash",messages=[{"role": "user", "content": question}],)print("\n 模型回答:")print(response.choices[0].message.content)

# ChatGpt 的调用

# 同样要先取得api_key

# https://platform.openai.com/home

from openai import OpenAIimport os示例占位符EXAMPLE_API_KEY已脱敏非真实密钥 = "示例占位符EXAMPLE_API_KEY已脱敏非真实密钥"client = OpenAI(api_key=api_key,base_url="https://api.openai.com/v1",timeout=60.0,)while True:

question = input("\n 请输入你的问题:")if question == "exit":

breakresponse = client.chat.completions.create(model="gpt-5.1",messages=[{"role": "user", "content": question}],)print("\n 模型回答:")print(response.choices[0].message.content)

# 需要充值

# NL2SQL

在学习NL TO SQL 之前需要先掌握调用大模型,因为要调用大模型去转换。

帮我查询成绩超过80 的学生的信息---->SELECT

# FROM

# student

# WHERE score >80

--->执行转换出来的sql 得到结果。

NL2SQL 解决的是“程序员事先不知道客户到底想查什么”的问题。这是它真正有价值的地方。

## 传统业务系统为什么不需要NL2SQL?

比如做一个商城。程序员提前知道页面上有哪些功能:我的订单、待付款、待发货、已发货、退款订单

# 那么程序员直接写:SELECT *

# FROM

# order

WHERE user_id = ?;

或者:SELECT *FROM order sWHERE user_id = ? AND status = '待发货';

这时候使用NL2SQL:

# 用户:帮我查一下我的待发货订单

# LLM

# SQL

反而是脱裤子放屁。

# 因为:固定业务

- 程序员写SQL
- 最稳定
- 最安全
- 性能最好
这种场景没必要使用NL2SQL。

## 那NL2SQL 到底解决什么问题?

关键在于:用户的问题是“千变万化”的。

例如老板突然问:今年哪个城市的客户购买力最高?程序员可能没有提前写这个功能。

过了一会老板又问:过去三个月,购买过iPhone 的女性用户有多少?

再问:深圳地区30 岁以上客户,今年消费金额同比增长多少?

再问:哪些客户连续三个月都购买过我们的产品?

你会发现一个问题:程序员不可能提前把所有SQL 都写好。

## 这时候NL2SQL 才有价值

传统方式:

# 老板提出问题

# 找产品经理

# 产品经理分析

# 找程序员

# 程序员写SQL

# 测试

# 上线

# 老板看到结果

可能几个小时甚至几天。

NL2SQL:

老板:

今年哪个城市销售额最高?

# AI 生成SQL

# 数据库

# 结果

几秒钟。

## 所以真正的用户是谁?

# NL2SQL 的“用户”通常不是普通

C 端消费者。

更常见的是:

### 老板

今年销售额怎么样?

# 6.4.2

# 运营人员

昨天新增用户是多少?

### 数据分析师

过去90 天不同渠道的转化率是多少?

### 客服

这个客户过去一年买过什么?

# 6.4.5

# 销售

华东地区哪些客户最近3 个月没有下单?

### 产品经理

新用户次日留存率是多少?

这些人通常不会写SQL。

## 所以NL2SQL 和传统业务SQL 的区别

场景SQL 谁写SQL 是否固定是否适合NL2SQL用户登录程序员固定❌查询订单程序员固定❌商品详情程序员固定❌提交订单程序员固定❌老板临时查数据AI不固定✅数据分析AI不固定✅BI 智能问答AI不固定✅运营数据探索AI不固定✅企业数据问答AI不固定✅这个结论非常重要:NL2SQL 不是把所有SQL 都交给AI。而是:把“无法提前枚举的查询需求”交给AI。

# NL2SQL 案例项目

做一个:「终端版NL2SQL 智能查询器」,技术栈:

Python大模型API千问SQLiteNL2SQL为什么我推荐SQLite?

因为:

不需要安装MySQL

不需要启动数据库服务

不需要配置账号密码

一个.db 文件就是数据库

直接运行Python 即可整个项目:

nl2sql-demo/nl2sql.pydatabase.pyschema.pyprompt.pysecurity.pydemo.db

## 第一步:准备测试数据库

创建:

import sqlite3def create_database():

conn = sqlite3.connect("demo.db")conn.execute("""CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY,username TEXT,age INTEGER,gender TEXT,city TEXT)conn.execute("""CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY,user_id INTEGER,product_name TEXT,amount REAL,order_date TEXT)conn.executemany(INSERT INTO users(username, age, gender, city)VALUES (?, ?, ?, ?)("张三", 20, "男", "北京"),("李四", 25, "女", "上海"),("王五", 30, "男", "北京"),("赵六", 28, "女", "广州"),("孙七", 35, "男", "上海"),)conn.executemany(INSERT INTO orders(user_id, product_name, amount, order_date)VALUES (?, ?, ?, ?)(1, "iPhone", 6999, "2026-01-10"),(2, "MacBook", 12999, "2026-02-11"),(3, "iPhone", 7999, "2026-03-12"),(4, "Huawei", 5999, "2026-04-13"),(5, "MacBook", 13999, "2026-05-14"),)conn.commit()conn.close()if __name__ == "__main__":

create_database()执行:python database.py得到:demo.db

## 第二步:最简单的NL2SQL

第一版甚至不要考虑安全、RAG、自动修复。先理解最核心的:

自然语言

LLM

SQL代码:

from openai import OpenAIimport osapi_base = "https://dashscope.aliyuncs.com/compatible-mode/v1"Qwen 的API Key指定API 请求发送到阿里云百炼,而不是OpenAI 官方服务器。

请求超时时间设置为60 秒。

client = OpenAI(api_key=api_key,base_url=api_base,timeout=60.0,)def generate_sql(question):

根据用户输入的自然语言问题,调用大模型生成对应的SQLite SQL。

参数:

question:用户输入的问题,例如:

返回:

大模型生成的SQL 字符串prompt = f"""你是一个专业的SQL 专家。

数据库有两张表。

users:

- id- username- age- gender- cityorders:

- id- user_id- product_name- amount- order_date请把用户的问题转换成SQLite SQL。

用户问题:

要求:

# 只返回SQL

# 不要解释

# 只允许SELECT

response = client.chat.completions.create(model="qwen-plus", messages=[{"role": "user", "content": prompt}])return response.choices[0].message.contentimport sqlite3def execute_sql(sql):

执行大模型生成的SQL。

参数:

sql:需要执行的SQL 字符串返回:

columns:查询结果的字段名称rows:查询结果的数据conn = sqlite3.connect("demo.db")cursor = conn.cursor()cursor.execute(sql)(1, "张三", 25, "男", "北京"),(2, "李四", 30, "女", "上海")rows = cursor.fetchall()columns = [description[0] for description in cursor.description]conn.close()return columns, rowswhile True:

例如:请输入你的问题:查询所有年龄大于20 岁的用户question = input("\n 请输入你的问题:")if question == "exit":

breaksql = generate_sql(question)print("\n 生成SQL:")print(sql)columns, rows = execute_sql(sql)print("\n 查询结果:")print(columns)for row in rows:

print(row)(myenv) PS D:\projects\项目阶段\SQLlite&NL2SQL\NL2SQL> python.\nl2sql.py请输入你的问题:查询所有用户生成SQL:

SELECT * FROM users;

请输入你的问题:查询所有用户的姓名生成SQL:

SELECT username FROM users;

请输入你的问题:查询学生的年龄生成SQL:

SELECT age FROM users;

运行:python nl2sql.py学生输入:请输入你的问题:查询北京年龄大于25 岁的用户AI:SELECT *FROM usersWHERE city = '北京'AND age > 25;

这样整个NL2SQL 就跑起来了:

用户问题

LLM

SQL

SQLite

查询结果如果有100 张数据表此时怎么解决?

# 查询所有表的信息之后作为变量拼接到prompt

## Schema

如果数据库有:

# users

# orders

# products

# order_items

# customers

# employees

...几十张表怎么办?不能把所有东西都硬编码在Prompt。所以我们开始学习:Schema,让Python 自动读取数据库。

def get_schema():

conn = sqlite3.connect("demo.db")cursor = conn.cursor()cursor.execute("""SELECT nameFROM sqlite_masterWHERE type='table'tables = cursor.fetchall()schema = ""for table in tables:

table_name = table[0]cursor.execute(f"PRAGMA table_info({table_name})")columns = cursor.fetchall()schema += f"\n 表:{table_name}\n"for column in columns:

column_name = column[1]column_type = column[2]schema += f"conn.close()return schemaprint(get_schema())

# 得到:表:users

# id INTEGER

# username TEXT

# age INTEGER

# gender TEXT

# city TEXT

# 表:orders

# id INTEGER

# user_id INTEGER

# product_name TEXT

# amount REAL

# order_date TEXT

## 动态Prompt

以前:

prompt = """users(...)orders(...)现在:

schema = get_schema()prompt = f"""你是一个SQL 专家。

数据库结构:

用户问题:

请生成SQLite SQL。

只允许SELECT。

这一步非常重要。

理解:

# 数据库

# 读取Schema

# Prompt

# LLM

# SQL

# JOIN 关系

仅仅知道:

# users.id

# orders.user_id

模型未必一定理解关系。

所以增加:

表关系:

users.id = orders.user_id表之间的关系:

users.id = orders.user_id测试:查询张三买过什么商品?

期望:SELECT o.product_name FROM users u JOIN orders oON u.id = o.user_idWHERE u.username = '张三';

## SQL 安全

# 一个问题:删除所有用户

# AI 可能生成:DELETE

# FROM

users; 如果直接执行:数据库没了。

# 此时可以对生成的sql 语句进行校验

所以增加:

def validate_sql(sql):

sql = sql.strip().lower()if not sql.startswith("select"):

raise ValueError("只允许执行SELECT SQL")dangerous = ["delete", "update", "insert", "drop", "alter", "truncate"]for keyword in dangerous:

if keyword in sql:

raise ValueError(f"SQL 包含危险操作:{keyword}")大模型生成的sql 是否会出错?

- 肯定有风险
出错了怎么解决?

- 程序运行报错,会有Error 信息
# try

# 执行的代码

# Exception

# e

error= e

# 把用户的问题+

# 原始的prompt + error

----->再次调用大模型

# 让大模型重新生成新的sql

---->再执行---->再调用如果超过3 次都没有得到正确的sql 此时记录到日志文件交给人工处理代码实现你们来晚上的作业。

## 自动修复

故意让模型产生错误:SELECT * FROM user WHERE city = '北京';

# 数据库报错:no such table: user

捕获:

try:

columns, rows = execute_sql(sql)except Exception as e:

print("SQL 执行失败:")print(e)然后把:

# 用户问题

# +

# 错误SQL

# +

# 数据库错误

# +

# Schema

重新发送给AI。

def fix_sql(question,sql,error,

# schema

):

prompt = f"""你是SQL 调试专家。

用户问题:

原始SQL:

数据库错误:

数据库Schema:

请修复SQL。

要求:

# 只返回SELECT

# 不要解释

# 必须使用Schema 中存在的表和字段

return call_llm(prompt)形成:

# 生成SQL

# 执行

# 报错

# LLM 分析错误

# 修复SQL

# 再次执行

## 让AI 解释查询结果

到这里我们已经:

# 自然语言

# SQL

# 数据库

# 结果

再增加:

# 结果

# LLM

# 自然语言

# 例如查询:查询每个城市的销售额

数据库:

# 北京14998

# 上海26998

# 广州5999

交给LLM,用户问题:查询每个城市的销售额SQL 结果:

# 北京:14998

# 上海:26998

# 广州:5999

请用自然语言总结结果。

AI:

上海销售额最高,为26998 元;

北京销售额为14998 元;

广州销售额为5999 元。
