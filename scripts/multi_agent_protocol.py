"""A3 双 Agent 通信契约与确定性协作实现；不调用外部模型或工具。"""

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
from uuid import UUID, uuid4


class AgentRole(str, Enum):
    PARSER = "ParserAgent"
    CRITIC = "CriticAgent"


class MessageValidationError(ValueError):
    """消息不符合 A3 通信契约。"""


ALLOWED_ROUTES = {
    "review_skills": (AgentRole.PARSER, AgentRole.CRITIC),
    "request_reparse": (AgentRole.CRITIC, AgentRole.PARSER),
    "accept": (AgentRole.CRITIC, AgentRole.PARSER),
    "human_review": (AgentRole.CRITIC, AgentRole.PARSER),
}
PAYLOAD_FIELDS = {
    "review_skills": {"jd_id", "extracted_skills", "attempt"},
    "request_reparse": {"jd_id", "missing_skills", "reason", "attempt"},
    "accept": {"jd_id", "validated_skills", "reparse_count"},
    "human_review": {"jd_id", "missing_skills", "reason", "reparse_count"},
}
ENVELOPE_FIELDS = {
    "trace_id",
    "message_id",
    "sender",
    "receiver",
    "action",
    "payload",
    "timestamp_utc",
}


def _utc_now():
    return datetime.now(timezone.utc)


def _new_uuid():
    return str(uuid4())


def _require_exact_keys(value, expected, location):
    if not isinstance(value, dict):
        raise MessageValidationError(f"{location} 必须是 JSON object。")
    actual = set(value)
    if actual != set(expected):
        missing = sorted(set(expected) - actual)
        extra = sorted(actual - set(expected))
        raise MessageValidationError(
            f"{location} 字段不匹配；缺失={missing}，额外={extra}。"
        )


def _require_nonempty_string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise MessageValidationError(f"{field} 必须是非空字符串。")


def _require_uuid(value, field):
    _require_nonempty_string(value, field)
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError) as exc:
        raise MessageValidationError(f"{field} 必须是标准 UUID。") from exc
    if str(parsed) != value.lower():
        raise MessageValidationError(f"{field} 必须使用带连字符的标准 UUID 格式。")


def _require_string_list(value, field, allow_empty=False):
    if not isinstance(value, list):
        raise MessageValidationError(f"{field} 必须是字符串数组。")
    if not allow_empty and not value:
        raise MessageValidationError(f"{field} 不能为空数组。")
    for item in value:
        _require_nonempty_string(item, field)
    if len(value) != len(set(value)):
        raise MessageValidationError(f"{field} 不得包含重复项。")


def _require_nonnegative_int(value, field):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise MessageValidationError(f"{field} 必须是非负整数，且不能是 bool。")


def _normalize_timestamp(value):
    _require_nonempty_string(value, "timestamp_utc")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise MessageValidationError("timestamp_utc 必须是 ISO 8601 时间。") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise MessageValidationError("timestamp_utc 必须包含时区。")
    return parsed.astimezone(timezone.utc).isoformat()


def _validate_payload(action, payload):
    _require_exact_keys(payload, PAYLOAD_FIELDS[action], f"{action}.payload")
    if action == "review_skills":
        _require_nonempty_string(payload["jd_id"], "jd_id")
        _require_string_list(
            payload["extracted_skills"], "extracted_skills", allow_empty=True
        )
        _require_nonnegative_int(payload["attempt"], "attempt")
    elif action == "request_reparse":
        _require_nonempty_string(payload["jd_id"], "jd_id")
        _require_string_list(payload["missing_skills"], "missing_skills")
        _require_nonempty_string(payload["reason"], "reason")
        _require_nonnegative_int(payload["attempt"], "attempt")
    elif action == "accept":
        _require_nonempty_string(payload["jd_id"], "jd_id")
        _require_string_list(payload["validated_skills"], "validated_skills")
        _require_nonnegative_int(payload["reparse_count"], "reparse_count")
    elif action == "human_review":
        _require_nonempty_string(payload["jd_id"], "jd_id")
        _require_string_list(payload["missing_skills"], "missing_skills")
        _require_nonempty_string(payload["reason"], "reason")
        _require_nonnegative_int(payload["reparse_count"], "reparse_count")


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise MessageValidationError(f"JSON 包含重复字段：{key}")
        result[key] = value
    return result


@dataclass(frozen=True)
class AgentMessage:
    """严格消息信封；默认生成真实 UTC 时间和随机 UUID。"""

    sender: AgentRole
    receiver: AgentRole
    action: str
    payload: dict
    trace_id: str
    message_id: str = None
    timestamp_utc: str = None

    def __post_init__(self):
        try:
            sender = AgentRole(self.sender)
            receiver = AgentRole(self.receiver)
        except ValueError as exc:
            raise MessageValidationError("sender 或 receiver 不是已注册的 Agent。") from exc
        if not isinstance(self.action, str) or self.action not in ALLOWED_ROUTES:
            raise MessageValidationError(f"未知 action：{self.action}")
        if ALLOWED_ROUTES[self.action] != (sender, receiver):
            raise MessageValidationError(
                f"action={self.action} 不允许 {sender.value} -> {receiver.value}。"
            )
        if self.message_id is None:
            object.__setattr__(self, "message_id", _new_uuid())
        if self.timestamp_utc is None:
            object.__setattr__(self, "timestamp_utc", _utc_now().isoformat())

        _require_exact_keys(
            self.to_dict(), ENVELOPE_FIELDS, "message"
        )
        _require_uuid(self.trace_id, "trace_id")
        _require_uuid(self.message_id, "message_id")
        object.__setattr__(
            self, "timestamp_utc", _normalize_timestamp(self.timestamp_utc)
        )
        _validate_payload(self.action, self.payload)
        object.__setattr__(self, "sender", sender)
        object.__setattr__(self, "receiver", receiver)
        object.__setattr__(self, "payload", copy.deepcopy(self.payload))

    def to_dict(self):
        return {
            "trace_id": self.trace_id,
            "message_id": self.message_id,
            "sender": self.sender.value if isinstance(self.sender, AgentRole) else self.sender,
            "receiver": (
                self.receiver.value
                if isinstance(self.receiver, AgentRole)
                else self.receiver
            ),
            "action": self.action,
            "payload": copy.deepcopy(self.payload),
            "timestamp_utc": self.timestamp_utc,
        }

    def to_json(self):
        return json.dumps(
            self.to_dict(), ensure_ascii=False, sort_keys=True, allow_nan=False
        )

    @classmethod
    def from_dict(cls, value):
        _require_exact_keys(value, ENVELOPE_FIELDS, "message")
        return cls(**value)

    @classmethod
    def from_json(cls, content):
        if not isinstance(content, str):
            raise MessageValidationError("消息 JSON 必须是字符串。")
        try:
            value = json.loads(
                content,
                object_pairs_hook=_reject_duplicate_keys,
                parse_constant=lambda value: (_ for _ in ()).throw(
                    MessageValidationError(f"非法 JSON 数值：{value}")
                ),
            )
        except json.JSONDecodeError as exc:
            raise MessageValidationError("消息不是合法 JSON。") from exc
        return cls.from_dict(value)


def _message(clock, id_factory, **kwargs):
    timestamp = (clock or _utc_now)()
    if not isinstance(timestamp, datetime):
        raise TypeError("clock 必须返回 datetime。")
    return AgentMessage(
        **kwargs,
        message_id=(id_factory or _new_uuid)(),
        timestamp_utc=timestamp.isoformat(),
    )


class ParserAgent:
    """只负责按受控词表做大小写不敏感的字面技能提取，不声称使用 RAG。"""

    def __init__(
        self,
        skill_vocabulary=("Python", "Agent", "Ontology", "SRE", "Foundry"),
        clock=None,
        id_factory=None,
    ):
        skills = list(skill_vocabulary)
        _require_string_list(skills, "skill_vocabulary")
        self.skill_vocabulary = tuple(skills)
        self.clock = clock
        self.id_factory = id_factory

    def parse(self, raw_text, jd_id, trace_id, attempt=0):
        _require_nonempty_string(raw_text, "raw_text")
        _require_nonnegative_int(attempt, "attempt")
        normalized = raw_text.casefold()
        extracted = [
            skill for skill in self.skill_vocabulary if skill.casefold() in normalized
        ]
        return _message(
            self.clock,
            self.id_factory,
            sender=AgentRole.PARSER,
            receiver=AgentRole.CRITIC,
            action="review_skills",
            trace_id=trace_id,
            payload={
                "jd_id": jd_id,
                "extracted_skills": extracted,
                "attempt": attempt,
            },
        )


class CriticAgent:
    """只负责按明确 required_skills 校验，不执行文本解析。"""

    def __init__(self, required_skills, clock=None, id_factory=None):
        skills = list(required_skills)
        _require_string_list(skills, "required_skills")
        self.required_skills = tuple(skills)
        self.clock = clock
        self.id_factory = id_factory

    def review(self, message):
        if not isinstance(message, AgentMessage) or message.action != "review_skills":
            raise MessageValidationError("CriticAgent 只能审查 review_skills 消息。")
        extracted = message.payload["extracted_skills"]
        missing = [skill for skill in self.required_skills if skill not in extracted]
        if missing:
            return _message(
                self.clock,
                self.id_factory,
                sender=AgentRole.CRITIC,
                receiver=AgentRole.PARSER,
                action="request_reparse",
                trace_id=message.trace_id,
                payload={
                    "jd_id": message.payload["jd_id"],
                    "missing_skills": missing,
                    "reason": "必需技能缺失，需要补充上下文后重解析。",
                    "attempt": message.payload["attempt"],
                },
            )
        return _message(
            self.clock,
            self.id_factory,
            sender=AgentRole.CRITIC,
            receiver=AgentRole.PARSER,
            action="accept",
            trace_id=message.trace_id,
            payload={
                "jd_id": message.payload["jd_id"],
                "validated_skills": extracted,
                "reparse_count": message.payload["attempt"],
            },
        )

    def escalate(self, request):
        if (
            not isinstance(request, AgentMessage)
            or request.action != "request_reparse"
        ):
            raise MessageValidationError("只有 request_reparse 可以转人工复核。")
        return _message(
            self.clock,
            self.id_factory,
            sender=AgentRole.CRITIC,
            receiver=AgentRole.PARSER,
            action="human_review",
            trace_id=request.trace_id,
            payload={
                "jd_id": request.payload["jd_id"],
                "missing_skills": request.payload["missing_skills"],
                "reason": "重解析后仍存在冲突或没有补充上下文，转人工复核。",
                "reparse_count": request.payload["attempt"],
            },
        )


@dataclass(frozen=True)
class CollaborationResult:
    status: str
    trace_id: str
    jd_id: str
    reparse_count: int
    validated_skills: tuple
    missing_skills: tuple
    reason: str
    messages: tuple

    def to_dict(self):
        return {
            "status": self.status,
            "trace_id": self.trace_id,
            "jd_id": self.jd_id,
            "reparse_count": self.reparse_count,
            "validated_skills": list(self.validated_skills),
            "missing_skills": list(self.missing_skills),
            "reason": self.reason,
            "message_count": len(self.messages),
            "messages": [message.to_dict() for message in self.messages],
        }


class MultiAgentCollaboration:
    """有限状态编排：解析 -> 审查 -> 至多 N 次重解析 -> 接受或人工复核。"""

    def __init__(self, parser, critic, max_reparse=1, trace_id_factory=None):
        if not isinstance(parser, ParserAgent) or not isinstance(critic, CriticAgent):
            raise TypeError("parser 和 critic 必须是对应 Agent 实例。")
        if (
            isinstance(max_reparse, bool)
            or not isinstance(max_reparse, int)
            or not 0 <= max_reparse <= 2
        ):
            raise ValueError("max_reparse 必须是 0—2 的整数。")
        self.parser = parser
        self.critic = critic
        self.max_reparse = max_reparse
        self.trace_id_factory = trace_id_factory or _new_uuid
        self.trace = []

    def run(self, jd_id, raw_text, supplemental_text="", trace_id=None):
        _require_nonempty_string(raw_text, "raw_text")
        if not isinstance(supplemental_text, str):
            raise TypeError("supplemental_text 必须是字符串。")
        trace_id = trace_id or self.trace_id_factory()
        _require_uuid(trace_id, "trace_id")
        self.trace = []

        review = self.parser.parse(raw_text, jd_id, trace_id, attempt=0)
        self.trace.append(review)
        while True:
            decision = self.critic.review(review)
            self.trace.append(decision)
            if decision.action == "accept":
                return CollaborationResult(
                    status="success",
                    trace_id=trace_id,
                    jd_id=jd_id,
                    reparse_count=review.payload["attempt"],
                    validated_skills=tuple(decision.payload["validated_skills"]),
                    missing_skills=(),
                    reason="全部必需技能通过审查。",
                    messages=tuple(self.trace),
                )

            can_reparse = (
                review.payload["attempt"] < self.max_reparse
                and bool(supplemental_text.strip())
            )
            if not can_reparse:
                escalation = self.critic.escalate(decision)
                self.trace.append(escalation)
                return CollaborationResult(
                    status="human_review",
                    trace_id=trace_id,
                    jd_id=jd_id,
                    reparse_count=review.payload["attempt"],
                    validated_skills=(),
                    missing_skills=tuple(decision.payload["missing_skills"]),
                    reason=escalation.payload["reason"],
                    messages=tuple(self.trace),
                )

            next_attempt = review.payload["attempt"] + 1
            combined_text = raw_text + "\n" + supplemental_text
            review = self.parser.parse(
                combined_text, jd_id, trace_id, attempt=next_attempt
            )
            self.trace.append(review)


# 保留旧导入名称，但路由已改为显式的有限状态协作，而非按单个 action 猜测。
MultiAgentRouter = MultiAgentCollaboration
