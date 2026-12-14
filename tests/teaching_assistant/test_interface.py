from __future__ import annotations

import pytest
from pydantic import ValidationError

from contexts.teaching_assistant.interface.schemas import (
    AskRequest, AskResponse, SourceSchema,
)
from contexts.teaching_assistant.domain.models import AskResult, SourceRef


def test_ask_request_validation():
    with pytest.raises(ValidationError):
        AskRequest(conversationId="", studentId="s", question="q")
    with pytest.raises(ValidationError):
        AskRequest(conversationId="c", studentId="s", question="")
    req = AskRequest(conversationId="c", studentId="s", question="q")
    assert req.conversationId == "c"


def test_ask_request_guest_tolerates_null_and_missing_student_id():
    """游客体验：未登录时前端可能送 studentId=null 或不传，都按空串处理，不报 422。"""
    assert AskRequest(conversationId="c", studentId=None, question="q").studentId == ""
    assert AskRequest(conversationId="c", question="q").studentId == ""
    # 登录学员不受影响
    assert AskRequest(conversationId="c", studentId="stu_1001", question="q").studentId == "stu_1001"


def test_ask_response_from_result_camel_case():
    src = SourceRef("chap_1", "第1章", "vid_1", "# 标题", "摘录", 0.9)
    result = AskResult(answer="答案", has_evidence=True, sources=[src])
    resp = AskResponse.from_result("conv_1", result)
    d = resp.model_dump()
    assert d["conversationId"] == "conv_1"
    assert d["hasEvidence"] is True
    assert d["sources"][0]["chapterId"] == "chap_1"
    assert d["sources"][0]["chapterTitle"] == "第1章"


def test_source_schema_defaults():
    s = SourceSchema(chapterId="c", chapterTitle="t", videoId="v",
                     anchor="# a", excerpt="e")
    assert s.score == 0.0


def test_no_evidence_response_shape():
    result = AskResult(answer="课件里没有依据", has_evidence=False, sources=[])
    resp = AskResponse.from_result("conv_x", result)
    d = resp.model_dump()
    assert d["sources"] == []
    assert d["hasEvidence"] is False


def test_route_ask_delegates_to_service():
    # 直接调用路由函数体（绕过 Depends 解析），验证编排与 ok 封装
    from contexts.teaching_assistant.interface import routes

    class FakeSvc:
        def ask(self, *, conversation_id, student_id, question):
            assert conversation_id == "c1"
            assert student_id == "stu"
            assert question == "问题"
            return AskResult(answer="答案", has_evidence=True, sources=[])

    req = AskRequest(conversationId="c1", studentId="stu", question="问题")
    body = routes.ask(request=req, service=FakeSvc())
    assert body["code"] == 0
    assert body["data"]["answer"] == "答案"
    assert body["data"]["conversationId"] == "c1"


def test_route_ask_guest_passes_empty_student_id():
    """游客提问：studentId=null 归一为空串传给应用层，落库 user_id 为空。"""
    from contexts.teaching_assistant.interface import routes

    class FakeSvc:
        def ask(self, *, conversation_id, student_id, question):
            assert student_id == ""  # 游客
            return AskResult(answer="答案", has_evidence=False, sources=[])

    req = AskRequest(conversationId="g1", studentId=None, question="游客问题")
    body = routes.ask(request=req, service=FakeSvc())
    assert body["code"] == 0
    assert body["data"]["hasEvidence"] is False
