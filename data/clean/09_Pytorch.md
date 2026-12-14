# 09_Pytorch

1、本阶段的课程是你们技术的分水岭。

2、后续的所有的技术都离不开大模型的基座的一些原理(模型的参数是如何更新的)3、模型是如何回答你的问题(deepseek)模型生成--->模型是训练出来--->训练数据集---->所有的人类积累到现在的所有知识(只要能在往上记录的)--->比如说百度百科维基百科--->训练数据集的单位以1000T 为单位计算G --->从0 开始训练一个模型(预训练模型)---->成本非常高(算力GPU +电力)---->普通的企业承担不了---->微调(在别人预训练好的模型上进行改进)---->微调必须要掌握的技术---->要掌握微调需要学习一个框架pytorch---->深度学习---->Transformer 架构(基本的架构代码要手写出来+图形结构要能画出来)--->模型的微调(lora 为主)。

五天的基本课程完毕之后--->会给大家额外资料--->一周时间准备--->周六考核(前面知识点占比20%)4、今年的全国2 卷的数学的压轴题就有点AI 领域的梯度更新的影子在里面

# 课前准备

后续的课程涉及代码,在代码开发之前要准备的开发工具和环境。

## 开发环境和开发工具

Linux 优先:在企业里面都基本上都是在Linux 上开发。

开发IDEVim(优先):在Linux 中的一个编辑工具。

VSCode(优先):代码开发工具,轻量级。

下载官网:https://code.visualstudio.com/使用教程:https://www.runoob.com/vscode/vscode-windows-install.html在跟着官方教程安装的时候如果是windows 系统则如下步骤暂时不管:

这个步骤不用管在windows 下不用管设置这个得目的是在Linux 环境下没有图标启动vscode 此时就要用命令这时候才设置这里不用管他

### Vscode 代码格式化

第一步:在扩展入口安装Black Formatter第二步骤:

File →Preferences →Settings →右上角Open Settings(JSON)配置好之后ctrl+s 就会自动格式化了PyCharm(不建议):重量级Jupyter Notebook(校园工具),在学习里面用得比较多。

Cursor:好,但是有限制,而且可能要付费软件版本Anaconda :可以创建不同的虚拟环境,包管理。Anaconda 自带python 环境了Pytorch2.42.5

## 版本

transformers 2.6, 3.6, 4.32 :推荐4.51~4.54

## Anaconda 的下载与安装

Anaconda 主要解决了Python 生态系统中常见的痛点,特别是数据科学、机器学习和科学计算领域的开发挑战。Python 包众多、依赖复杂(依赖的复杂度不亚于Java),容易导致版本冲突或环境混乱。Anaconda通过Conda 工具和预配置环境,提供了一个“开箱即用”的解决方案。下面我列出它解决的主要问题。在功能上和docker 有相似之处。

依赖管理和版本冲突

问题:Python 使用pip 安装包时,同一个包的不同版本或依赖(如NumPy 和SciPy)可能冲突,导致项目崩溃。

Anaconda 如何解决:Conda 作为跨语言包管理器,能自动解析依赖,并在隔离环境中安装,确保兼容性。支持二进制包,避免编译麻烦。(比如可以一个项目单独创建自己独有的虚拟环境)环境隔离和可重复性

问题:不同项目需要不同Python 版本或包组合,切换时容易“污染”全局环境,代码在别人机器上运行不一致(比如开发工程师的环境可能和生产环境不一致)。

Anaconda 如何解决:轻松创建虚拟环境(conda create -n myenv python=3.9),导出环境文件(conda envexport)分享给团队,实现“一次配置,到处运行”。

### 进入官网https://www.anaconda.com/

### 选择免费下载:

### 选择跳过注册

### 选择自己需要的版本

不要选择高版本,高版本可能存在兼容性或者不稳定问题(任何开发者应该知道),是共识。

## 安装

### 双击安装包

前面一直点击下一步,直到如图:

选择所有用户

### 选择安装盘符

你要记住你安装的盘符,因为后面要配置环境变量。

接下来点击下一步,之后选择第一个和第二个框(打勾),然后点击install--->等半个小时以上

### 安装完成

傻瓜式的安装,很简单。

### 使用说明

https://docs.conda.io/projects/conda/en/latest/user-guide/getting-started.html

### 配置环境变量

D:\miniconda3D:\miniconda3\ScriptsD:\miniconda3\Library\bin把上面的三个路径配置到环境变量中。

### 检查是否安装成功

### 进入Anaconda 自带的python 环境

进入此终端可以看到如上界面,base 环境是它的全局环境。

## 更改镜像源

后期我们在虚拟环境中需要下载各种工具包(使用pip install xxxx 方式下载),默认下载的源是国外的,可能会下载失败,我们需要更改为国内的。

### Windows 用户

要进入系统环境,切记,更改镜像源需要在系统环境(就是刚刚的base 环境)

### 删除旧的free 源

先删除:conda config --remove-key channels如果不确定有哪些源,可以先看:conda config --show channels

### 添加阿里云镜像源

执行:

conda config --add channels https://mirrors.aliyun.com/anaconda/pkgs/mainconda config --add channels https://mirrors.aliyun.com/anaconda/pkgs/rconda config --add channels https://mirrors.aliyun.com/anaconda/pkgs/msys2conda config --set show_channel_urls yes1.4.1.3刷新索引conda clean -i1.4.1.4更新condaconda update -n base -c defaults conda

### 检查是否成功

conda config --show channels如果看到:

channels:

- https://mirrors.aliyun.com/anaconda/pkgs/main- https://mirrors.aliyun.com/anaconda/pkgs/r- https://mirrors.aliyun.com/anaconda/pkgs/msys2

### macOS 和Linux 用户

打开终端编辑~/.condarc 配置文件(如果文件不存在,则会自动创建)。

执行以下命令复制编辑conda config --add channels https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main/conda config --add channels https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free/conda config --set show_channel_urls yes

## 直接创建和激活Anaconda 环境

使用Anaconda 创建虚拟环境。

conda create -n myenvpython=3.10

- myenv:你要创建的环境名字,可以自定义。
- python=3.10:指定Python 版本(可省略,会默认最新兼容版本)。
打开箭头所指的图标输入conda create -n myenvpython=3.10创建虚拟环境成功后会看到下图之后执行:& "E:\anaconda3\Scripts\conda.exe" init powershellE:\anaconda3\Scripts:实际根据你的安装目录定创建好之后,激活环境:

conda activate myenv此时命令行前面会出现(myenv),表示环境已激活。

如果想退出当前环境,回到base 环境:

conda deactivatedecode-->解码]常用命令补充查看已有环境:

conda env list删除某个环境:

conda remove -n myenv --all【此命令删除的是myenv 目录下的其他缓存以及依赖等内容,后续还需要手工删除这个文件夹,才算彻底删除了当前虚拟环境。】在环境里安装包:

conda install numpy pandaspip install numpy pandas

## 下载依赖的两种方式的区别?

我们需要虚拟环境中下载各种依赖包或者工具,下载的方式有两种:

- conda
installnumpy

- pip
installnumpypip是python 官方自带工具使用condainstall 方式:

□优点1:会同时解决python 包依赖C/C++ ,比如numpy 、pytorch 、opencv会考虑到你当前下载的包还需要底层的其他的一些依赖(如果没有它会帮你解决)□优点2:安装速度快,失败率低□缺点1:你下载的包可能没那么新□缺点2:不是所有的包都有对应的conda 版本使用pipinstall 方式:

□优点1:包更新快,几乎所有的python 相关的库都能找到□缺点1:不处理底层的依赖,某些科学计算库(比如pandas,torch)容易因为确实依赖而报错。

□缺点2:可能和conda 的包产生冲突。

推荐方案:优先使用condainstall,如果conda install 不成功的时候再去使用pip install

## 在vscode 中使用Anaconda 环境

在vscode 中结合虚拟环境实现代码的开发和运行。

### Vscode 字体大小调整

输入:Ctrl + Shift + Psettings json打开配置后添加:"editor.fontSize": 18例如:

### 在VS Code 左侧扩展市场里搜索Python,安装Microsoft 官方的扩展。

以此为案例学会使用安装插件,本质上Python 可以不用在这里安装,因为虚拟环境中已经自带python。

### 可以继承idea 快捷键

针对原来搞java 开发的伙伴可以选择继承idea 的快捷键。

### 选择Python 解释器

我们运行代码的时候需要用到解释器(Java 要运行需要jdk 的jre 环境)官方推荐使用虚拟下的python 解释,前提是你已经创建好了虚拟环境。

这个操作的本质就是要找到解释运行代码的python.exe 文件。

### 打开项目文件夹

打开终端的快捷键:(ctr+ `)或者ALT+F12之后就可以在vscode 的终端输入pip installtorch==2.5.0安装pytoch 的依赖。

上面错误的原因

## 在vscode 终端将虚拟环境切换到项目的对应的虚拟环境

在终端切换到项目的根目录(alt+f12)---->condaactivate./venv---->切换进代码目录(cd part-01)--->pythondemo-01.pyimport torchimport numpy as npdef test01():

data = torch.tensor(10)print(data)data 为float64, 下面代码也使用该类型data = np.random.randn(2, 3)data = torch.tensor(data)print(data)float32data = [[10.0, 20.0, 30.0], [40.0, 50.0, 60.0]]data = torch.tensor(data)print(data)def test02():

dtype 为float32data = torch.Tensor(2, 3)print(data)data = torch.Tensor([10])print(data)data = torch.Tensor([10, 20])print(data)def test03():

int32 的张量data = torch.IntTensor(2, 3)print(data)data = torch.IntTensor([2.5, 3.3])print(data)data = torch.ShortTensor()data = torch.LongTensor()data = torch.FloatTensor()data = torch.DoubleTensor()if __name__ == "__main__":

test02()

# 注意事项

- 虚拟环境需要切换到你使用的环境
- 软件工具如果原生是英文的,就不要使用中文的,会出现很多bug
# 错误解决

UnavailablelnvalidChannel: HTTP 403FORBIDDEN for channel anaconda/pkgs/msys2<https://mirrors.ustc.edu.cn/anaconda /pkg>这个错误是因为清华镜像里的anaconda/pkgs/free 这个旧仓库已经被废弃了,所以conda 访问时返回403 FORBIDDEN。

## 初始化错误

分享连接:https://chat.deepseek.com/share/t1082ar1abitdak83w

### 1.

以管理员身份运行PowerShell右键点击PowerShell,选择"以管理员身份运行"2.在管理员PowerShell 中运行:

Set-ExecutionPolicy RemoteSigned -Force3.确认修改Get-ExecutionPolicy4.重新初始化Conda关闭当前PowerShell,打开新的PowerShell(普通权限即可),然后运行:

conda init powershell5.重启vscode 工具conda activate myenv基本能搞定

## 运行时候错误

如果在运行py 代码的时候出现如下错误D:\anaconda3\shell\condabin\conda-hook.ps1 : 无法加载文件D:\anaconda3\shell\condabin\conda-hook.ps1,因为在此系统上禁止运行脚本。

有关详细信息,请参阅https:/go.microsoft.com/fwlink/?LinkID=135170 中的about_E xecution_Policies。

解决方案:到Anaconde 终端去执行Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser 命令,如下图:

# 免费算力获取

## 免费算力资源

新用户会有代金券或者免费试用小时赠送。

魔搭: GPU100 小时免费学习(作业)https://modelscope.cn/AutoDL: GPUhttps://www.autodl.com/趋动云: GPUhttps://www.virtaicloud.com/青云:

https://www.qingcloud.com/https://www.coreshub.cn/恒源云:

https://gpushare.com/如果免费的都用完了,那后续的可以用收费的

# 块钱一个小时左右。

注意:使用免费的时候如果不用就关闭服务器,否则几百个小时可能很快就耗光了,所以省着点用。

# Pytorch

深度学习和算法必须要使用到Pytorch,是一个框架工具,不是一门语言。

常见语言:cc plus plus(c++),c#,java ,go ,javascript把一些复杂的算法步骤封装,用户可以直接开箱即用,比如很复杂反向传播就封装了,直接使用一个函数你就可以实现。

官网:https://pytorch.org/

## 框架介绍与安装

本章节主要带领大家学习使用深度学习框架PyTorch:

他是一个开发框架(深度学习的开发框架),是神经网络深度学习的开发框架,将对应的一些复杂的算法过程等操作封装(面相对象特征之一),可以开箱即用(比如反向传播的算法【高数:偏导数+链式法则(复合函数求导)】是PyTorch 已经封装好了)。

软件领域的所有框架都是对原生代码进行封装,目的简化开发流程,让开发者把更多的精力放到业务分析。

### PyTorch 介绍

在2017 年1月, Facebook(meta)的人工智能研究院(FAIR) 向世界推出了PyTorch. 这个基于Torch 的框架, 以其Python 语言作为基础, 同时为深度学习研究者和开发者提供了两大核心优势:

一是强大的GPU(显卡) ,NPU(华为的昇腾)加速张量计算能力, 其并行计算能力在当时与NumPy相媲美.二是内置的自动微分系统(自动反向传播), 使得构建深度神经网络变得更加直观和高效.2018 年10月, 在NeurIPS 2018 会议上, Facebook 宣布了PyTorch 1.0 的发布. 这个版本的推出, 标志着PyTorch 在商业化进程中取得了重要进展.Pytorch/ Tonsor Flow(Tonsor:张量)在2019 年前, TensorFlow(这是另外一个深度学习的开发框架)一直作为深度学习系统中的领头存在, 而以2019 年为分界线, Pytorch 异军突起, 逐渐成为了开发者和研究人员最为喜爱的框架. 随着Pytorch 的不断普及和完善, 其生态也越发蓬勃.在AI 领域, huggingface(微调的时候会在上面下载一些依赖)社区的开源的transformers 库使用pytorch实现了市面上绝大多数开源的预训练模型.微软的分布式训练框架deepspeed 也支持Pytorch, 由于Pytorch 备受研究人员的青睐, 近年来绝大多数开源神经网络架构都采用Pytorch 实现.学长面试遇到的问题基本信息易用性部署社区与生态TensorFlow Google 开发,2015 年发布学习曲线陡,API 复杂部署的工具齐全大厂生产环境常用社区还是很活跃,毕竟是老大哥,尤其是在工业界PyTorchMeta开发,2016 年学习成本低,调试体验好部署能力越来越强在移动端和浏览器生态弱于Tensorflow在学术界更占主导,大多数的新的论文和开源模型都用它

### PyTorch 安装

需要先安装虚拟环境就是conda 环境安装:

安装:pipinstall依赖的名字==版本号conda install torch==2.5.0pip install torch==2.5.0Torch 的版本与硬件的关系很大,AI 匹配一个版本出来即可。

- 下载依赖要注意
- 以后在开发中任何软件或者工具的版本不要用最高的(不稳定,可能还是测试版)
- 一个项目中会同时使用到多个依赖,依赖之间会有版本的匹配问题
(通过AI 可以解决90%的问题),

- 另外的10% 还是靠我们自己(AI 可以取代初级工程师),
比如你要训练一个机器臂抓取目标物体(这种任务不是对与错的任务),该任务会用到强化学习+马尔可夫决策,这个时候靠AI 就很难。

PyTorch 是—个Python 深度学习框架(使用python 为基础开发出来的一个工具),它将数据封装成张量(Tensor)来进行运算。PyTorch 中的张量就是:元素为同—种数据类型的多维矩阵。之前的向量就是张量一种特殊形式。

向量:

,是一个一维度张量(后续会详细分析)向量就是一种特殊的张量, 张量的维度多(可能有3 维4 维或者更高)标量:0.23

### 张量的概念

要训练模型需要将数据转换成张量。

张量就是AI 里用来表示所有数据(如图片、文字、视频)的多维数组,它是一种模型训练和推理的“通用货币”,让计算机能高效地进行复杂的数学计算和模型训练。

- 模型训练:本质是找出神经网络的最优权重的过程(了解)
- 模型的推理:使用训练模型得出结论,
比如我们使用ChatGpt 生成内容的过程就是推理,因果模型(内容是逐字生成的)张量的核心是“多维数组”:它可以是一个数(0 维)、一串数(1 维向量)、一个表格(2 维矩阵),或更高维的数据块(如3 维的彩色图片)。

作用是“模型的通用货币”:AI 模型吃的(输入数据)、记的(模型参数)、吐的(预测结果)都是张量,所有计算都围绕它进行。

后面会学习向量数据库:将数据转换成张量(向量)再存入到数据库关键是“高效”:这种统一的格式便于计算机进行大规模的并行计算,这是深度学习能成功的关键。

### 张量的基本创建方式

如果现在没有安装conda暂时就直接在当前python 环境安装(pip install )Docker 解决了环境隔离,可以实现每个项目有独立的环境,Anoconda 和docker 有相似之处。

1. torch.tensor(数字):根据指定数据创建张量2. torch.Tensor 根据形状创建张量(比如2 行3 列), 其也可用来创建指定数据的张量3. torch.IntTensor 、torch.FloatTensor 、torch.DoubleTensor 创建指定类型的张量condaactivate名称import torch1.由任意同类型元素组成的数组对象2.针对数组能快速的进行数学运算3.线性代数、傅里叶变换、随机数生成import numpy as np方便后续使用def test01():

data = torch.tensor(10)print(data)print("-" * 50)data 为float64, 下面代码也使用该类型data = np.random.randn(2, 3)data = torch.tensor(data)print(data)print("-" * 50)float32data = [[10.0, 20.0, 30.0], [40.0, 50.0, 60.0]]data = torch.tensor(data)print(data)def test02():

dtype 为float32: 1.2822*10^(-42)data = torch.Tensor(2, 3)print(data)data = torch.Tensor([10])print(data)data = torch.Tensor([10, 20])print(data)def test03():

int32 的张量data = torch.IntTensor(2, 3)print(data)data = torch.IntTensor([2.5, 3.3])print(data)data = torch.ShortTensor()data = torch.LongTensor()data = torch.FloatTensor()data = torch.DoubleTensor()if __name__ == "__main__":

test03()程序输出结果:

tensor(10)tensor([[ 0.1345,0.1149,0.2435],tensor([[10., 20., 30.],tensor([[0.0000e+00, 3.6893e+19, 2.2018e+05],1.1625e+33]])tensor([10.])tensor([10., 20.])tensor([[0, 1610612736, 1213662609],156041223,1]], dtype=torch.int32)tensor([2, 3], dtype=torch.int32)

### 创建线性和随机张量

1.torch.arange 和torch.linspace创建线性张量2.torch.random.init_seed 和torch.random.manual_seed 随机种子设置在计算机领域中的随机数种子3.torch.randn 创建随机张量import torchdef test01():

4 6 8 ]data = torch.arange(0, 10, 2)print(data)data = torch.linspace(0, 11, 10)print(data)def test02():

torch.manual_seed(100)data = torch.randn(2, 3)print(data)torch.manual_seed(100)data = torch.randn(2, 3)print(data):取得默认的随机数种子(在没有手工指定之前)print("随机数种子:", torch.random.initial_seed())torch.random.manual_seed(100)print("随机数种子:", torch.random.initial_seed())if __name__ == "__main__":

test02()程序输出结果:

tensor([[ 0.3607, -0.2859, -0.3938],tensor([[ 0.3607, -0.2859, -0.3938],随机数种子: 100随机数种子: 100import torchdef test01():

data = torch.arange(0, 10, 2)print(data)data = torch.linspace(0, 11, 2)print(data)def test02():

torch.manual_seed(42)data = torch.randn(2, 3)print(data)torch.manual_seed(100)data = torch.randn(2, 3)print(data)def test03():

形状是(2,3)data = torch.zeros(2, 3)print("全0 张量:\n", data)data = torch.ones(2, 3)print("全1 张量:\n", data)

# 表示3 行3 列

data = torch.eye(3)print("单位张量:\n", data)比如后续的Transformer 架构中就会用到形状维度def test04():

data = torch.randn(2, 3)print("张量:", data)print("-" * 50)print("形状shape:", data.shape)print("数据类型dtype:", data.dtype)print("设备device:", data.device)当前张天亮是多少维度print("维度ndim:", data.ndim)print("元素个数numel:", data.numel())print("大小size:", data.size())def test05():

data = torch.arange(12)print("原始张量:", data)是一行,现在改变为3 行4 列data_view = data.view(3, 3)print("原张量", data.shape)print("view(2,6):\n", data_view)print("新张量", data_view.shape)

# 行4 列的张量

有两个组合到一起变成了3 维张量data_reshaped = torch.randn(2, 3, 4)print("原始内容:", data_reshaped)print("原始形状:", data_reshaped.shape)data_flatten = data_reshaped.flatten()print("展平后形状:", data_flatten.shape)print("展平后内容:", data_flatten)if __name__ == "__main__":

print("\n" + "=" * 50)print("test05 - 改变形状")print("=" * 50)test05()5.1.6 创建0 和1 张量(自己去完成)

# torch.ones 和torch.ones_like

:创建全1 张量

# torch.zeros 和torch.zeros_like

:创建全0 张量3.torch.full 和torch.full_like:创建全为指定值张量import torchdef test01():

data = torch.zeros(2, 3)print(data)data = torch.Tensor([[1, 2, 3, 4], [1, 2, 3, 4]])data = torch.zeros_like(data)print(data)def test02():

data = torch.ones(2, 3)print(data)data = torch.ones_like(data)print(data)def test03():

data = torch.full([2, 3], 10)print(data)data = torch.full_like(data, 20)print(data)if __name__ == "__main__":

test03()程序输出结果:

tensor([[0., 0., 0.],tensor([[0., 0., 0.],tensor([[1., 1., 1.],tensor([[1., 1., 1.],tensor([[10, 10, 10],tensor([[20, 20, 20],5.1.7 张量元素类型转换(自己去完成)1. tensor.type(torch.DoubleTensor) :目标类型作为函数的参数传递2. torch.double() :函数的名称就是要转换的目标类型import torchdef test():

data = torch.full([2, 3], 10)print(data.dtype)data 元素类型转换为float64 类型data = data.type(torch.DoubleTensor)print(data.dtype)data = data.double()print(data.dtype)if __name__ == "__main__ ":

test()程序输出结果:

torch.int64torch.float64torch.float64

### 指定运算设备

PyTorch 默认会将张量创建在CPU 控制的内存中, 即: 默认的运算设备为CPU。我们也可以将张量创建在GPU 上,在GPU 上可以加快模型的训练。将张量(张量是模型训练或者推理的通用数据货币)移动到GPU上有两种方法:

1.使用cuda()方法(函数),可以指定GPU 卡数(cuda:0)2.直接在GPU 上创建张量,创建张量的时候直接指定设备3.使用to 函数可以将在A 设备(CPU)的张量移动到B 设备import torchdef test01():

data = torch.tensor([10, 20, 30])print("存储设备:", data.device)data = data.cuda()print("存储设备:", data.device)data = data.cpu()print("存储设备:", data.device)def test02():

data = torch.tensor([10, 20, 30], device="cuda:0")print("存储设备:", data.device)data = data.cpu()print("存储设备:", data.device)def test03():

data = torch.tensor([10, 20, 30])print("存储设备:", data.device)data = data.to("cuda:0")print("存储设备:", data.device)def test04():

data1 = torch.tensor([10, 20, 30], device="cuda:0")data2 = torch.tensor([10, 20, 30])print(data1.device, data2.device)data2 = data2.to("cuda:0")data = data1 + data2print(data)if __name__ == "__main__":

test04()程序输出结果:

存储设备: cpu存储设备: cuda:0存储设备: cpu存储设备: cuda:0存储设备: cpu存储设备: cpu存储设备: cuda:0cuda:0 cpu模型训练的时候一般是GPU 上,国产硬件是NPU(昇腾) ,此时就会涉及到模型的转移。

6. 张量形状操作(重点)Transformer 中的源码中就会使用到张量形状的转换(比如多头注意力计算的时候)上节课解过:reshape()和view()要求:原张量的元素个数要和转换后的张量的元素的个数要相同,要掌握,否则后面Transformer 的底层架构没法理解学习目标掌握reshape, transpose, permute, view, contigous, squeeze, unsqueeze 等函数使用在我们后面搭建网络模型时,数据都是基于张量形式的表示,网络层与层之间很多都是以不同的shape 的方式进行表现和运算,我们需要掌握对张量形状的操作,以便能够更好处理网络各层之间的数据连接。

### reshape 函数的用法

reshape 函数可以在保证张量数据不变的前提下改变数据的维度,将其转换成指定的形状,在后面的神经网络学习时,会经常使用该函数来调节数据的形状,以适配不同网络层之间的数据传递。

import torchimport numpy as npdef test():

data = torch.tensor([[10, 20, 30], [40, 50, 60]])shape 属性或者size 方法都可以获得张量的形状print(data.shape, data.shape[0], data.shape[1])print(data.size(), data.size(0), data.size(1))print(data)print("- " * 50)reshape 函数修改张量形状new_data = data.reshape(1, 6)print(new_data.shape)print(new_data)data[0, 0] = 1000print(new_data)print(data)if __name__ == "__main__":

test()torch.Size([2, 3]) 2 3torch.Size([2, 3]) 2 3tensor([[10, 20, 30],- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -torch.Size([1, 6])tensor([[10, 20, 30, 40, 50, 60]])tensor([[1000,20,30,40,50,60]])tensor([[1000,20,30],40,50,60]])Reshape 函数转换的参数的乘积要等于原始数据你的元素数量。

### transpose 和permute 函数的使用

transpose 函数可以实现交换张量形状的指定维度, 例如: 一个张量的形状为(2, 3, 4) 可以通过transpose 函数把3 和4 进行交换, 将张量的形状变为(2, 4, 3),一次可以交换两个维度permute 函数可以一次交换更多的维度。

import torchimport numpy as npdef test():

data = torch.tensor(np.random.randint(0, 10, [3, 4, 5]))

# 和2 是维度的索引

new_data = torch.permute(data, [1, 2, 0])print("new_data.shape:", new_data.size())if __name__ == "__main__":

test()data.shape: torch.Size([3, 4, 5])data.shape: torch.Size([3, 5, 4])new_data.shape: torch.Size([4, 5, 3])new_data.shape: torch.Size([4, 5, 3])transpose :可以处理两个维度permute :可以处理多个维度

- transpose
和permute处理之后的张量被分散了,不再是保存到连续的内存空间了。

### view 和contigous 函数的用法

view 函数也可以用于修改张量的形状(和reshape 相似),但是其用法比较局限,只能用于存储在整块内存中的张量(张量是保存在连续的内存空间的时候才可以使用)。在PyTorch 中,有些张量是由不同的数据块组成的,它们并没有存储在整块的内存中,view 函数无法对这样的张量进行变形处理,例如: 一个张量经过了transpose 或者permute 函数的处理之后,就无法使用view 函数进行形状操作import torchimport numpy as npdef test():

data = torch.tensor([[10, 20, 30], [40, 50, 60]])print("data shape:", data.size())new_data = data.view(3, 2)print("new_data shape:", new_data.shape)new_data = torch.transpose(data, 0, 1)print("new_data:", new_data.is_contiguous())one_data = new_data.contiguous()print(one_data.is_contiguous())print(new_data.is_contiguous())new_data = new_data.contiguous().view(2, 3)print("new_data shape:", new_data.shape)if __name__ == "__main__":

test()data shape: torch.Size([2, 3])new_data shape: torch.Size([3, 2])data: Truenew_data: FalseTrueFalsenew_data shape: torch.Size([2, 3])

- viwe 函数要求操作的张量保存在连续的内存空间
- contiguous 本质是返回一个新张量,新张量的数据存储和原张量相同,但是新张量使用整块内存
总结:

- view
: 元素的个数要和原始的张量的元素个数要相等,只能操作保存在连续空间的张量

- reshape
: 元素的个数要和原始的张量的元素个数要相等,可以操作保存在不连续空间的张量

- transpose
: 一次可以操作两个维度,本质就是让两个维度进行交换,会使张量在存储的时候分散

- permute
:一次可以操作多个维度,会让张量分散在不同的内存块中

- contiguous: 让保存在不同内存块中的张量连续
### squeeze 和unsqueeze 函数的用法

Squeeze 函数用删除shape 为1 的维度,比如说你调用了别人的API,返回的数据有些维度是多余的,此时可以使用squeeze 将多余的维度去掉。

unsqueeze 增加一个维度,比如说你使用的模型需要4 维的张量,但是当前的数据是3 维的此时可以unsqueeze 增加一个维度以匹配模型等场景。

import torchimport numpy as npdef test():

data = torch.tensor(np.random.randint(0, 10, [2, 3, 10, 5]))print("data shape:", data.size())new_data = data.unsqueeze(1)print("new_data shape:", new_data.size())if __name__ == "__main__":

test()data shape: torch.Size([1, 3, 1, 5])new_data shape: torch.Size([3, 5])new_data shape: torch.Size([1, 3, 5])new_data shape: torch.Size([1, 3, 1, 5, 1])

### 小节

本小节带着同学们学习了经常使用的关于张量形状的操作,我们用到的主要函数有:

1.reshape 函数可以在保证张量数据不变的前提下改变数据的维度.2.transpose 函数可以实现交换张量形状的指定维度, permute 可以一次交换更多的维度.3.view 函数也可以用于修改张量的形状, 但是它要求被转换的张量内存必须连续,所以一般配合contiguous 函数使用.4.squeeze 和unsqueeze 函数可以用来增加或者减少维度.补充:

- 给定形状如何写出张量
- 形状中的
维度= 中括号层数size = 每一层中元素的个数(数据块数量)5:表示第4 个维度的尺寸==5(就是这个维度包含的元素的个数)1: 表示第3 个维度的尺寸==1(就是这个维度包含的元素的个数)3: 表示第2 个维度的尺寸==3(就是这个维度包含的元素的个数)2:表示第1 个维度的尺寸==2(就是这个维度包含的元素的个数)

# 张量的广播机制

当两个张量形状不一样,但又可以“对得上”时,程序会自动把较小的张量“扩展”成较大的形状,再进行运算。

## 观察代码

import torchif __name__ == "__main__":

data_1 = torch.tensor([1, 2, 3])data_2 = torch.tensor(10)data_3 = data_1 + data_2print(data_3)print("-" * 20)data_1 = torch.tensor([[1, 2, 3], [1, 2, 3]])data_2 = torch.tensor([10, 20, 30])data_3 = data_1 + data_2print(data_3)print("-" * 20)data_1 = torch.tensor([[1, 2, 4, 5], [1, 2, 4, 5]])data_2 = torch.tensor([[10], [10], [20]])data_3 = data_1 + data_2print(data_3)7.2最简单:一个数字和一个张量假设:

A = [1, 2, 3]B = 10执行:A + B结果是:[1, 2, 3] + [10, 10, 10] == [11, 12, 13]这里其实并没有真的把10 复制成[10,10,10],而是可以理解成发生了广播:

所以:

## 二维张量就更有意思了

假设:

A =它的形状是:(2, 3)然后:B = [10, 20, 30]B 的形状是:(3)现在:A + B ,会发生广播。

可以把它想象成:

AB于是:

=这里最关键的是:B 原来只有一行,但它被“广播”到了两行。

所以:

A.shape = (2, 3)B.shape =(3,)可以进行运算。

7.4 为什么(2,3) 和(3,) 可以?

这里是广播最重要的规则。

从右往左比较维度。

比如:

A: (2, 3)B:

(3)对齐:

A: (2, 3)B: (3)看最右边:3 和3相同,所以可以。

左边:2 和空B 没有这一维。

可以理解成B 自动补成:(1, 3)然后:

(2, 3)(1, 3)第一维2 和1:1 可以广播成2所以最终:(2, 3)

## 再看一个非常常见的例子

A.shape = (2, 3)B.shape = (2, 1)比如:

A =B =执行:

A + B广播之后相当于:

+结果:

所以:

(2,3)(2,1)可以广播。

因为:

# 和2 →相同

# 和1 →1 可以扩展

7.6什么情况下不能广播?

例如:

A.shape = (2, 3)B.shape = (2, 2)对齐:

A: (2, 3)B: (2, 2)最右边:

# vs 2

既不相同,也没有1。

所以:❌不能广播import torchdef test_broadcast(data_1, data_2, name):

print("=" * 50)print(name)print(f"data_1 =\n{data_1}")print(f"data_1.shape = {data_1.shape}")print(f"data_2 =\n{data_2}")print(f"data_2.shape = {data_2.shape}")try:

data_3 = data_1 + data_2print("\n✅可以广播")print(f"结果=\n{data_3}")print(f"结果shape = {data_3.shape}")except RuntimeError:

print("\n❌不能广播")if __name__ == "__main__":

data_1 = torch.tensor([1, 2, 3])data_2 = torch.tensor(10)test_broadcast(data_1, data_2, "例子1:标量+ 一维张量")data_1 = torch.tensor([[1, 2, 3], [4, 5, 6]])data_2 = torch.tensor([10, 20, 30, 40])test_broadcast(data_1, data_2, "例子6:(2,3) + (4,)")

## 你可以记住这条规则

两个张量能不能广播:

从最后一个维度开始往前比较,每一维必须满足:

1两个数字相同2其中一个是13其中一个张量没有这一维上面三个条件只要满足一个即可例如:

(2, 3, 4)(3, 1)右边开始:

# vs 1

- 可以
# vs 3

- 可以
# vs 空→可以

所以可以广播。
