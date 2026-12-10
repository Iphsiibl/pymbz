"""测试包。

conftest 在导入任何业务模块之前把 DATABASE_URL 指到内存库，
避免测试在仓库里生成数据库文件（正式库在 data/mbz.db）。
"""
