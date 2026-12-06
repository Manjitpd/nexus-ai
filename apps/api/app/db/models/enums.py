import enum


class EmployeeRole(enum.StrEnum):
    EMPLOYEE = "employee"
    MANAGER = "manager"
    ADMIN = "admin"


class LeaveType(enum.StrEnum):
    CASUAL = "casual"
    SICK = "sick"
    EARNED = "earned"


class LeaveStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class TicketCategory(enum.StrEnum):
    IT = "IT"
    HR = "HR"
    OPERATIONS = "Operations"


class TicketPriority(enum.StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TicketStatus(enum.StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class EmailDraftStatus(enum.StrEnum):
    DRAFT = "draft"


class MessageRole(enum.StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class DocumentStatus(enum.StrEnum):
    UPLOADING = "uploading"
    PROCESSING = "processing"
    INDEXED = "indexed"
    READY = "ready"
    FAILED = "failed"


class PendingActionType(enum.StrEnum):
    CREATE_LEAVE_REQUEST = "create_leave_request"
    CREATE_TICKET = "create_ticket"
    DRAFT_EMAIL = "draft_email"


class PendingActionStatus(enum.StrEnum):
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    FAILED = "failed"


class ActivityStatus(enum.StrEnum):
    SUCCESS = "success"
    ERROR = "error"
    REJECTED = "rejected"
