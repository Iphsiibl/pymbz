# 21_Redis（第1部分）

# 1

# Redis 的概念

思考一个问题:我们访问mysql 的数据库的时候是通过什么方式去访问的呢?

回答:通过建立连接使用io(input 和output)的形式去访问磁盘,访问磁盘的速度是不快的,这种情况下就不满足高并发的需求,这种背景下一种叫做nosql 的数据库就产生了,这种数据库的数据保存在内存中,但是保存到内存中的数据一旦系统重启就会丢失,所以很多nosql的数据就提供了数据持久化的支持(将内存中的数据同步到到磁盘中),系统重启之后可以将磁盘中的数据又同步到内存中,这样从内存中读取数据速度就非常快。

补充:结构化数据就需要使用sql 语句进行操作。

Redis 是一个NoSql 数据库,不使用sql 语句实现数据的CRUD,而且数据是保存到内存中的,那么在内存中的数据操作是非常迅速的,而我们之前的mysql 等关系型数据库的数据是保存到磁盘中的,访问的速度是相对较慢的,不适合于高并发的访问。

(redis 是缓存中间件,还有一个叫做消息中间件的概念,比如说rabbitMq)。

而Redis 适合于高并发的访问,可以实现每秒10W 次的访问量(需要你的电脑的硬件好,如果你的电脑性能一般的话可以实现2w 左右),在Redis 之前出现过一个memcached 数据库,也是一款NoSql 数据库,两者之间有什么区别呢?

面试题:Redis 和memcached 的区别是什么?

- Redis 的数据不但可以保存到内存中还可以持久化到磁盘中,而memcahed 只能保存到
内存中,不能持久化到磁盘。

- Redis 可以保存key---value 结构的数据,其中value 的类型可以是list、set、hash 等结构
的数据,而memcached 保存key---value 结构的数据,但是value 只有一种类型,就是字符串。

- Redis 是单线程模型(这里指的是核心操作步骤是一个线程独立完成的,除了操作核心
模块的线程之外还有一些辅助性的线程存在,而且在redis6 版本的时候就部分核心操作也交由了多个线程去完成),而memcached 是多线程模型。

Redis 是现在企业要求必须会使用的,也是面试必须要掌握的技术,当然也是工作中你必须要掌握的技能。

# 2

# Redis 的编译与安装

在官网上下载Redis(https://redis.io)redis 是用c 语言开发的,但是下载的是源码,要使用则还需要编译和安装,编译和安装都是命令实现的。下载的安装包就2mb 多一点,就可以实现强大的功能,。

## 相应的支持库

如果要在Linux 上进行C 源代码的编译操作,那么首先一定要有相应的支持库,本次已经执行过了如下语:

安装支持库yum install cppyum install binutilsyum install glibcyum install glibc-kernheadersyum install glibc-commonyum install glibc-develyum install gccyum install makeyum -y install centos-release-sclyum -y install devtoolset-9-gcc devtoolset-9-gcc-c++ devtoolset-9-binutilsscl enable devtoolset-9 bashecho "source /opt/rh/devtoolset-9/enable" >>/etc/profile

## 下载redis 的源码到指定目录

进入到指定目录cd/usr/local/java

## 将源代码的压缩包解压到“/usr/local/src”目录下

tarxzvf /usr/local/java/redis-6.2.6.tar.gz-C/usr/local/src/

## 进入redis 的源代码文件夹下进行编译和安装

- cd
/usr/local/src/redis-6.0.16/src

- make
【编译】

- make
install 【安装】Redis-server:启动redis 服务的Redis-benchmack:做性能测试的Redis-cli: 连接redis 的客户端(之前连接redis 可以使用navicat,可以使用程序连接)

## 创建redis 的工作目录

mkdir-p/usr/local/redis/{bin,conf,db,run,logs}

- bin :保存可执行文件
- conf:保存的是redis 的核心配置文件(redis.conf)
- db:存放数据的目录(持久化到磁盘中的数据就保存到此)
- run:保存pid 的信息(进程编号)
- logs:保存所有日志信息的目录
## 在源代码目录中将可执行文件拷贝到我们自己定义的bin 中

- 进入到如下的目录
cd/usr/local/src/redis/src#

- 查找出所有以redis 开头的文件
find redis-*2.7 拷贝文件(这些文件是可执行文件),将这些文件拷贝到bin 目录中cpredis-serverredis-cliredis-benchmark/usr/local/redis/bin/

- redis-server :redis 的服务启动可执行文件
- redis-cli:redis 客户端连接可执行文件
- redis-benchmark:redis 性能测试的可执行文件
# 3

# Redis 的配置与启动

redis 是一个内存数据库,所以我们最好将所有的内存都分配给redis 的服务进程,一般情况在实际的开发中大部分情况,一台服务器就跑一个redis 服务(没有做其他事情),这种情况下就可以将所有的内存都分配给redis 服务进程。

## 内存配置

vim/etc/sysctl.conf

## 我们只需要将如下的内容写入到该文件中即可

echo "vm.overcommit_memory=1" >>/etc/sysctl.conf让内存全部分配给redis 进程

## 让配置立即生效

/sbin/sysctl-p

## 将redis 的核心配置文件拷贝到工作目录中

一般情况需要启动服务都要有自己的配置文件,redis 的配置文件可以到src 中拷贝

- cp
/usr/local/src/redis-6.2.6/redis.conf/usr/local/redis/conf/

## 修改上面拷贝的配置文件,让其启动的时候后台启动

vimredis.conf

- port 6379:表示端口号
- daemonize
yes:设置为yes 之后启动redis 就是后台启动,其实就是将其设置为一个守护进程

- pidfile
/usr/local/redis/run/redis_6379.pid:配置进程编号的文件

- loglevel notice:设置日志级别,notice 适用于生产环境、debug 适用于开发或者测试环境
- logfile
/usr/local/redis/logs/redis.log:redis 的日志信息保存文件

- dir
/usr/local/redis/db/:存放数据的目录:/port可以在文件中定位port 关键字高亮显示

## 之后使用后台的方式启动redis 数据库

/usr/local/redis/bin/redis-server/usr/local/redis/conf/redis.conf

## 查看进程

ps-ef |grepredis

## 使用redis 官方提供的工具连接redis 服务

# redis-cli

# -p

# 6379

# 4

# 第三方客户端连接工具使用

就像mysql 一样,可以使用navicat 连接,redis 也有一个可视化连接工具,使用简单,只需要安装即可使用。

注意需要到redis 的配置文件中将bind 的配置改为bind: 0.0.0.0Redis 服务提供了16 个数据库,编号从0 开始。

之前我们安装mysql 数据库,但是其实安装的是mysql 服务(运行的平台),我们的数据库是在这个服务平台的去创建的。

# 5

# 使用docker 安装

安装使用下面的命令:

docker run -d--name redis-p 6379:6379redis连接redis 步骤:

Powershell ---->wsl----> docker exec -it redis redis-cli

# 6

# Redis 自带的客户端连接工具

要使用redis 数据库,那么首先得使用客户端工具连接上redis 服务,但是redis 默认提供了一个自己的连接工具,(后面可以安装自己的),我们上节课在安装redis 服务的时候客户端连接工具就已经具备了,就是我们之前拷贝的redis-cli。

## 进入bin 目录下查看连接帮助文档

- cd /usr/local/redis/bin 【不进入也可以】
- redis-cli --help
-h <hostname>Server hostname (default: 127.0.0.1).【表示redis 服务所在主机的名称】-p <port>Server port (default: 6379). 【redis 服务的端口】-a <password>Password to use when connecting to the server.【redis 的连接密码】

## 直接在本机上连接redis 数据库

redis-cli-p 6379现在是在本机进行连接,所以不需要写上redis 所在的主机的ip 地址

## 测试

- 保存和取得数据:
- 清空数据
- 选择数据库
redis 服务默认有16 数据库(0-15 号),默认使用的是0 号

# 7

# 暂时常用基本命令

flushdb:清空当前库selectindex 选择数据库flushall;删除全部库中的数据(删除所有数据库中的数据,就是16 个数据库中的数据)dbsize 查看当前数据库的key 的数量

# 8

# Redis 的性能测试

我们使用“redis-benchmark*”就可以模拟很多客户端共同访问数据库的操作的时候,目的是检测redis 的吞吐量(与硬件有关)解决docker 中的redis 不能直接使用性能测试工具的问题:

https://chat.deepseek.com/share/i3wxiiyscjeqkzlixdredis-benchmark--help-h 主机地址-p 端口-a 密码-c <clients>Number of parallel connections (default 50)【模拟连接的客户端的数据量】-d <size>Data size of SET/GET value in bytes (default 3)【模拟每次发送请求的数据量大小】-n <requests>Total number of requests (default 100000)【请求的总次数】--threads <num>Enable multi-thread mode. 【线程数】

## 模拟500 个用户同时发送请求,每次请求的数据量是3 字节,总共发送100000 次,并且模拟的

是保存数据的操作。

-tset: 模拟存储数据-tget:模拟取数据注意:如果是wsl 中安装的redis使用性能测试的时候

sudo apt install redis-tools

不用连接进入redis 直接在外面测试redis-benchmark-c-d-n100000-tsetredis-benchmark-c 500-d-n100000-tget测试出的结果是平均都在万次以上每秒(也就是一秒钟可以处理数万次以上的请求),以上的测试是在单线程模式下的测试。

在2020 年5 月2 号时候redis 推出的6 版本中引入了多线程但是默认情况下还是单线程,如果要开启多线程模式需要到配置文件中进行配置。

## 单线程和多线程模式性能测试比较

redis-benchmark-c 500-d-n100000-tset--threadsredis-benchmark-c 500-d-n100000-tset--threadsredis-benchmark-c 500-d-n100000-tget--threadsredis-benchmark-c 500-d-n100000-tget--threads上面发现单线程和多线程的测试效果区别不是很明显,原因是我们本质没有开启多线程模式(默认就是单线程)8.3 多线程redis 的配置(redis.conf)1、Redis 6.0 的多线程默认是禁用的,只使用主线程。如需开启需要修改redis.conf 配置文件:io-threads-do-reads yes。

关于线程数的设置,官方有一个建议:4 核的机器建议设置为2 或3 个线程,8 核的建议设置为6 个线程,线程数一定要小于机器核数。

2、重启redis 服务之后再测试redis-benchmark-c 500-d-n100000-tget--threadsredis-benchmark-c 500-d-n100000-tset--threads发现了开启多线程模式之后反而存取数据变慢了,请思考是什么原因导致的?

原因是我们的虚拟机配置的核心数是1,所以我们要去调整虚拟机的核心数。

## 调整虚拟机的核心数

之后重启虚拟机和redis 服务再测试存数据取数据总结:

多线程模式下有可能反而会造成性能的损耗,因为多线程在运行中会出现线程的上下文切换从而导致性能的损耗(线程的时间片段的概念),所以一般情况单线程就满足需求了,没有特殊的需求你就不要去配置成多线程了。

# 9

# Redis 能保存的数据类型

Redis 可以操作的数据类型是非常多的,本质上也是key 和value 的形式,只不过value 的类型就可以很多了,比如可以是字符串、list、set、map、geo 等数据类型。

9.1 操作字符串数据(作业)

- set
keyvalue 【保存一个键值对】

- 如果使用set,如果之前有相同的key 值,则会覆盖之前的数据。
提示:没有中括号的就表示必填,有中括号的表示可选

- set
info【保存json 格式的数据,value 值是json 格式】setinfo

- get
key 【根据key 取得value 值】getsun

- set
keyvalue如果添加的key 值不存在则保存,否则就覆盖的值。

- setnx
keyvalue【保存之前判断key 是否存在,存在则不保存和set 不同的地方:set 会覆盖之前的值。】

- setex
keytimevalue【保存数据的时候设置超时时间】可以使用以上的特性实现验证码的保存,此时就可以轻松的设置验证码的超时时间了。

- mset
key1value1key2value2【一次保存多对数据】以上的设置的数据也是可以修改,可以覆盖的,如果要求不能覆盖则需要使用msetnx

- msetnx .....
一次保存多个键值对的时候如果使用msetnx 命令,只要保存的数据中有一个存在了,则所有的数据都不会保存成功(和之前mysql 的事务的原子性很像)。

- append
keyvalue【在原有value 值上继续追加内容】

# 是追加后的字符串长度

- strlen
key【取得字符串的长度】

- del
keykey ...【根据key 值删除键值对】可以根据key 删除指定的数据,还可以一次删除多个,返回的是删除的数据的个数

- 自增处理:
- set
num

- incr
num

# 是增长的值。

- incrby
num【默认是每次增长1。】

- decr
num默认每次减一按照指定的步长递减9.2 Redis 的Hash 数据操作(作业)这里的hash 数据其实就类似于我们Python 中的字典集合数据。

- hset
keyfiledvalue【创建了一个保存hash 数据的集合】此时表示创建了一个名叫map 的集合,并且在该集合中保存了两对数据,分别是sex=man、name=smith

- hget
# key

# filed

【取得集合中指定的key 的对应的value 值】

- hset
# key

# filed

# value

【修改集合中指定属性的值】此时发现了覆盖了之前的age 属性的值,如果要不覆盖则需要使用hsetnx...

- hsetnx
keyfiledvalue【先判断属性是否存在,存在则不添加,不存在则相当于为集合添加了一个键值对】

- hmset
# key

# filed1

# value1

# filed2

# value2

【一次性添加多个属性以及值】

- hexists
# key

# filed

【判断集合中是否存在指定属性】如果存在则返回1,不存在返回0。

- hlen
# key

【取得集合中属性的个数,也就是集合的长度】查询集合的长度。

- hdel
# key

# filed

【删除集合中指定的属性】可以同时删除多个键值对。

- hkeys
key【取得所有的属性值】取得的是一个集合中的所有数据的key 值,类似与Java 中的Map 的entrySet()方法。

- hvals
key9.3 操作List 类型数据(作业)Redis 中的List 类型数据的操作和Java 中的List 集合的操作是很类似的,所以是非常好理解的。

- lpush
keyvalue【在list 集合中添加数据】相当于创建一个List 类型的集合,并且保存了一个值,返回的是添加数据之后集合中的数据量,每次添加的元素都是作为集合的第一个元素。

- lrange
keystartstop取得部分:

下标是从0 开始,到4 结束,下标的区间是闭区间(包括开始和结束下标的元素)。

- lrange
keystart-1取得从start 开始之后的所有数据:

如果stopIndex 为-1,则表示取得从start 之后的所有数据。

- rpush
keyvalue从尾部插入数据

# 把新元素作为集合的最后元素添加

- lset
keyindexvalue修改指定索引的数据

- lrem
keycountvalue删除指定内容并且指定个的数据:

其中的count 表示的是删除指定内容的数据的个数,如果count 大于了要删除的数据的总个数,表示删除全部指定的内容,从集合的前面开始查找指定内容进行删除

- ltrim
keystartstop删除指定的索引范围以外的数据范围之外的内容就删除,没有包括开始和结束下标,是开区间。

- lpop
key从集合的头部删除数据删除集合中的第一个元素,并且将删除的元素返回。

- lindex
keyindex取得指定索引的数据

- llen
key统计集合的元素个数9.4 操作set 集合数据(作业)list 可以有重复数据,元素有序的,这一点和Java 中的List。

Set 是无序集合,而且不能有重复数据,和之前List 不同的地方还有:可以求集合之间的交集、差集、并集。

- sadd
keymember创建Set 集合添加元素发现了set 集合中的元素不能重复。

- smembers
key查询set 集合发现了添加的元素在集合中是无序的。

- srem
keyvalue删除集合中指定的元素可以一次性删除多个数据

- spop
keycount从集合中随机弹出指定个的元素,而且会被删除

- sdiff
key1key2求出两个集合的差集(两个集合中互相不公有的元素就是差集部分)查询的结果是key1 集合有但是key2 集合没有的部分的元素。

- sdiffstore
newkeykey1key2将差集保存到一个新的集合中

- sinter
key1key2求出交集,两个集合共同有的部分

- sinterstore
newKeykey1key2将交集保存到新的集合

- sunion
key1key2求两个集合的并集

- sunionstore
newKeykey1key2将两个集合的并集保存到新的集合中

- scard
key取得某集合中元素的数量

- sismember
keyvalue判断集合中是否包含指定的元素

- srandmember
key随机返回集合的元素但是不删除

- 总结:
1、list 是有序的,而且数据能重复2、set 集合是无序的,而且数据不能重复、但是可以求集合之间的差集、交集、并集。

3、所谓的有序就是元素在集合中的存储顺序和我们添加数据的顺序是一致的。

9.5 操作Zset 集合数据(作业)Zset 也是一种set 集合,但是Zset 集合与之前的set 集合最大的区别在于:可以对元素进行排序(数据是有序的),Zset 可以为每个元素给定分值(它能排序就是根据这个分值来的),例如很多搜索引擎上都有一些热点搜索的关键词,就可以直接通过Zset 数据类型实现。

- zadd
# key

# score

member [score member ...]:

增加数据

- zrange
# key

# start

# stop

取出集合内容发现了是按照分值进行排序的,而不是按照添加的顺序排序,默认是升序排序(按照分值从小到大排序)。

- 同时查询分值
- zrevrange
# key

# start

# stop

按照分值降序排列

- zincrby
# key

# increment

# member

当关键词被搜索的时候可能要对关键字的分值进行增长

- zrem
# key

# value

删除指定的内容,如果删除成功返回1返回值就是删除的元素个数

- zrank
# key

# member

取得指定的元素的序号,因为添加时候就是按照分值已经排序了,所以每个数据都有自己的序号(不是分值)

- zrangebyscore
# key

# min

# max

取得指定分值范围的元素闭区间,[10,15]

- zcount
# key

# min

# max

取得指定分值范围的数据的数量

- zremrangebyrank
# key

# start

# stop

根据数据的下标(不是分值)范围删除数据返回值是删除的元素的个数,索引是闭区间(包括了开始和结束的索引的元素)。

删除的是下标为0 、1、2 的元素,一共三个。

## GEO 数据处理

Redis 从3.2 版本之后开始追加了地理数据的检索操作,就像经常打开一些外卖平台的配送的店铺等信息,可以看到距离你有多少千米的信息,其实就可以存放到Redis 数据库里面,所有的地理数据的信息都是以经纬度坐标的形式保存的,保存之后,所有地理信息就都可以进行检索操作了,如果要想知道某一个位置的经纬度可以直接通过“http://api.map.baidu.com/lbsapi/getpoint/index.html"查看。

如果你要进行开发需要程序读取就可能要调用第三方接口计算从当前位置到北京故宫的距离知道两个点的经纬度即可。

北京首都国进机场:

116.6140.09深圳富通海智科技园-3 栋114.1422.64任意选取10 个坐标贵阳东站106.75237426.671344 贵阳东站贵阳北站106.6793626.626396贵阳北站物资大厦106.72163626.590491 物资大厦贵州省电信大楼106.724419 26.590283贵州省电信大楼智诚大厦106.719999 26.59101智诚大厦贵阳站106.709042 26.562634贵阳站银海大厦106.718919 26.592423银海大厦霸王茶姬106.721332 26.590681霸王茶姬裙楼商场106.721807 26.590759裙楼商场贵阳市第八幼儿园106.7231 26.59067幼儿园上面的十个点是任意找的,但是坐标是准确的,接下来要将上面的10 个点的坐标存入redis

- geoadd
keylongitude latitude member [longitude latitude member ...]将坐标存入到redis我们添加了10 个坐标,这10 个坐标作为一组,组的名字是points。

- geopos
keymember [member ...]:查询坐标值

- geodist
key member1 member2 [m|km|ft|mi] :计算两个坐标的直线距离:

- georadius key longitude latitude radius m|km|ft|mi:查询指定半径内的标志性建筑物:
总共查找到了四个坐标。

- 根据距离降序排序(由远到近排序)
- 选择出在指定半径范围类距离最远的两个建筑
实际测量:测量北京首都国际机场到深圳北站的直线距离准备出这个两个点的经纬度:北京国际机场(116.609226,40.082852),深圳北站(114.035067,22.613654)通过百度的测距功能测出直线距离(https://map.baidu.com/)
