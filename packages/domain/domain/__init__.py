from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum


class Role(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    OPERATOR = "operator"
    DEVELOPER = "developer"
    REVIEWER = "reviewer"
    AUDITOR = "auditor"
    MEMBER = "member"


class AccessTier(str, Enum):
    """ADR-0002 access tier: independent of the technical Role. Default is the lowest."""

    SUPER_ADMIN = "super_admin"
    SUBSCRIBER = "subscriber"
    CHAT_USER = "chat_user"


DEFAULT_ACCESS_TIER = AccessTier.CHAT_USER


class AutonomyLevel(IntEnum):
    L1_SUGGEST = 1
    L2_INTERNAL = 2
    L3_LIMITED = 3
    L4_DELEGATED = 4
    L5_BOUNDED_AUTO = 5


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AgentState(str, Enum):
    CREATED = "created"
    QUEUED = "queued"
    STARTING = "starting"
    RUNNING = "running"
    WAITING = "waiting"
    DEGRADED = "degraded"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"
    QUARANTINED = "quarantined"


ALLOWED_AGENT_TRANSITIONS: dict[AgentState, set[AgentState]] = {
    AgentState.CREATED: {AgentState.QUEUED, AgentState.STOPPED},
    AgentState.QUEUED: {AgentState.STARTING, AgentState.FAILED, AgentState.STOPPED},
    AgentState.STARTING: {AgentState.RUNNING, AgentState.FAILED, AgentState.QUARANTINED},
    AgentState.RUNNING: {AgentState.WAITING, AgentState.DEGRADED, AgentState.STOPPING, AgentState.FAILED},
    AgentState.WAITING: {AgentState.RUNNING, AgentState.STOPPING, AgentState.FAILED},
    AgentState.DEGRADED: {AgentState.RUNNING, AgentState.QUARANTINED, AgentState.STOPPING},
    AgentState.STOPPING: {AgentState.STOPPED, AgentState.FAILED},
    AgentState.STOPPED: {AgentState.QUEUED},
    AgentState.FAILED: {AgentState.QUEUED, AgentState.STOPPED},
    AgentState.QUARANTINED: {AgentState.STOPPED},
}


def validate_agent_transition(current: AgentState, target: AgentState) -> bool:
    return target in ALLOWED_AGENT_TRANSITIONS.get(current, set())


class TaskStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"
    PLANNING = "planning"
    AWAITING_APPROVAL = "awaiting_approval"
    RUNNING = "running"
    RETRYING = "retrying"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    BLOCKED = "blocked"
    PENDING_APPROVAL = "pending_approval"  # plan parent awaiting the first-run approval gate


ALLOWED_TASK_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.PENDING: {TaskStatus.QUEUED, TaskStatus.BLOCKED, TaskStatus.CANCELLED, TaskStatus.EXPIRED},
    TaskStatus.BLOCKED: {TaskStatus.QUEUED, TaskStatus.CANCELLED, TaskStatus.EXPIRED},
    TaskStatus.QUEUED: {TaskStatus.PLANNING, TaskStatus.RUNNING, TaskStatus.CANCELLED, TaskStatus.EXPIRED},
    TaskStatus.PLANNING: {TaskStatus.AWAITING_APPROVAL, TaskStatus.RUNNING, TaskStatus.FAILED, TaskStatus.CANCELLED},
    TaskStatus.AWAITING_APPROVAL: {TaskStatus.RUNNING, TaskStatus.CANCELLED, TaskStatus.EXPIRED, TaskStatus.FAILED},
    TaskStatus.RUNNING: {TaskStatus.AWAITING_APPROVAL, TaskStatus.VERIFYING, TaskStatus.RETRYING, TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED},
    TaskStatus.RETRYING: {TaskStatus.RUNNING, TaskStatus.FAILED, TaskStatus.CANCELLED},
    TaskStatus.VERIFYING: {TaskStatus.COMPLETED, TaskStatus.RETRYING, TaskStatus.FAILED},
    TaskStatus.PENDING_APPROVAL: {TaskStatus.BLOCKED, TaskStatus.CANCELLED},
    TaskStatus.COMPLETED: set(),
    TaskStatus.FAILED: {TaskStatus.QUEUED},
    TaskStatus.CANCELLED: set(),
    TaskStatus.EXPIRED: set(),
}


def validate_task_transition(current: TaskStatus, target: TaskStatus) -> bool:
    return target in ALLOWED_TASK_TRANSITIONS.get(current, set())


class MemoryType(str, Enum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    PROFILE = "profile"


class MemoryStatus(str, Enum):
    CANDIDATE = "candidate"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    REJECTED = "rejected"
    DELETED = "deleted"


class Sensitivity(str, Enum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    user_id: str
    role: Role
    correlation_id: str
    trace_id: str
    access_tier: str = "chat_user"
