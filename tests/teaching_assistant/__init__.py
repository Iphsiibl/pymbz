"""智能助教（teaching_assistant）领域测试。

放在根 `tests/` 下是因为 pytest 的 `testpaths = ["tests"]` 只收集这里：
测试若留在 `contexts/teaching_assistant/tests/`，CI 的 `pytest` 不会收集，
覆盖率会把该领域算成 0%（PR #105 的 CI 失败即由此引起）。

本包自带 conftest.py（FakeEmbedding / FakeRetrieval / FakeExplainer /
FakeRepo 与 `fakes` 夹具），不污染根 conftest.py。
"""
