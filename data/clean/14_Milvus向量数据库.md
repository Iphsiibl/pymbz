# 14_Milvus向量数据库

# Milvus 快速入门

Milvus 是一个专门用于向量存储与检索的数据库(Vector Database),是开源系统,它解决的核心问题是:如何在海量向量数据中快速找到与目标向量最相似的数据。

简单来说:Milvus = 面向AI 应用的高性能搜索引擎。

它主要解决以下几个问题:

## 解决海量向量数据存储问题

Milvus 可以直接存储:

文本Embedding 向量;

图片特征向量;

视频特征向量;

音频特征向量;

用户兴趣向量等。

例如:

商品信息商品名称:

转换:[0.123,0.456,...,0.789]

# 存入Milvus

之后可以通过向量快速找到相似商品。

## 解决大规模相似搜索效率问题

Milvus 内部使用各种向量索引算法,例如:

# HNSW

# IVF_FLAT

# IVF_SQ8

# DiskANN

通过建立索引,将搜索范围从:

1000 万个数据

逐个比较优化为:

1000 万个数据

索引快速定位候选区域

返回最相似的几十个结果大幅提升查询速度。

## 解决AI 知识库检索问题

目前很多企业使用大语言模型构建知识库问答系统。

典型流程:

用户问题

Embedding 模型

生成问题向量

Milvus 搜索相似文档

返回相关知识

大模型生成答案例如企业内部知识库:

员工:“公司的报销流程是什么?”Milvus、找到:《员工费用报销管理制度.pdf》然后交给大模型生成答案。

# 常见的向量数据库

向量数据库特点常见使用场景Chroma简单、轻量,适合快速开发学习、Demo、小型RAGMilvus/MilvusLite 专业向量数据库,性能和扩展性强大规模RAG、生产环境Qdrant简洁、现代,过滤能力比较好RAG、语义搜索Weaviate功能丰富,支持混合搜索RAG、知识库FAISSFacebook 开源,向量检索性能强本地检索、实验、研究

# 安装Milvus

Milvus 提供了三种安装方式。分别是是

Milvus Lite:轻量级,适合学习,所以一般不怎么用(需要快速验证想法的时候),因为轻量意味着功能有阉割,有一定的局限性。不推荐

Milvus Standalone:单机部署,Standalone 就是单机的意思。是完整版向量数据库,功能没阉割。可用于测试和生产环境。

推荐

Milvus Distributed:分布式向量数据库,可以理解为集群部署。推荐

## 怎么安装呢?

部署方式参考官方文档:https://milvus.io/docs/zh/install_standalone-docker.md这里重点介绍Milvus Standalone(单机部署)。根据官方文档介绍,单机部署既可以在Linux 上部署,也可以在Windows 上部署。

公司内部肯定使用Linux 部署4. Milvus 的部署(windows)说明:只要用Milvus 2.x,就必须同时部署元数据存储(etcd/MySQL)和对象存储(MinIO),这是由其架构设计决定的,没有例外。

## 第一步创建专门目录

在宿主机上创建一个专门的目录(比如milvus-docker),用于存放配置文件和数据

## 创建docker-compose.yml

先在上一步的目录路径下创建一个docker-compose.txt 文件,然后将下面命令(配置文件docker-compose.yml)复制进去,保存并关闭,然后改变文件的后缀名为yml。

# 配置文件docker-compose.yml

services:

etcd:

container_name: milvus-etcdimage: quay.io/coreos/etcd:v3.5.18environment:

- ETCD_AUTO_COMPACTION_MODE=revision- ETCD_AUTO_COMPACTION_RETENTION=1000- ETCD_QUOTA_BACKEND_BYTES=4294967296- ETCD_SNAPSHOT_COUNT=50000volumes:

- ${DOCKER_VOLUME_DIRECTORY:-.}/volumes/etcd:/etcdcommand:

- etcd- -advertise-client-urls=http://etcd:2379- -listen-client-urls=http://0.0.0.0:2379- --data-dir- /etcdhealthcheck:

test: ["CMD", "etcdctl", "endpoint", "health"]interval: 30stimeout: 20sretries: 3networks:

- milvus-networkminio:

container_name: milvus-minioimage: minio/minio:RELEASE.2024-05-28T17-19-04Zenvironment:

MINIO_ACCESS_KEY: minioadminMINIO_SECRET_KEY: minioadminports:

- "9101:9001"- "9100:9000"volumes:

- ${DOCKER_VOLUME_DIRECTORY:-.}/volumes/minio:/minio_datacommand:

- minio- server- /minio_data- --console-address- ":9001"healthcheck:

test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]interval: 30stimeout: 20sretries: 3networks:

- milvus-networkstandalone:

container_name: milvus-standaloneimage: milvusdb/milvus:v2.6.1command:

- milvus- run- standalonesecurity_opt:

- seccomp:unconfinedenvironment:

MINIO_REGION: us-east-1ETCD_ENDPOINTS: etcd:2379MINIO_ADDRESS: minio:9000volumes:

- ${DOCKER_VOLUME_DIRECTORY:-.}/volumes/milvus:/var/lib/milvushealthcheck:

test: ["CMD", "curl", "-f", "http://localhost:9091/healthz"]interval: 30sstart_period: 90stimeout: 20sretries: 3ports:

- "19530:19530"- "9091:9091"depends_on:

- etcd- minionetworks:

- milvus-networkattu:

image: zilliz/attu:latestcontainer_name: atturestart: alwaysdepends_on:

- standaloneenvironment:

- MILVUS_ADDRESS=standalone:19530ports:

- "8900:3000"networks:

- milvus-networknetworks:

milvus-network:

driver: bridgename: milvus

## 在终端切换到docker-compose.yml 的路径下

进入到docker 的终端,执行以下命令

# cd F:\milvus-docker

### 第四步执行命令docker-compose up -d

# 执行命令docker-compose up -d

# 等待安装完成

命令执行后说明:

Docker 会自动拉取所需镜像(etcd、minio、milvus),首次启动可能需要几分钟(取决于网络速度);

启动完成后,执行docker compose ps 可查看服务状态,所有服务的State 应为Up(健康检查可能需要等1-2分钟才会显示healthy)。

## 查看部署结果

可视化查看:关闭终端窗口,从Containers 进入查看组件部署情况

# 命令查看:docker compose ps

## 查看minioWebUI

# http://localhost:9101/

# 账号密码:minioadmin

# milvus-etcd

# milvus-minio

# milvus-standalone

# attu

## 进入Milvus 的控制台管理界面

浏览器访问:

# http://你的服务器IP:8900

# http://localhost:8900

## 之后进入了管理界面

## 创建连接

# 账号是root 密码默认是

# Milvus

## 连接成功之后会看到如下界面

## 创建数据库

## 创建数据表

# 但是我们不在上面去创建connections 而是通过代码去实现

# 4.12

优化1:限制内存(防止把机器撑爆)在standalone 里加:

deploy:

resources:

limits:

memory: 4G防止:

# Milvus 把服务器吃满

# 导致系统卡死

# 你的docker 出问题

- 可能是硬件,使用虚拟机的方式在Linux 中使用docker
- 直接使用远程服务器
- 使用同桌的
# ip

# 地址

可以在他的服务器上创建自己的数据库。

# 代码操作数据

6.1 创建集合(创建数据表)

# 01_create_collection.py

# 创建数集合

from pymilvus import MilvusClient, DataTypeclient = MilvusClient(uri="http://localhost:19530", token="root:Milvus", db_name="default")collection_name = "course_knowledge"if client.has_collection(collection_name):

client.drop_collection(collection_name)schema = client.create_schema(auto_id=False, enable_dynamic_field=False)schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=1000)schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=100)schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=4)client.create_collection(collection_name=collection_name, schema=schema)print("Collection 创建成功!")print("Collection 名称:", collection_name)

## 插入数据

# 02_insert_data.py

from pymilvus import MilvusClient, DataTypeclient = MilvusClient(uri="http://localhost:19530", token="root:Milvus", db_name="default")collection_name = "course_insert_demo"if client.has_collection(collection_name):

client.drop_collection(collection_name)schema = client.create_schema(auto_id=False, enable_dynamic_field=False)schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=1000)schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=100)schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=4)client.create_collection(collection_name=collection_name, schema=schema)data = [result = client.insert(collection_name=collection_name, data=data)print("数据插入成功!")print("插入数量:", result["insert_count"])print("插入ID:", result["ids"])注意:增加数据之后要点击loaded(在页面点击)才能看到数据

## 查询数据

# 03_query_data.py

# 查询数据

from pymilvus import MilvusClient, DataTypeclient = MilvusClient(uri="http://localhost:19530",token="root:Milvus",db_name="default",)collection_name = "course_query_demo"if client.has_collection(collection_name):

client.drop_collection(collection_name)schema = client.create_schema(auto_id=False, enable_dynamic_field=False)schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=1000)schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=100)schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=4)client.create_collection(collection_name=collection_name, schema=schema)data = [client.insert(collection_name=collection_name, data=data)A = [1, 2, 3, 4]B = [2, 3, 4, 5]index_params = client.prepare_index_params()index_params.add_index(field_name="vector",index_type="AUTOINDEX",比如HNSW、IVF 等metric_type="L2",COSINE 均可)client.create_index(collection_name=collection_name, index_params=index_params)client.load_collection(collection_name=collection_name)result = client.query(collection_name=collection_name,filter="id >= 0",id>=0output_fields=["id", "content", "category"],)print("查询结果:")for item in result:

print("--------------------")print("ID:", item["id"])print("内容:", item["content"])print("分类:", item["category"])

## 条件查询数据

# 04_filter_query.py

# 条件查询

from pymilvus import MilvusClient, DataTypeclient = MilvusClient(uri="http://localhost:19530",token="root:Milvus",db_name="milvus_923",)collection_name = "course_filter_demo"if client.has_collection(collection_name):

client.drop_collection(collection_name)schema = client.create_schema(auto_id=False, enable_dynamic_field=False)schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=1000)schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=100)schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=4)client.create_collection(collection_name=collection_name, schema=schema)data = [client.insert(collection_name=collection_name, data=data)index_params = client.prepare_index_params()index_params.add_index(field_name="vector",index_type="AUTOINDEX",metric_type="L2",)client.create_index(collection_name=collection_name, index_params=index_params)client.load_collection(collection_name=collection_name)result = client.query(collection_name=collection_name,filter='category == "Milvus"orid >= 0',output_fields=["id", "content", "category"],)print("Milvus 分类的数据:")for item in result:

print("--------------------")print("ID:", item["id"])print("内容:", item["content"])print("分类:", item["category"])

## 相似度搜索

# 05_vector_search.py

向量数据库的核心作用就是要做相似度搜索,要把问题转换成向量然后把这个向量和数据库中的向量做相似度计算。

from pymilvus import MilvusClient, DataTypeclient = MilvusClient(uri="http://localhost:19530",token="root:Milvus",db_name="milvus_923",)collection_name = "course_search_demo"if client.has_collection(collection_name):

client.drop_collection(collection_name)schema = client.create_schema(auto_id=False, enable_dynamic_field=False)schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=1000)schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=100)schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=4)index_params = client.prepare_index_params()index_params.add_index(field_name="vector",index_type="AUTOINDEX",metric_type="L2",)client.create_collection(collection_name=collection_name,schema=schema,index_params=index_params,)data = [client.insert(collection_name=collection_name, data=data)client.load_collection(collection_name=collection_name)query_vector = [0.10, 0.20, 0.30, 0.40]result = client.search(collection_name=collection_name,data=[query_vector],limit=3,output_fields=["id", "content", "category"],search_params={"metric_type": "L2"},consistency_level="Strong",)print("向量搜索结果:")print(f"查询向量:{query_vector}\n")因为:data=[query_vector],这里的data,是一个列表,里面可以有多组查询向量

# 每组查询向量又会召回自己的多个搜索结果向量

# 所以用了两层循环

# 所以代码可以改为

for rank, hit in enumerate(result[0], start=1):

print("--- 搜索结果---", result)for hits in result:

for rank, hit in enumerate(hits, start=1):

print(f"--- 第{rank} 名---")print("ID:", hit["id"])print("距离:", hit["distance"])print("内容:", hit["entity"]["content"])print("分类:", hit["entity"]["category"])

# 注意:在代码查询的时候

如果在查询之前新增加了数据,那这些数据保存到数据库需要时间。

在没有保存成功之前是查询不到的。

四个一致性级别详解(扩展)Strong(强一致性)这是最严格的级别。任何读取操作都能立刻看到在此之前所有已提交的写入结果。你用它来解决“刚插入就查不到”的问题,代价是查询可能需要等待数据同步完成,延迟相对较高。

Bounded(有界陈旧性)这是Milvus 的默认级别。它允许读取操作看到的数据有一定延迟,默认容忍的时间窗口是5 秒。也就是说,查询结果可能不是最新的,但最多只旧5 秒。它在数据新鲜度和查询性能之间提供了一个平衡,适合大多数生产场景。

Session(会话一致性)这个级别保证:在同一个客户端会话中,你一定能读到自己之前写入的数据。但是,其他客户端会话的写入,你可能无法立刻看到。这适合那些需要“读己之所写”但能容忍看不到别人最新写入的单客户端场景。

Eventually(最终一致性)这是最弱的级别,不提供任何数据新鲜度保证。查询节点会直接返回本地现有的数据,无论它是否是最新的。

它的优势是查询延迟最低、性能最佳,但代价是可能读到较旧的数据。适合对数据实时性要求不高的离线分析或高吞吐量场景。

## 更新数据

# 06_update_data.py

from pymilvus import MilvusClient, DataTypeclient = MilvusClient(uri="http://localhost:19530",token="root:Milvus",db_name="default",)collection_name = "course_upsert_demo"if client.has_collection(collection_name):

client.drop_collection(collection_name)schema = client.create_schema(auto_id=False, enable_dynamic_field=False)schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=1000)schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=100)schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=4)index_params = client.prepare_index_params()index_params.add_index(field_name="vector",index_type="AUTOINDEX",metric_type="L2",)client.create_collection(collection_name=collection_name,schema=schema,index_params=index_params,)data = [client.insert(collection_name=collection_name, data=data)client.load_collection(collection_name=collection_name)result = client.query(collection_name=collection_name,filter="id == 1",output_fields=["id", "content", "category"],consistency_level="Strong",)print("更新前:")for item in result:

print(f"ID={item['id']} | 内容={item['content']} | 分类={item['category']}")new_data = [client.upsert(collection_name=collection_name, data=new_data)client.load_collection(collection_name=collection_name)result = client.query(collection_name=collection_name,filter="id == 1",output_fields=["id", "content", "category"],consistency_level="Strong",)print("\n 更新后:")for item in result:

print(f"ID={item['id']} | 内容={item['content']} | 分类={item['category']}")

## 删除数据

# 07_delete_data.py

from pymilvus import MilvusClient, DataTypeclient = MilvusClient(uri="http://localhost:19530",token="root:Milvus",db_name="default",)collection_name = "course_delete_demo"if client.has_collection(collection_name):

client.drop_collection(collection_name)schema = client.create_schema(auto_id=False, enable_dynamic_field=False)schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=1000)schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=100)schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=4)index_params = client.prepare_index_params()index_params.add_index(field_name="vector",index_type="AUTOINDEX",metric_type="L2",)client.create_collection(collection_name=collection_name,schema=schema,index_params=index_params,)data = [client.insert(collection_name=collection_name, data=data)client.load_collection(collection_name=collection_name)result = client.query(collection_name=collection_name,filter="id >= 0",output_fields=["id", "content", "category"],consistency_level="Strong",)print("删除前:")for item in result:

print(f"ID={item['id']} | 内容={item['content']} | 分类={item['category']}")client.delete(collection_name=collection_name, filter="id == 2")client.flush(collection_name=collection_name)result = client.query(collection_name=collection_name,filter="id >= 0",output_fields=["id", "content", "category"],)print("\n 删除后:")for item in result:

print(f"ID={item['id']} | 内容={item['content']} | 分类={item['category']}")7. HNSW 索引(了解)索引主要用于提升检索的速度,这一点和其他数据库也是一样的,而且索引有很多种。

# 通过代码感受使用索引之前和之后的查询速度

import timeimport numpy as npfrom pymilvus import MilvusClient, DataTypeclient = MilvusClient(uri="http://localhost:19530",token="root:Milvus",db_name="default",)NUM_VECTORS = 100_000DIMENSION = 128TOP_K = 10TEST_ROUNDS = 100测试的轮数BATCH_SIZE = 5_000COLLECTION_NAME = "benchmark_vector"HNSW_M = 16每个节点最大的连接数HNSW_EF_CONSTRUCTION = 200HNSW_EF = 100print("=" * 70)print("1. 生成10 万个向量")print("=" * 70)np.random.seed(42)vectors = np.random.random((NUM_VECTORS, DIMENSION)).astype(np.float32)ids = np.arange(NUM_VECTORS, dtype=np.int64)print(f"向量数量:{NUM_VECTORS:,}")print(f"向量维度:{DIMENSION}")print(f"数据大小:" f"{vectors.nbytes / 1024 / 1024:.2f} MB")query_vector = np.random.random(DIMENSION).astype(np.float32)print("Query 已生成")def create_schema():

schema = client.create_schema(auto_id=False,enable_dynamic_field=False,)schema.add_field(field_name="id",datatype=DataType.INT64,is_primary=True,)schema.add_field(field_name="vector",datatype=DataType.FLOAT_VECTOR,dim=DIMENSION,)return schemadef insert_vectors(collection_name):

print()print(f"开始向{collection_name} 插入数据...")insert_start = time.perf_counter()for start in range(0, NUM_VECTORS, BATCH_SIZE):

end = min(start + BATCH_SIZE, NUM_VECTORS)batch_data = [client.insert(collection_name=collection_name, data=batch_data)print(f"已插入:" f"{end:,}/{NUM_VECTORS:,}")insert_end = time.perf_counter()insert_time = insert_end - insert_startprint(f"插入耗时:" f"{insert_time:.3f} 秒")def flat_search():

return client.search(collection_name=COLLECTION_NAME,data=[query_vector.tolist()],limit=TOP_K,anns_field="vector",search_params={"metric_type": "L2", "params": {}},)def hnsw_search():

return client.search(collection_name=COLLECTION_NAME,data=[query_vector.tolist()],limit=TOP_K,anns_field="vector",search_params={"metric_type": "L2", "params": {"ef": HNSW_EF}},)def benchmark_search(search_function):

print("开始预热...")for _ in range(10):

search_function()print("预热完成")times = []print(f"开始正式测试" f"{TEST_ROUNDS} 次...")for i in range(TEST_ROUNDS):

start = time.perf_counter()search_function()end = time.perf_counter()elapsed_ms = (end - start) * 1000times.append(elapsed_ms)avg = np.mean(times)p50 = np.percentile(times, 50)p95 = np.percentile(times, 95)p99 = np.percentile(times, 99)minimum = np.min(times)maximum = np.max(times)return {print()print()print("=" * 70)print("第一阶段:FLAT 暴力搜索")print("=" * 70)if client.has_collection(COLLECTION_NAME):

print(f"发现旧Collection,删除:" f"{COLLECTION_NAME}")client.drop_collection(COLLECTION_NAME)schema = create_schema()index_params = client.prepare_index_params()index_params.add_index(field_name="vector", index_type="FLAT", metric_type="L2", params={})client.create_collection(collection_name=COLLECTION_NAME, schema=schema, index_params=index_params)print("FLAT Collection 创建完成")insert_vectors(COLLECTION_NAME)print("Flush 数据...")client.flush(collection_name=COLLECTION_NAME)print("加载FLAT Collection...")client.load_collection(collection_name=COLLECTION_NAME)print("FLAT Collection 加载完成")print()print("开始FLAT 搜索测试...")flat_result = benchmark_search(flat_search)print()print("FLAT 测试完成")print(f"平均:{flat_result['avg']:.3f} ms")print(f"P50 :{flat_result['p50']:.3f} ms")print(f"P95 :{flat_result['p95']:.3f} ms")print(f"P99 :{flat_result['p99']:.3f} ms")print(f"最小:{flat_result['min']:.3f} ms")print(f"最大:{flat_result['max']:.3f} ms")print()print("=" * 70)print("删除FLAT Collection")print("=" * 70)client.release_collection(collection_name=COLLECTION_NAME)client.drop_collection(collection_name=COLLECTION_NAME)print("FLAT Collection 已删除")print()print()print("=" * 70)print("第二阶段:HNSW")print("=" * 70)schema = create_schema()index_params = client.prepare_index_params()index_params.add_index(field_name="vector",index_type="HNSW",metric_type="L2",params={"M": HNSW_M, "efConstruction": HNSW_EF_CONSTRUCTION},)client.create_collection(collection_name=COLLECTION_NAME, schema=schema, index_params=index_params)print("HNSW Collection 创建完成")insert_vectors(COLLECTION_NAME)print()print("Flush 数据...")client.flush(collection_name=COLLECTION_NAME)print("加载HNSW Collection...")client.load_collection(collection_name=COLLECTION_NAME)print("HNSW Collection 加载完成")print()print("开始HNSW 搜索测试...")hnsw_result = benchmark_search(hnsw_search)print()print("HNSW 测试完成")print(f"平均:{hnsw_result['avg']:.3f} ms")print(f"P50 :{hnsw_result['p50']:.3f} ms")print(f"P95 :{hnsw_result['p95']:.3f} ms")print(f"P99 :{hnsw_result['p99']:.3f} ms")print(f"最小:{hnsw_result['min']:.3f} ms")print(f"最大:{hnsw_result['max']:.3f} ms")print()print()print("=" * 70)print("最终对比")print("=" * 70)print()print(f"数据量:" f"{NUM_VECTORS:,}")print(f"向量维度:" f"{DIMENSION}")print(f"Top K:" f"{TOP_K}")print(f"测试次数:" f"{TEST_ROUNDS}")print()print("-" * 70)print(f"{'指标':<15}" f"{'FLAT':>15}" f"{'HNSW':>15}")print("-" * 70)print(f"{'平均':<15}" f"{flat_result['avg']:>12.3f} ms" f"{hnsw_result['avg']:>12.3f} ms")print(f"{'P50':<15}" f"{flat_result['p50']:>12.3f} ms" f"{hnsw_result['p50']:>12.3f} ms")print(f"{'P95':<15}" f"{flat_result['p95']:>12.3f} ms" f"{hnsw_result['p95']:>12.3f} ms")print(f"{'P99':<15}" f"{flat_result['p99']:>12.3f} ms" f"{hnsw_result['p99']:>12.3f} ms")print(f"{'最小':<15}" f"{flat_result['min']:>12.3f} ms" f"{hnsw_result['min']:>12.3f} ms")print(f"{'最大':<15}" f"{flat_result['max']:>12.3f} ms" f"{hnsw_result['max']:>12.3f} ms")print("-" * 70)speedup = flat_result["avg"] / hnsw_result["avg"]print()print(f"平均搜索耗时加速:" f"{speedup:.2f} 倍")print()print("=" * 70)print("实验完成")print("=" * 70)======================================================================

# 生成10 万个向量

======================================================================向量数量:100,000向量维度:128数据大小:48.83 MBQuery 已生成======================================================================第一阶段:FLAT 暴力搜索======================================================================FLAT Collection 创建完成开始向benchmark_vector 插入数据...已插入:5,000/100,000已插入:10,000/100,000已插入:15,000/100,000已插入:20,000/100,000已插入:25,000/100,000已插入:30,000/100,000已插入:35,000/100,000已插入:40,000/100,000已插入:45,000/100,000已插入:50,000/100,000已插入:55,000/100,000已插入:60,000/100,000已插入:65,000/100,000已插入:70,000/100,000已插入:75,000/100,000已插入:80,000/100,000已插入:85,000/100,000已插入:90,000/100,000已插入:95,000/100,000已插入:100,000/100,000插入耗时:2.711 秒Flush 数据...加载FLAT Collection...FLAT Collection 加载完成开始FLAT 搜索测试...开始预热...预热完成开始正式测试100 次...FLAT 测试完成平均:60.418 msP50 :59.286 msP95 :76.125 msP99 :82.676 ms最小:47.510 ms最大:86.257 ms======================================================================删除FLAT Collection======================================================================FLAT Collection 已删除======================================================================第二阶段:HNSW======================================================================HNSW Collection 创建完成开始向benchmark_vector 插入数据...已插入:5,000/100,000已插入:10,000/100,000已插入:15,000/100,000已插入:20,000/100,000已插入:25,000/100,000已插入:30,000/100,000已插入:35,000/100,000已插入:40,000/100,000已插入:45,000/100,000已插入:50,000/100,000已插入:55,000/100,000已插入:60,000/100,000已插入:65,000/100,000已插入:70,000/100,000已插入:75,000/100,000已插入:80,000/100,000已插入:85,000/100,000已插入:90,000/100,000已插入:95,000/100,000已插入:100,000/100,000插入耗时:2.390 秒Flush 数据...加载HNSW Collection...HNSW Collection 加载完成开始HNSW 搜索测试...开始预热...预热完成开始正式测试100 次...HNSW 测试完成平均:2.395 msP50 :2.273 msP95 :3.293 msP99 :4.140 ms最小:1.689 ms最大:4.187 ms======================================================================最终对比======================================================================数据量:100,000向量维度:128Top K:10测试次数:100----------------------------------------------------------------------指标FLATHNSW----------------------------------------------------------------------平均60.418 ms2.395 msP5059.286 ms2.273 msP9576.125 ms3.293 msP9982.676 ms4.140 ms最小47.510 ms1.689 ms最大86.257 ms4.187 ms----------------------------------------------------------------------平均搜索耗时加速:25.22 倍======================================================================实验完成======================================================================发现了有索引的时候的查询速度是普通查询的30 倍。

7.1 HNSW 索引的原理(了解)HNSW 是Hierarchical Navigable Small World 的缩写,中文通常翻译为:

分层可导航小世界图(算法)。

三个单词分别是:

Hierarchical:分层的,表示多层索引结构。

Navigable:可导航的,表示可以通过节点之间的连接进行搜索。

Small World:小世界,表示网络中任意两个节点通常可以通过较短路径到达。

合起来就是:通过分层的小世界网络,实现高效向量搜索的一种图索引结构。

# 接下来是创建索引的过程

假设现在有5 个向量:

ABCDE它们本质上都是一些数字,比如:

A = [1, 1]B = [2, 1]C = [2, 2]D = [8, 8]E = [9, 8]

# 1第一个向量进来

先来了:A没什么可比较的

# 2B 进来

现在:A 和BHNSW 会计算:距离(A, B)假设结果:A ←→B = 1于是认为它们比较近,就连起来:A B这就是建图。

# 3C 进来

现在有:

A BCC 来了以后,需要找到:“谁和C 比较近?”于是计算:

C →AC →B假设:

C →A = 1.4C →B = 1那么C 和B 比较近。

于是:A B C现在图变成这样。

# 4D 进来

D = [8,8]现在它需要寻找自己的邻居。

于是计算:

D →AD →BD →C假设:

D →A = 10D →B = 9D →C = 8发现C 最近。

于是:A B C D

# 5E 进来

E = [9,8]同样:

E →AE →BE →CE →D发现:

E →D = 1于是:A B C D E

## 现在应该开始看到一个规律了

HNSW 建索引,本质上就是:一个向量一个向量地加入图中,然后给它寻找合适的邻居,建立连接。

最终:A B C D E这就是一张图。

## 但是真正的HNSW 没这么简单

如果只有:A B C D E有100 万个向量的时候,可能效率还是不好。

所以HNSW 加了一个非常重要的东西:

## “随机分层”

例如:

第2 层:A D第1 层:A C D E第0 层:A B C D E F G H注意:不是每个节点都出现在每一层。

有些节点只有:第0 层

## 为什么一个节点会出现在多层?

可以简单理解为:给每个向量随机抽一个“等级”。

例如:

A →等级2B →等级0C →等级1D →等级2E →等级0F →等级0G →等级1H →等级0于是:

### 第0 层

所有节点都有:A B C D E F G H

### 第1 层

只有等级≥1 的:A C D G

### 第2 层

只有等级≥2 的:A D于是:

Level 2:

A DLevel 1:

A C D GLevel 0:A-B-C-D-E-F-G-H这就是HNSW 的“分层”。

## 然后每一层内部也要建立连接

比如:Level 0:A B C D E F G H根据向量之间的距离建立邻居关系。

可能变成:

A B C DE F G HLevel 1:A C D GLevel 2:A D于是完整的HNSW:

Level 2:

A DLevel 1:

A C D GLevel 0:

A B C D E F G H

## 现在可以把“建立HNSW 索引”理解成3 件事

### 第一件事:把向量一个个放进来

ABCDE...100 万个

### 第二件事:给每个向量找邻居

例如:

CBDE这些连接就是Edge(边)。

### 第三件事:把一些节点放到更高层

Level 2:少量节点Level 1:较多节点Level 0:全部节点最终得到:一张多层的、节点之间有连接关系的图。

## 这时候再看M

# 就非常容易理解了

比如:M = 16可以先粗略理解成:一个节点最多保留大约16 个邻居连接。

例如:

BC ADEA 不可能把所有100 万个节点都连起来。

而是:

ABCDE只保留有限数量的邻居。

这样图才不会变成一团乱麻。

## 现在终于可以把整个过程串起来了

### 建索引:

100 万个向量

一个一个加入

寻找附近的向量

建立连接(边)

部分节点进入更高层

形成多层图

HNSW

### 查询:

Q

进入最高层

沿着图寻找更近的节点

下降一层

继续寻找

下降到第0 层

得到Top K还有一个非常关键的地方我刚才故意没展开:

实际HNSW 不是“新节点来了,就把它和所有100 万个向量都计算距离,然后选最近的M 个”。

如果这么干,建索引也会非常慢。

它实际上会利用已经建立好的HNSW 图来寻找新节点的邻居。

也就是说:

新向量

利用已有的图找到“可能的邻居”

从候选邻居中选择合适的节点

建立连接这一步才是HNSW 建图真正精妙的地方

## 总结:

Hierarchical Navigable Small World 就是:一种分层的、可导航的、基于小世界网络特性的图索引结构。它通过多层图实现“先粗后细”的搜索策略,在高维向量检索中兼顾了速度和召回率。

索引建立完毕之后后续搜索一个向量要去数据库中查找与他最相似的

- 从最高层开始比较
找到一个离他最近的比如B 节点。

- 降层搜索,以B 为入口,继续找离他最近的
比如H

- 降层
...

- 0 层的时候要多个候选ef 的值,之后再从ef 中返回top-k
- 最终提高了检索的速度。
还有其他索引,比如倒排索引。

简历技巧:熟悉使用Milvus ,比如理解HNSW 索引的原理。

# Embedding 模型+ Milvus

我们之前的操作是向量是使用python 随机生成的,但是实际的场景需要用到Embedding 模型对数据进行向量化之后再存入到数据。把词嵌入模型生成的模型存入到向量数据库

# 11_Embadding_milvus .py

5.2 Embedding + Milvus 案例(适配本地模型+ 远程Milvus 服务)依赖:

pip install pymilvus sentence-transformers torchimport osfrom pymilvus import MilvusClient, DataTypefrom sentence_transformers import SentenceTransformerCOLLECTION_NAME = "embedding_demo"MODEL_PATH = r"D:\projects\项目阶段\rag\models\models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2\snapshots\e8f8c211226b894fcb81acc59f3b34ba3efd5f42"DOCUMENTS = [models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2它的真实模型文件在snapshots/<hash>/ 子目录里A. 如果你用sentence-transformers 直接加载,传"模型名"即可,它会自动找缓存B. 如果要指定本地目录,需要指向snapshots/<hash> 这一级embedding_model = SentenceTransformer(MODEL_PATH, device="cpu")sample = embedding_model.encode(["测试文本"], normalize_embeddings=True)384 维这个维度就是模型本身就是这个参数DIM = sample.shape[1]print("========== 嵌入模型初始化==========")print(f"向量维度: {DIM}")client = MilvusClient(uri="http://localhost:19530",token="root:Milvus",db_name="default",)print("\n========== 已连接Milvus ==========")if client.has_collection(COLLECTION_NAME):

client.drop_collection(COLLECTION_NAME)schema = client.create_schema(auto_id=False, enable_dynamic_field=False)schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=500)schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=DIM)client.create_collection(collection_name=COLLECTION_NAME, schema=schema)print("\n========== Collection 创建成功==========")index_params = client.prepare_index_params()index_params.add_index(field_name="vector",index_type="HNSW",metric_type="COSINE",params={"M": 16, "efConstruction": 200},)client.create_index(collection_name=COLLECTION_NAME,index_params=index_params,)print("========== 索引创建成功(HNSW / COSINE)==========")embeddings = embedding_model.encode(DOCUMENTS, normalize_embeddings=True)print(f"\n========== 嵌入生成示例==========")print(f"原文: {DOCUMENTS[0]}")print(f"向量维度: {embeddings.shape[1]}")print(f"前5 个值: {embeddings[0][:5]}")data = [for i in range(len(DOCUMENTS))client.insert(collection_name=COLLECTION_NAME, data=data)client.load_collection(collection_name=COLLECTION_NAME)print(f"\n========== 插入{len(DOCUMENTS)} 条数据成功==========")query = "什么工具可以用来存储AI 的向量表示?"query_embedding = embedding_model.encode([query], normalize_embeddings=True)result = client.search(collection_name=COLLECTION_NAME,data=query_embedding.tolist(),limit=3,output_fields=["text"],search_params={"metric_type": "COSINE", "params": {"ef": 64}},)print(f"\n========== 语义搜索==========")print(f"查询: {query}\n")for rank, hit in enumerate(result[0], start=1):

print(f"第{rank}名| 相似度={hit['distance']:.4f} | {hit['entity']['text']}")print("\n========== 更多查询示例==========")for q in ["开源向量数据库有哪些?", "怎么让AI 回答更准确?", "神经网络是什么?"]:

q_emb = embedding_model.encode([q], normalize_embeddings=True)res = client.search(collection_name=COLLECTION_NAME,data=q_emb.tolist(),limit=2,output_fields=["text"],search_params={"metric_type": "COSINE", "params": {"ef": 64}},)print(f"\n 查询: {q}")for rank, hit in enumerate(res[0], start=1):

print(f"第{rank}名| 相似度={hit['distance']:.4f} | {hit['entity']['text']}")client.close()print("\n========== 执行完成==========")

# LangChain+Milvus

前面对Milvus 的操作都是Python 代码实现,现在要使用LangChain 来辅助实现数据库的操作。

前面手写了create_collection、create_index、load_collection、insert、search,LangChain 一行Milvus.from_documents() 全干完了。这里要讲的核心不是API,而是:

LangChain 能替代我们做了哪些事(建表、建索引、加载、批量插入)它没替你做什么(分块策略、embedding 选择、filter 设计)什么时候该用封装、什么时候该回到pymilvus 手写

## LangChain + Milvus 案例

依赖:pip install langchain-milvus sentence-transformersimport osfrom langchain_milvus import Milvusfrom langchain_core.documents import Documentfrom sentence_transformers import SentenceTransformerCOLLECTION_NAME = "langchain_demo"MODEL_PATH = r"D:\projects\项目阶段\rag\models\models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2\snapshots\e8f8c211226b894fcb81acc59f3b34ba3efd5f42"DOCUMENTS = [base_model = SentenceTransformer(MODEL_PATH, device="cpu")DIM = base_model.get_sentence_embedding_dimension()print(f"========== 模型加载完成==========")print(f"维度: {DIM}")from langchain_core.embeddings import EmbeddingsLocalEmbeddings←LangChain 接口适配层SentenceTransformer←------- 真正的模型base_modelclass LocalEmbeddings(Embeddings):

def __init__(self, model):

self.model = modeldef embed_documents(self, texts):

return self.model.encode(texts, normalize_embeddings=True).tolist()def embed_query(self, text):

return self.model.encode([text], normalize_embeddings=True)[0].tolist()embeddings = LocalEmbeddings(base_model)vector 存的向量pk 是主键docs = [Document(page_content=text,metadata={)for i, text in enumerate(DOCUMENTS)print(f"\n========== 准备{len(docs)} 条Document ==========")print("\n========== 调用from_documents ==========")把Documents →向量化→存进Milvus →创建一个可以继续操作Milvus 的对象,然后把这个对象返回给你vector_store = Milvus.from_documents(documents=docs,embedding=embeddings,collection_name=COLLECTION_NAME,connection_args={index_params={drop_old=True,consistency_level="Strong",)print("========== 完成==========")print("from_documents 内部执行了:")print("1. 连接Milvus")print("2. 检查/创建Collection(自动推断schema)")print("3. 创建HNSW 索引")print("4. load_collection 到内存")print("5. 批量插入向量和文本")query = "什么工具可以用来存储AI 的向量表示?"results = vector_store.similarity_search_with_score(query, k=3)print(f"\n========== 语义搜索==========")print(f"查询: {query}\n")for rank, (doc, score) in enumerate(results, start=1):

print(f"第{rank}名| 相似度={score:.4f} | {doc.page_content}")print(f"metadata={doc.metadata}")results_filtered = vector_store.similarity_search_with_score(query,k=3,expr="source == 'demo' AND index < 5",)print(f"\n========== 带过滤的搜索==========")print(f"过滤条件: source='demo' AND index < 5\n")for rank, (doc, score) in enumerate(results_filtered, start=1):

print(f"第{rank}名| 相似度={score:.4f} | {doc.page_content}")print(f"index={doc.metadata['index']}")retriever = vector_store.as_retriever(search_type="similarity",search_kwargs={"k": 2, "expr": "source == 'demo'"},)retrieved = retriever.invoke("AI 是怎么工作的?")print(f"\n========== Retriever 输出==========")for i, doc in enumerate(retrieved, start=1):

print(f"print("\n========== 执行完成==========")print("""LangChain 替你做了什么:

✅连接Milvus✅自动创建Collection(根据Document 和embedding 推断schema)✅自动创建HNSW 索引(metric_type 可在index_params 中指定)✅自动load_collection✅批量插入(含向量生成和文本存储)✅metadata 自动映射为可过滤字段✅提供Retriever 接口对接LangChain 链LangChain 没替你做什么:

❌分块策略(chunk_size / overlap)—— 仍需自己调❌Embedding 模型选择—— 仍需自己选❌Filter 表达式设计—— 仍需自己写expr❌ef 搜索参数调优—— 仍需理解HNSWDIM = base_model.get_sentence_embedding_dimension()========== 模型加载完成==========维度: 384========== 准备8 条Document ==================== 调用from_documents ==================== 完成==========from_documents 内部执行了:

# 连接Milvus

2. 检查/创建Collection(自动推断schema)

# 创建HNSW 索引

# load_collection 到内存

# 批量插入向量和文本

========== 语义搜索==========查询: 什么工具可以用来存储AI 的向量表示?

第1 名| 相似度=0.5504 | 人工智能正在改变各行各业。

metadata={'source': 'demo', 'index': 2, 'pk': 469407269154857409}第2 名| 相似度=0.4815 | Milvus 是一个开源的向量数据库,专为AI 应用设计。

metadata={'source': 'demo', 'index': 0, 'pk': 469407269154857407}第3 名| 相似度=0.4544 | 向量数据库用于存储和检索高维向量嵌入。

metadata={'source': 'demo', 'index': 1, 'pk': 469407269154857408}========== 带过滤的搜索==========过滤条件: source='demo' AND index < 5第1 名| 相似度=0.5504 | 人工智能正在改变各行各业。

index=2第2 名| 相似度=0.4815 | Milvus 是一个开源的向量数据库,专为AI 应用设计。

index=0第3 名| 相似度=0.4544 | 向量数据库用于存储和检索高维向量嵌入。

index=1========== Retriever 输出==========

# 人工智能正在改变各行各业。

# Milvus 是一个开源的向量数据库,专为AI 应用设计。

========== 执行完成==========LangChain 替你做了什么:

✅连接Milvus✅自动创建Collection(根据Document 和embedding 推断schema)✅自动创建HNSW 索引(metric_type 可在index_params 中指定)✅自动load_collection✅批量插入(含向量生成和文本存储)✅metadata 自动映射为可过滤字段✅提供Retriever 接口对接LangChain 链LangChain 没替你做什么:

❌分块策略(chunk_size / overlap)—— 仍需自己调❌Embedding 模型选择—— 仍需自己选❌Filter 表达式设计—— 仍需自己写expr❌ef 搜索参数调优—— 仍需理解HNSW❌数据生命周期管理—— 仍需自己规划作业:

- 课堂中的所有案例效果要实现
- 代码基本流程逻辑要理解
- 思维导图
# 10.RRF

在RAG(Retrieval-Augmented Generation,检索增强生成)中,RRF(Reciprocal Rank Fusion,倒数排名融合)是一种多路检索结果的排序融合算法。

它最核心的作用是:

当我们使用多种检索方式,从知识库中检索出多组结果时,RRF 可以把这些结果合并成一个统一的排序列表,让更值得参考的文档排在前面。

你可以先把它理解成:多个检索员分别给文档排名,RRF 根据每个文档在不同检索员那里的排名,计算一个综合得分,最终选出最值得交给大模型的文档。

下面从RAG 的实际检索流程、为什么需要RRF、算法原理、计算过程和Python 实现几个方面展开。

# 10.1

# 先理解RAG 为什么需要RRF

假设我们有一个企业知识库,里面有10 万份文档。

用户提出问题:公司员工出差到北京,住宿费用的报销标准是多少?

我们希望从知识库中找到相关文档。

通常可以使用两种检索方式。

1. 向量检索(Vector Search)向量检索会把用户的问题转换成向量,再通过向量相似度找到语义上接近的文档。

例如:

排名检索结果排名检索结果员工国内差旅管理办法员工住宿费用报销制度北京地区商务接待管理规范它的优势是理解语义。

例如,用户说的是「出差住宿报销」,文档里写的是「差旅期间住宿费标准」,虽然字面不同,但语义相近,向量检索仍然可能找到。

2. 关键词检索(Keyword Search)关键词检索通常使用BM25 等算法,根据关键词匹配程度计算相关性。

例如:

排名检索结果北京地区住宿费用报销标准员工差旅费用管理办法国内出差审批管理制度它的优势是精准匹配关键词。

例如,用户明确提到了「北京」「住宿」「报销标准」,关键词检索可能更容易找到标题和正文中包含这些词的文档。

问题来了:两种检索方式的结果不一样,应该如何合并?

两路检索的结果(向量检索)

# 差旅管理办法

# 住宿报销制度

# 商务接待规范

(BM25 检索)

# 北京住宿报销标准

# 差旅费用管理办法

# 出差审批制度

RRF 排名融合综合两路检索的排名,计算统一得分统一的文档排序结果这就是RRF 要解决的问题。

它不是重新检索,也不是让大模型判断哪个文档更好,而是专门负责把多路检索结果进行排序融合。

# 10.2

# RRF 的核心算法原理

RRF 的算法其实非常简单,核心就是一个数学公式。

我们逐个解释里面的参数。

参数含义d当前正在计算的文档n检索系统的数量i第几个检索系统rank_i(d) 文档d 在第i 个检索结果中的排名k一个平滑常数,通常默认取60RRF(d)文档最终的RRF 得分这里最重要的是两个概念:

rank:文档在某一路检索结果中的排名。

k:控制不同排名之间的得分差距。

注意,RRF 使用的是排名,而不是原始检索得分。

例如:

向量检索可能给出:

BM25 检索可能给出:

这两种算法的score 完全不是一个量纲。

向量相似度的0.92 和BM25 的18.5 没有直接比较的意义。

但是,它们都有排名:

向量检索:A 排名第1,B 排名第2,C 排名第3。

BM25:B 排名第1,A 排名第2,D 排名第3。

RRF 就是利用这些排名来完成融合。

# 面试高频题

# 什么是向量数据库?

参考回答:

向量数据库是专门用于保存、索引和检索高维向量的数据系统。它通过相似度度量和ANN 索引,从大量向量中快速找到与查询向量最接近的数据,常用于RAG、语义搜索、推荐和多模态检索。

# Milvus 在RAG 中处于什么位置?

参考回答:

Milvus 位于RAG 的检索层。离线阶段保存文档Chunk 的向量和元数据;在线阶段接收问题向量,结合权限与业务过滤召回相关知识。

召回结果通常还会经过重排,再提供给LLM 生成答案。

# Milvus 与MySQL 有什么区别?

参考回答:

MySQL 擅长结构化数据、精确条件查询和事务;Milvus 擅长高维向量的相似度搜索。真实项目中两者通常配合使用:MySQL 保存业务事实和文档状态,Milvus 保存Chunk 向量和检索元数据。

# Milvus 与Elasticsearch 有什么区别?

参考回答:

Elasticsearch 传统优势是倒排索引和关键词检索,Milvus 的核心优势是大规模向量检索。现代系统都在扩展混合能力,因此选型不能只看是否支持向量,还要比较规模、延迟、运维、过滤、全文检索和团队经验。RAG 中也可以组合关键词与向量检索。

# COSINE、L2 和IP 如何选择?

参考回答:

我会优先遵循Embedding 模型的官方建议。文本语义检索常用COSINE;L2 衡量欧氏距离;IP 同时受方向和模长影响,归一化后可能与Cosine 排序等价。不能只凭习惯选择,还需要通过真实评估集验证。

# 为什么向量维度必须一致?

参考回答:

向量距离只能在相同维度、兼容向量空间中计算。Milvus Collection 的向量字段会固定维度,写入和查询向量必须匹配。即使维度相同,不同Embedding 模型产生的向量空间也不一定兼容。

# 什么是ANN?

参考回答:

ANN 是近似最近邻搜索。它不与全部向量逐个精确比较,而是通过索引快速定位候选,用少量精度损失换取显著的查询性能,适合大规模向量搜索。

# HNSW 有哪些核心参数?

参考回答:

HNSW 常见参数有M、efConstruction 和ef。M 控制图连接密度;efConstruction 控制建图时的候选范围;ef 控制查询时的搜索宽度。

参数增大通常有利于召回,但会增加内存、构建时间或查询延迟,需要通过评估集调优。

# Collection 和Partition 有什么区别?

参考回答:

Collection 定义一类数据的Schema 和索引,是主要的数据组织单位;Partition 是Collection 内部的数据划分方式,可以帮助管理或缩小搜索范围。是否使用Partition 应根据数据规模、隔离和查询模式决定。

# Search 和Query 有什么区别?

参考回答:

Search 根据查询向量执行相似度检索;Query 根据主键或标量条件获取数据,不进行向量相似度计算。

# 为什么需要元数据过滤?

参考回答:

语义相似不代表业务上允许访问。元数据过滤用于限制租户、权限、课程、时间、文档状态和数据来源,既能提高结果相关性,也能避免跨用户或跨业务的数据泄露。

# 文档更新后如何处理向量?

参考回答:

文本变化后需要重新切分并生成向量。系统应通过document_id、chunk_id 和版本号定位旧数据,执行删除、失效或版本切换,再写入新数据,并验证数量和检索效果。大型系统还需要任务幂等和失败重试。

# RAG 检索效果差如何排查?

参考回答:

我会按数据、解析、切分、Embedding、索引与Metric、过滤、TopK、混合检索、重排的顺序排查。先确认正确知识是否进入候选集,再检查排序和生成。不能一看到结果差就只调向量数据库参数。

# 为什么需要Reranker?

参考回答:

向量数据库负责高效召回,目标是尽量不要漏掉相关内容;Reranker 对较小候选集进行更精细的相关性判断。常见流程是Milvus 召回20条,重排后保留5 条给LLM,从而平衡速度和精度。

# Milvus Lite 能直接用于生产吗?

参考回答:

Milvus Lite 适合本地学习、原型和小型嵌入式场景。生产选型需要根据数据规模、并发、可用性、备份、监控和扩展要求评估Standalone、Distributed 或托管服务,不能仅因为本地Demo 能运行就直接上线。

# 如何设计多租户知识库?

参考回答:

我会先评估数据规模、隔离级别和查询模式,再选择数据库、Collection、Partition、分区键或tenant_id 过滤。无论采用哪种方式,权限条件都应由服务端根据认证身份生成,同时建立隔离测试,避免只依赖前端传参。
