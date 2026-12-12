# 练习与章节考试演示课件

在项目根目录使用已配置的本地开发库运行以下命令。已有表结构需先完成项目迁移。

~~~powershell
.\.venv\Scripts\python.exe -m scripts.seed --materials-only
~~~

该命令补齐缺失的目录课程、章节和课时。相同 ID 的已有课时会保留，改过 JSON 后可在空测试库验证新内容。命令不写购课记录，学员端仍按已有购课权限展示。

每门新课包含一节 60 分钟的综合练习，时长仅用于联调。目录快照的总时长和课时数独立保留。样例不含视频文件。练习读取 courseDocument 对应的 video.content_md，章节考试使用标题和 summary。

| 课程与文件 | 课时主题 |
| --- | --- |
| [第五模块: Transformer热身赛](../../e2e/fixtures/mbz_sample_videos.json) | 组员一原样例（8 节） |
| [第八模块：国产大模型算力架构设计](2014626224582877186/chapter-01.json) | 推理显存预算与批处理 |
| [第九模块：杏林知识图谱](2033791137406443522/chapter-01.json) | 知识图谱的实体对齐和两跳查询 |
| [第十模块：大模型微调技术](2047312790451048449/chapter-01.json) | LoRA 低秩更新与训练评估 |
| [大模型工程化落地算法引擎](2082005650240622594/chapter-01.json) | RAG 召回、重排与证据评估 |
| [第十一模块：LangChain与Agent全栈实战](2033792899345473538/chapter-01.json) | Agent 工具编排与停止条件 |
| [JavaSE 第一部分](1473766052560158722/chapter-01.json) | 数组遍历与有效成绩统计 |
| [JavaSE 第二部分](1473766052782456834/chapter-01.json) | 封装、静态成员与方法重载 |
| [JavaSE 第三部分](1473766052836982786/chapter-01.json) | 接口多态与异常边界 |
| [JavaSE 第四部分](1473766052883120130/chapter-01.json) | 字符流与集合计数 |
| [JavaSE第五部分](1473766052925063170/chapter-01.json) | 装饰器、代理与接口组合 |
| [JavaSE第六部分](1473766052967006210/chapter-01.json) | 有序数组与二分查找 |
| [SpringBoot精讲(孙老师第2版本)](1592816960908980226/chapter-01.json) | 自动配置与构造器注入 |
| [Git版本控制工具](1594643464903094273/chapter-01.json) | 工作区、暂存区与提交历史 |
| [Elasticsearch技术](1599714081352347650/chapter-01.json) | 倒排索引与组合搜索 |
| [分布式微服务项目](1623874467156619265/chapter-01.json) | 跨服务事件与幂等消费 |
| [Spring+SpringMVC+SSM项目](1634784102478721025/chapter-01.json) | Spring MVC 请求分派与 MyBatis 参数绑定 |
| [Linux实操精讲](1653295704915972097/chapter-01.json) | 文件路径、管道与文本统计 |
| [MYSQL技术](1928275357156421633/chapter-01.json) | 连接、分组与零记录统计 |
| [Redis技术精讲](1473767671121092610/chapter-01.json) | Redis 集合、排行与过期策略 |
| [JDBC技术精讲(最新版本)](1473767670588416001/chapter-01.json) | JDBC 参数查询与资源生命周期 |
| [JavaScript其他框架](1473767670710050817/chapter-01.json) | ECharts 类目轴与数据更新 |
| [SpringBoot实战项目（物业管理系统）](1473767670965903362/chapter-01.json) | 物业报修工单的状态流转 |
| [SpringSecurity框架](1473767671007846402/chapter-01.json) | Spring Security 身份与授权规则 |
| [SpringCloud微服务开发](1473767671158841346/chapter-01.json) | 服务发现、负载均衡与超时预算 |
| [VueJS深度讲解](1486870786752380930/chapter-01.json) | Vue 响应式筛选与列表标识 |
| [RabbitMQ消息中间件(最新版本)](1486876139040800770/chapter-01.json) | RabbitMQ 路由与消费确认 |
| [Docker实战分析](1486879150530101250/chapter-01.json) | Docker 镜像构建与数据卷 |
| [每章作业详解](1507211985778499586/chapter-01.json) | 作业拆解与边界测试 |
| [HTML +CSS基础（最新版本）](1516829606630928386/chapter-01.json) | 语义化卡片与响应式网格 |
| [JavaScript+jQuery(最新版)](1517831806391955457/chapter-01.json) | 事件冒泡与 jQuery 委托 |
| [JSP+Servlet 技术（最新版）](1528585827788623874/chapter-01.json) | Servlet 请求转发与 JSP 视图 |
