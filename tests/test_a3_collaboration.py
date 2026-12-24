"""A3 消息契约与正常协作测试；不访问外部服务，不写真实证据目录。"""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from uuid import UUID

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from multi_agent_protocol import (
    AgentMessage,
    AgentRole,
    CriticAgent,
    MessageValidationError,
    MultiAgentCollaboration,
    ParserAgent,
)

TRACE_ID = str(UUID(int=100))
MESSAGE_ID = str(UUID(int=101))
TIMESTAMP = "2026-12-24T10:00:00+00:00"


def review_message(**overrides):
    values = {
        "trace_id": TRACE_ID,
        "message_id": MESSAGE_ID,
        "sender": AgentRole.PARSER,
        "receiver": AgentRole.CRITIC,
        "action": "review_skills",
        "payload": {
            "jd_id": "jd-test",
            "extracted_skills": ["Python"],
            "attempt": 0,
        },
        "timestamp_utc": TIMESTAMP,
    }
    values.update(overrides)
    return AgentMessage(**values)


def test_json_round_trip_preserves_complete_message_contract():
    original = review_message()
    restored = AgentMessage.from_json(original.to_json())

    assert restored == original
    assert json.loads(original.to_json())["trace_id"] == TRACE_ID


def test_default_timestamp_is_real_timezone_aware_utc_not_constant():
    before = datetime.now(timezone.utc)
    message = AgentMessage(
        trace_id=TRACE_ID,
        sender=AgentRole.PARSER,
        receiver=AgentRole.CRITIC,
        action="review_skills",
        payload={"jd_id": "jd-now", "extracted_skills": [], "attempt": 0},
    )
    after = datetime.now(timezone.utc)

    timestamp = datetime.fromisoformat(message.timestamp_utc)
    assert before <= timestamp <= after
    assert timestamp.utcoffset() == timedelta(0)
    assert message.timestamp_utc != "123456789"


def test_z_timestamp_is_normalized_to_utc():
    message = review_message(timestamp_utc="2026-12-24T10:00:00Z")
    assert message.timestamp_utc == "2026-12-24T10:00:00+00:00"


@pytest.mark.parametrize("content", ["not-json", "[]", "null"])
def test_invalid_json_or_non_object_is_rejected(content):
    with pytest.raises(MessageValidationError):
        AgentMessage.from_json(content)


def test_duplicate_json_key_is_rejected_instead_of_silent_overwrite():
    content = review_message().to_json()
    duplicated = content.replace(
        '"action": "review_skills"',
        '"action": "review_skills", "action": "accept"',
        1,
    )
    with pytest.raises(MessageValidationError, match="重复字段"):
        AgentMessage.from_json(duplicated)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("trace_id", "not-a-uuid"),
        ("message_id", "not-a-uuid"),
        ("timestamp_utc", "2026-12-24 10:00:00"),
        ("action", "unknown_action"),
        ("sender", "UnknownAgent"),
    ],
)
def test_invalid_envelope_values_are_rejected(field, value):
    data = review_message().to_dict()
    data[field] = value
    with pytest.raises(MessageValidationError):
        AgentMessage.from_dict(data)


def test_missing_and_extra_envelope_fields_are_rejected():
    missing = review_message().to_dict()
    del missing["trace_id"]
    extra = review_message().to_dict()
    extra["unexpected"] = True

    with pytest.raises(MessageValidationError, match="缺失"):
        AgentMessage.from_dict(missing)
    with pytest.raises(MessageValidationError, match="额外"):
        AgentMessage.from_dict(extra)


def test_action_sender_receiver_direction_is_enforced():
    with pytest.raises(MessageValidationError, match="不允许"):
        review_message(sender=AgentRole.CRITIC, receiver=AgentRole.PARSER)


@pytest.mark.parametrize(
    "payload",
    [
        {"jd_id": "jd", "extracted_skills": "Python", "attempt": 0},
        {"jd_id": "jd", "extracted_skills": ["Python", "Python"], "attempt": 0},
        {"jd_id": "jd", "extracted_skills": [], "attempt": True},
        {"jd_id": "jd", "extracted_skills": [], "attempt": -1},
        {"jd_id": "", "extracted_skills": [], "attempt": 0},
        {"jd_id": "jd", "extracted_skills": [], "attempt": 0, "extra": 1},
    ],
)
def test_invalid_review_payloads_are_rejected(payload):
    with pytest.raises(MessageValidationError):
        review_message(payload=payload)


def test_parser_and_critic_have_separate_real_responsibilities():
    parser = ParserAgent(skill_vocabulary=["Python", "Agent"])
    critic = CriticAgent(required_skills=["Python"])
    collaboration = MultiAgentCollaboration(parser, critic)

    result = collaboration.run(
        "jd-direct", "需要 PYTHON 开发经验。", trace_id=TRACE_ID
    )

    assert result.status == "success"
    assert result.reparse_count == 0
    assert result.validated_skills == ("Python",)
    assert [message.action for message in result.messages] == [
        "review_skills",
        "accept",
    ]
    assert result.messages[0].sender == AgentRole.PARSER
    assert result.messages[1].sender == AgentRole.CRITIC


def test_injected_clock_and_ids_make_collaboration_test_deterministic():
    clock = lambda: datetime(2026, 12, 24, 10, tzinfo=timezone.utc)
    identifiers = iter(str(UUID(int=value)) for value in range(200, 204))
    parser = ParserAgent(clock=clock, id_factory=lambda: next(identifiers))
    critic = CriticAgent(
        required_skills=["Python"],
        clock=clock,
        id_factory=lambda: next(identifiers),
    )
    collaboration = MultiAgentCollaboration(parser, critic)

    result = collaboration.run("jd-fixed", "Python", trace_id=TRACE_ID)

    assert [message.timestamp_utc for message in result.messages] == [TIMESTAMP] * 2
    assert [message.message_id for message in result.messages] == [
        str(UUID(int=200)),
        str(UUID(int=201)),
    ]


def test_each_run_gets_independent_trace_and_does_not_reuse_old_messages():
    collaboration = MultiAgentCollaboration(
        ParserAgent(), CriticAgent(required_skills=["Python"])
    )
    first = collaboration.run("jd-1", "Python")
    second = collaboration.run("jd-2", "Python")

    assert first.trace_id != second.trace_id
    assert len(second.messages) == 2
    assert len(collaboration.trace) == 2
    assert {message.trace_id for message in second.messages} == {second.trace_id}


@pytest.mark.parametrize("max_reparse", [-1, 3, True, 1.5])
def test_reparse_limit_is_bounded_and_strongly_typed(max_reparse):
    with pytest.raises(ValueError):
        MultiAgentCollaboration(
            ParserAgent(),
            CriticAgent(required_skills=["Python"]),
            max_reparse=max_reparse,
        )


def test_critic_rejects_non_review_message():
    critic = CriticAgent(required_skills=["Python"])
    accept = AgentMessage(
        trace_id=TRACE_ID,
        sender=AgentRole.CRITIC,
        receiver=AgentRole.PARSER,
        action="accept",
        payload={
            "jd_id": "jd-test",
            "validated_skills": ["Python"],
            "reparse_count": 0,
        },
    )
    with pytest.raises(MessageValidationError, match="只能审查"):
        critic.review(accept)
