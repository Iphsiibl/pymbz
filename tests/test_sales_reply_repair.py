"""话术闸门的「按句修剪」：能修就不整段降级。

背景：违规往往只有一句（模型顺口加了"学费大概八千"），整段换模板会让
回复一眼假；删掉那一句、其余保留模型措辞，用户体感完全不同。
所以每条都钉住「删了什么、留了什么、修不动时怎么办」。
"""

from __future__ import annotations

from contexts.sales_assistant.domain.ports import FaqHit, ReplyRequest
from contexts.sales_assistant.domain.value_objects import (
    CategoryTree,
    Course,
    GuidanceAction,
    Intent,
    IntentKind,
)
from contexts.sales_assistant.infrastructure.reply import (
    LLMReplyComposer,
    repair_reply,
    reply_is_acceptable,
)
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter

ML_COURSE = Course(
    course_id="course_001",
    title="机器学习入门",
    duration_seconds=5400,
    description="从零入门机器学习",
    subject_level1="人工智能",
    subject_level2="机器学习",
)


def _recommend() -> ReplyRequest:
    return ReplyRequest(
        intent=Intent(
            level1="人工智能",
            level2="机器学习",
            kind=IntentKind.COURSE_INTRO,
            action=GuidanceAction.RECOMMEND,
        ),
        courses=(ML_COURSE,),
        tree=CategoryTree(levels={"人工智能": ("机器学习",)}),
        history=(),
    )


def _ask_level1() -> ReplyRequest:
    return ReplyRequest(
        intent=Intent(kind=IntentKind.UNCLEAR, action=GuidanceAction.ASK_LEVEL1),
        courses=(),
        tree=CategoryTree(levels={"人工智能": ("机器学习",)}),
        history=(),
    )


def _faq() -> ReplyRequest:
    hit = FaqHit(
        faq_id="faq_017",
        question="学费多少钱？怎么收费？",
        answer="学费按课程不同，具体以当期为准。",
        category="enrollment",
        score=0.91,
    )
    return ReplyRequest(
        intent=Intent(kind=IntentKind.ENROLLMENT, action=GuidanceAction.ANSWER_FAQ),
        courses=(),
        tree=CategoryTree(),
        history=(),
        faq_hits=(hit,),
    )


# ------------------------------------------------------------------ 修剪


def test_drops_offending_sentence_and_keeps_the_rest() -> None:
    request = _recommend()
    text = (
        "人工智能方向的机器学习有《机器学习入门》。"
        "这门课学费大概八千。"
        "想了解课程内容，可以留个联系方式。"
    )

    repaired = repair_reply(text, request)

    assert repaired is not None
    assert "学费" not in repaired
    assert "《机器学习入门》" in repaired
    assert "留个联系方式" in repaired


def test_repair_output_is_original_wording_not_template() -> None:
    """修剪保留模型措辞——这是它比整段降级有价值的全部理由。"""
    request = _recommend()
    text = "《机器学习入门》讲监督学习与模型评估。价格方面很划算。可以留个联系方式详聊。"
    repaired = repair_reply(text, request)
    assert repaired == "《机器学习入门》讲监督学习与模型评估。可以留个联系方式详聊。"


def test_commitment_sentence_is_removed() -> None:
    request = _recommend()
    text = "《机器学习入门》从零讲起。我们保证包就业。可以留个联系方式。"
    repaired = repair_reply(text, request)
    assert repaired is not None
    assert "包就业" not in repaired
    assert "《机器学习入门》" in repaired


def test_single_sentence_cannot_be_repaired() -> None:
    """只有一句时删掉就什么都不剩，没用。"""
    assert repair_reply("学费大概八千。", _recommend()) is None


def test_clean_text_returns_none() -> None:
    """没有违规句就不该走修剪分支，避免无谓改写。"""
    text = "《机器学习入门》讲监督学习。可以留个联系方式详聊。"
    assert reply_is_acceptable(text, _recommend()) is True
    assert repair_reply(text, _recommend()) is None


def test_returns_none_when_structure_breaks_after_removal() -> None:
    """删完句数够了但结构不达标（ASK_LEVEL1 必须提到四个方向）→ 修不了，交给兜底。"""
    text = "我们有四个方向可以选。学费很便宜。"
    assert repair_reply(text, _ask_level1()) is None


def test_faq_keeps_source_terms_but_drops_added_price() -> None:
    """原文自己写过「学费」可以沿用；模型额外加的价格句才删。"""
    request = _faq()
    text = "学费按课程不同，具体以当期为准。现在报名立减 2000 元。可以留个联系方式。"
    repaired = repair_reply(text, request)
    assert repaired is not None
    assert "学费按课程不同" in repaired
    assert "2000" not in repaired
    assert "留个联系方式" in repaired


def test_faq_unrepairable_when_digit_not_in_source() -> None:
    """单句级不查数字完整性，所以「服务 36 个月」这种编造整段修不了 → 走原文。"""
    request = _faq()
    text = "学费按课程不同，具体以当期为准。服务期一共 36 个月。"
    assert repair_reply(text, request) is None


def test_drops_dangling_contrast_after_removal() -> None:
    """删了「学费八千」，「但可以分期」就失去指代，留着读起来没头没尾。"""
    request = _recommend()
    text = (
        "《机器学习入门》从零讲起。"
        "学费大概八千。"
        "但可以分期。"
        "想了解更多可以留个联系方式。"
    )
    repaired = repair_reply(text, request)
    assert repaired is not None
    assert "学费" not in repaired
    assert "但可以分期" not in repaired
    assert "《机器学习入门》从零讲起。" in repaired
    assert "想了解更多可以留个联系方式。" in repaired


def test_keeps_normal_continuation_sentence() -> None:
    """不是承接句的正常句子不能误删。"""
    request = _recommend()
    text = "《机器学习入门》从零讲起。学费大概八千。课程还配了实战项目。"
    repaired = repair_reply(text, request)
    assert repaired is not None
    assert "课程还配了实战项目。" in repaired


# ------------------------------------------------------------------ 接入 compose


def test_compose_uses_repair_instead_of_fallback() -> None:
    text = "人工智能方向的机器学习有《机器学习入门》。这门课学费大概八千。可以留个联系方式。"
    result = LLMReplyComposer(FakeLLMAdapter(responses=[text])).compose(_recommend())

    assert result.repaired is True
    assert result.degraded is False
    assert "学费" not in result.text
    assert "《机器学习入门》" in result.text


def test_compose_falls_back_when_unrepairable() -> None:
    result = LLMReplyComposer(FakeLLMAdapter(responses=["学费八千。"])).compose(_recommend())

    assert result.repaired is False
    assert result.degraded is True
    assert "《机器学习入门》" in result.text  # 确定性兜底会带上真实课程名


def test_compose_stream_replaces_with_repaired_text() -> None:
    """流式：已推出的违规内容必须被 replace 覆盖，且替换成修剪版而不是模板。"""
    text = "人工智能方向的机器学习有《机器学习入门》。这门课学费大概八千。可以留个联系方式。"
    pieces = list(LLMReplyComposer(FakeLLMAdapter(responses=[text])).compose_stream(_recommend()))

    final = pieces[-1]
    assert final.replaced is True
    assert final.final is not None
    assert "学费" not in final.final
    assert "留个联系方式" in final.final
    assert "想了解课程内容或上课安排" not in final.final


def test_compose_stream_falls_back_when_unrepairable() -> None:
    pieces = list(
        LLMReplyComposer(FakeLLMAdapter(responses=["学费八千。"])).compose_stream(_recommend())
    )
    final = pieces[-1]
    assert final.replaced is True
    assert "《机器学习入门》" in final.final
