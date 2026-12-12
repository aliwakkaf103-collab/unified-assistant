from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Generic, Literal, TypeVar
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator

T = TypeVar("T")


class ResponseMeta(BaseModel):
    request_id: str
    schema_version: str = "1.0"


class ApiEnvelope(BaseModel, Generic[T]):
    data: T
    meta: ResponseMeta


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | list[Any] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorDetail
    meta: ResponseMeta


class CloudEvent(BaseModel):
    specversion: str = "1.0"
    id: str = Field(default_factory=lambda: str(uuid4()))
    source: str
    type: str
    subject: str
    time: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    tenantid: str
    correlationid: str
    datacontenttype: str = "application/json"
    data: dict[str, Any] = Field(default_factory=dict)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    tenant_name: str = Field(min_length=2, max_length=120)
    tenant_slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9-]+$")
    invite_code: str | None = None
    email_code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")


class InviteCreateRequest(BaseModel):
    max_uses: int = Field(default=1, ge=1, le=100)
    expires_in_hours: int | None = Field(default=None, ge=1, le=8760)
    note: str = Field(default="", max_length=200)
    # S17: tier granted when the invite is accepted. super_admin cannot be granted by invite.
    access_tier: Literal["chat_user", "subscriber"] = "chat_user"


_UUID_RE = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


class SessionCreateRequest(BaseModel):
    email: str
    password: str
    tenant_slug: str | None = None
    # Optional client device id; stored in a uuid column, so a non-UUID must 422, not 500.
    device_id: str | None = Field(default=None, max_length=36, pattern=_UUID_RE)


class RegisterCodeRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    invite_code: str | None = Field(default=None, max_length=200)


class EmailCodeRequest(BaseModel):
    email: str = Field(min_length=3)


class EmailCodeVerifyRequest(BaseModel):
    email: str = Field(min_length=3)
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")
    device_id: str | None = Field(default=None, max_length=36, pattern=_UUID_RE)


class GoogleTicketRequest(BaseModel):
    ticket: str = Field(min_length=10, max_length=200)
    nonce: str | None = Field(default=None, max_length=200)
    device_id: str | None = Field(default=None, max_length=36, pattern=_UUID_RE)


class GoogleSignInCallbackRequest(BaseModel):
    code: str = Field(min_length=1)
    state: str = Field(min_length=1)
    nonce: str | None = Field(default=None, max_length=200)
    device_id: str | None = Field(default=None, max_length=36, pattern=_UUID_RE)


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(min_length=8, max_length=128)
    password_confirmation: str = Field(min_length=8, max_length=128)


class SessionResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    csrf_token: str | None = None
    token_type: str = "bearer"
    expires_in: int
    tenant_id: str
    user_id: str
    role: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = None


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class MembershipRoleChangeRequest(BaseModel):
    # S08: Role enum values only (owner, admin, operator, developer, reviewer, auditor, member).
    role: str = Field(min_length=3, max_length=20, pattern=r"^[a-z]+$")


class ProjectCreateRequest(BaseModel):
    key: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    status: str | None = Field(default=None, pattern=r"^(active|archived)$")

    @model_validator(mode="after")
    def _at_least_one_field(self):
        # An empty PATCH would otherwise return 200, bump updated_at and write a
        # misleading "<resource>.updated" audit event without changing anything.
        if all(getattr(self, f) is None for f in type(self).model_fields):
            raise ValueError("at least one field must be provided")
        return self


class ProjectResponse(BaseModel):
    id: str
    tenant_id: str
    owner_id: str
    key: str
    name: str
    description: str
    status: str
    created_at: str


class AgentDefinitionCreateRequest(BaseModel):
    project_id: str
    key: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    profile: dict[str, Any] = Field(default_factory=dict)
    capabilities: list[str] = Field(default_factory=list, max_length=50)
    policies: dict[str, Any] = Field(default_factory=dict)
    max_autonomy_level: int = Field(default=2, ge=1, le=5)

    @field_validator("profile", "policies")
    @classmethod
    def _dict_size_bounded(cls, v: dict[str, Any]) -> dict[str, Any]:
        # Stored verbatim as JSON on the definition row; keep each under 64 KB.
        import json as _json

        if len(_json.dumps(v, ensure_ascii=False, default=str)) > 65536:
            raise ValueError("payload too large (max 64 KB serialized)")
        return v


class AgentDefinitionApproveRequest(BaseModel):
    version: int = Field(ge=1)
    review_note: str = Field(default="", max_length=2000)


class AgentInstanceCreateRequest(BaseModel):
    definition_id: str
    autonomy_level: int = Field(default=2, ge=1, le=5)
    config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("config")
    @classmethod
    def _config_size_bounded(cls, v: dict[str, Any]) -> dict[str, Any]:
        import json as _json

        if len(_json.dumps(v, ensure_ascii=False, default=str)) > 65536:
            raise ValueError("config too large (max 64 KB serialized)")
        return v


class AgentInstanceStopRequest(BaseModel):
    graceful: bool = True


class TaskCreateRequest(BaseModel):
    project_id: str
    title: str = Field(min_length=1, max_length=300)
    task_type: str = Field(default="general", min_length=1, max_length=64)
    priority: int = Field(default=3, ge=1, le=5)
    input: dict[str, Any] = Field(default_factory=dict)

    @field_validator("input")
    @classmethod
    def _input_size_bounded(cls, v: dict[str, Any]) -> dict[str, Any]:
        # Stored verbatim as JSON on the task row; keep one task's input payload
        # under 64 KB serialized.
        import json as _json

        if len(_json.dumps(v, ensure_ascii=False, default=str)) > 65536:
            raise ValueError("input payload too large (max 64 KB serialized)")
        return v
    deadline_at: str | None = Field(default=None, max_length=64)
    dependencies: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("deadline_at")
    @classmethod
    def _deadline_is_iso(cls, v: str | None) -> str | None:
        # A non-date string was stored as-is: never enforced on SQLite, a 500 on PostgreSQL TIMESTAMPTZ.
        if v is None:
            return v
        try:
            datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("deadline_at must be an ISO 8601 timestamp")
        return v
    budget_max_usd: float = Field(default=5.0, gt=0, le=10_000)

    @field_validator("dependencies")
    @classmethod
    def _dependencies_valid_unique(cls, v: list[str]) -> list[str]:
        # task_dependencies has PRIMARY KEY (task_id, depends_on_task_id): a
        # repeated id used to surface as a 500 integrity error, and a non-UUID
        # id as a PostgreSQL invalid-uuid 500. Normalize and de-duplicate here.
        import uuid as _uuid

        out: list[str] = []
        for item in v:
            try:
                norm = str(_uuid.UUID(str(item)))
            except ValueError:
                raise ValueError("dependencies must be task UUIDs") from None
            if norm not in out:
                out.append(norm)
        return out


class GmailSendRequest(BaseModel):
    to: str = Field(min_length=3, max_length=320)
    subject: str = Field(default="", max_length=200)
    body: str = Field(min_length=1, max_length=20000)


class ContactCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=2000)


class ContactUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _at_least_one_field(self):
        # An empty PATCH would otherwise return 200, bump updated_at and write a
        # misleading "<resource>.updated" audit event without changing anything.
        if all(getattr(self, f) is None for f in type(self).model_fields):
            raise ValueError("at least one field must be provided")
        return self


class TaskCancelRequest(BaseModel):
    reason: str = Field(default="cancelled_by_user", max_length=500)


class TaskUpdateRequest(BaseModel):
    """Owner edit of a task that has not started: title, priority and a free-text note."""
    title: str | None = Field(default=None, min_length=1, max_length=300)
    priority: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = Field(default=None, max_length=2000)


class ConversationCreateRequest(BaseModel):
    project_id: str
    title: str = Field(default="محادثة جديدة", min_length=1, max_length=200)


class MessageCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=32768)
    attachments: list[dict[str, Any]] = Field(default_factory=list, max_length=16)

    @field_validator("content")
    @classmethod
    def _content_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("content must not be blank")
        return v


class MemoryItemCreateRequest(BaseModel):
    project_id: str | None = None
    subject: str = Field(min_length=1, max_length=200)
    memory_type: str = Field(pattern=r"^(working|episodic|semantic|procedural|profile)$")
    category: str = Field(default="fact", pattern=r"^(preference|fact|project_context|instruction|reference)$")
    content: str = Field(min_length=1, max_length=32768)
    source: str = Field(min_length=1)
    sensitivity: str = Field(default="internal", pattern=r"^(public|internal|confidential|restricted)$")
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class MemoryApproveRequest(BaseModel):
    decision: str = Field(pattern=r"^(active|superseded|rejected)$")
    supersedes_id: str | None = None


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected)$")
    reason: str = Field(min_length=1, max_length=2000)


class DeviceEnrollRequest(BaseModel):
    platform: str = Field(pattern=r"^(android|web|desktop)$")
    device_name: str = Field(min_length=1, max_length=120)
    model: str = Field(default="", max_length=120)
    os_version: str = Field(default="", max_length=64)
    capabilities: dict[str, Any] = Field(default_factory=dict)
    shizuku_available: bool = False

    @field_validator("capabilities")
    @classmethod
    def _capabilities_size_bounded(cls, v: dict[str, Any]) -> dict[str, Any]:
        import json as _json

        if len(_json.dumps(v, ensure_ascii=False, default=str)) > 8192:
            raise ValueError("capabilities too large (max 8 KB serialized)")
        return v


class DocumentCreateRequest(BaseModel):
    project_id: str | None = None
    filename: str = Field(min_length=1, max_length=255)
    storage_key: str = Field(min_length=1, max_length=512)
    mime_type: str = Field(min_length=1, max_length=128)
    size_bytes: int = Field(ge=0)
    checksum: str = Field(min_length=8, max_length=128)


class SkillCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9_-]+$")
    version: str = Field(default="1.0.0", min_length=1, max_length=32)
    description: str = Field(default="", max_length=5000)
    manifest: dict[str, Any] = Field(default_factory=dict)
    checksum: str = Field(min_length=8, max_length=128)
    risk_level: str = Field(default="medium", pattern=r"^(low|medium|high|critical)$")

    @field_validator("manifest")
    @classmethod
    def _manifest_size_bounded(cls, v: dict[str, Any]) -> dict[str, Any]:
        import json as _json

        if len(_json.dumps(v, ensure_ascii=False, default=str)) > 65536:
            raise ValueError("manifest too large (max 64 KB serialized)")
        return v


class IntegrationCreateRequest(BaseModel):
    project_id: str | None = None
    provider: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    credential_ref: str = Field(min_length=4, max_length=255)
    scopes: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("scopes")
    @classmethod
    def _scope_items_bounded(cls, v: list[str]) -> list[str]:
        if any(len(s) > 200 for s in v):
            raise ValueError("each scope must be at most 200 characters")
        return v


class PaginatedResponse(BaseModel):
    items: list[dict[str, Any]]
    next_cursor: str | None = None


class PlanExecuteRequest(BaseModel):
    project_id: str
    prompt: str = Field(min_length=1, max_length=4000)
    autonomy_level: int = Field(default=2, ge=1, le=5)
    auto_create_task: bool = True
    create_subtasks: bool = False  # op 7: one child task per plan step, linked to the parent
    require_approval: bool = False  # op 11: park the plan in pending_approval until approve-plan
    budget_max_usd: float = Field(default=5.0, gt=0, le=10_000)


class MemoryItemUpdateRequest(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=32768)
    category: str | None = Field(default=None, pattern=r"^(preference|fact|project_context|instruction|reference)$")
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    resolve_conflict: bool = False
    pinned: bool | None = None  # P10: always include in chat context (capped per tenant)
    expires_at: str | None = Field(default=None, max_length=40)  # P13: ISO date/datetime, must be in the future
    clear_expiry: bool = False  # P13: remove the expiry

    @model_validator(mode="after")
    def _at_least_one_change(self):
        if not self.resolve_conflict and not self.clear_expiry and all(
            getattr(self, f) is None for f in ("content", "category", "confidence", "pinned", "expires_at")
        ):
            raise ValueError("at least one field must be provided")
        return self


class DocumentUploadRequest(BaseModel):
    project_id: str | None = None
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=128)
    # Pre-decode cap matching the 20 MB server limit (base64 inflates by 4/3);
    # without it an arbitrarily large body is decoded before being rejected.
    content_base64: str = Field(min_length=1, max_length=28_000_000)
    chunk_size: int = Field(default=800, ge=100, le=4000)
    chunk_overlap: int = Field(default=150, ge=0, le=1000)


class VoiceTranscribeRequest(BaseModel):
    mime_type: str = Field(min_length=1, max_length=128)
    # Pre-decode cap: ~24 MB of raw audio (several minutes) is far beyond a
    # voice note; without it an arbitrary body is decoded and sent upstream.
    audio_base64: str = Field(min_length=1, max_length=32_000_000)


class ChatAttachmentUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=64)
    data_base64: str = Field(min_length=1)


class VoiceTtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice: str | None = Field(default=None, max_length=64)


class BudgetUpdateRequest(BaseModel):
    daily_limit_usd: float = Field(gt=0)
    monthly_limit_usd: float = Field(gt=0)
    warn_threshold_pct: int = Field(default=70, ge=1, le=99)
    critical_threshold_pct: int = Field(default=90, ge=1, le=100)

    @model_validator(mode="after")
    def _warn_below_critical(self) -> "BudgetUpdateRequest":
        # budget.py checks critical first, then warn; warn >= critical would
        # mislabel every warning-tier alert as critical.
        if self.warn_threshold_pct >= self.critical_threshold_pct:
            raise ValueError("warn_threshold_pct must be below critical_threshold_pct")
        if self.daily_limit_usd > self.monthly_limit_usd:
            raise ValueError("daily_limit_usd must not exceed monthly_limit_usd")
        return self


class SkillUpdateRequest(BaseModel):
    description: str | None = Field(default=None, max_length=5000)
    manifest: dict[str, Any] | None = None
    changelog: str = Field(default="", max_length=5000)
    approval_status: str | None = Field(default=None, pattern=r"^(draft|disabled)$")


class SkillExecuteRequest(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)
    # No approval_valid here on purpose: approval must come from a real
    # approval_requests row (as the worker does), never from the caller's say-so.


class OAuthConnectRequest(BaseModel):
    provider: str = Field(pattern=r"^(google|microsoft)$")
    redirect_uri: str = Field(min_length=5, max_length=512)
    scopes: list[str] = Field(min_length=1)


class OAuthCallbackRequest(BaseModel):
    provider: str = Field(pattern=r"^(google|microsoft)$")
    state: str = Field(min_length=10)
    code: str = Field(min_length=4)
    redirect_uri: str = Field(min_length=5, max_length=512)


class AuthorizedAssetCreateRequest(BaseModel):
    asset_type: str = Field(pattern=r"^(domain|ip|server|application|cloud_resource|endpoint)$")
    identifier: str = Field(min_length=2, max_length=255)
    display_name: str = Field(min_length=1, max_length=120)
    authorization_proof: str = Field(min_length=5, max_length=1000)
    scope_notes: str = ""
    authorized_until: str = Field(min_length=10)

    @field_validator("authorized_until")
    @classmethod
    def _authorized_until_valid(cls, v: str) -> str:
        # is_past() fails open on unparseable text, so an unvalidated value here
        # would create an asset whose monitoring authorization never expires.
        raw = v.strip().replace("Z", "+00:00")
        try:
            datetime.fromisoformat(raw)
        except ValueError:
            raise ValueError("authorized_until must be an ISO 8601 datetime")
        return v


class SecurityEventIngestRequest(BaseModel):
    asset_id: str
    source: str = Field(min_length=1, max_length=64)
    event_type: str = Field(min_length=1, max_length=120)
    raw_summary: str = Field(min_length=1, max_length=2000)
    occurred_at: str | None = None
    session_id: str | None = None


class DetectionRuleCreateRequest(BaseModel):
    rule_key: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=160)
    severity: str = Field(pattern=r"^(low|medium|high|critical)$")
    mitre_tactic: str = ""
    mitre_technique: str = ""
    condition_json: dict[str, Any] = Field(default_factory=dict)


class IncidentCorrelateRequest(BaseModel):
    asset_id: str
    title: str = Field(min_length=3, max_length=200)


class IncidentStatusUpdateRequest(BaseModel):
    status: str = Field(pattern=r"^(detected|triaged|investigating|contained|resolved|closed)$")


class IncidentResponseProposeRequest(BaseModel):
    action_type: str = Field(pattern=r"^(preserve_evidence|revoke_sessions|disable_account|isolate_device|rotate_secret)$")
    target_ref: str = Field(min_length=1, max_length=255)
    reason: str = Field(min_length=3, max_length=500)


# ---- Wave 8 contracts (P21) ----
class ContactsImportRequest(BaseModel):
    csv_text: str = Field(min_length=1, max_length=200000)
    dry_run: bool = False
# --- Wave 7: task collaboration + user preferences (P06, P07, W29, P14) ---


class TaskCommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class TaskCommentResponse(BaseModel):
    id: str
    task_id: str
    body: str
    author_id: str
    created_at: str


class TaskTimelineEvent(BaseModel):
    action: str
    actor_type: str
    outcome: str
    reason: str | None = None
    occurred_at: str


class TaskTimelineResponse(BaseModel):
    task_id: str
    status: str
    cancel_reason: str | None = None
    events: list[TaskTimelineEvent]



class UserPreferencePutRequest(BaseModel):
    key: str = Field(pattern=r"^(pref_lang|pref_theme|persona_tone)$")
    value: str = Field(min_length=1, max_length=100)


class UserPreferencesResponse(BaseModel):
    pref_lang: str | None = None
    pref_theme: str | None = None
    persona_tone: int | None = None
class ConversationPinRequest(BaseModel):
    """W24: pin or unpin a conversation (pinned ones sort first in the list)."""
    pinned: bool


class MemoryBulkDecideRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=100)
    decision: str = Field(pattern=r"^(active|rejected)$")


class MemoryBulkDecideSkipped(BaseModel):
    id: str
    reason: str


class MemoryBulkDecideResponse(BaseModel):
    decision: str
    decided: list[str]
    skipped: list[MemoryBulkDecideSkipped]
    reviewed_at: str


class DailyDigestResponse(BaseModel):
    created: bool
    digest_date: str
    reason: str | None = None
    tasks_completed: int | None = None
    approvals_pending: int | None = None
