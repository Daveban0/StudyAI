"""Все ORM-модели Study AI.

Импорт здесь регистрирует модели в metadata (важно для Alembic autogenerate).
Таблицы: users, refresh_tokens, user_settings, user_subjects,
chat_sessions, chat_messages, notes, tests, test_questions, test_results,
schedules, reminders, notifications, learning_goals, usage_statistics,
study_sessions, system_settings, ai_provider_settings, error_logs,
announcements.
"""
from app.database.models.chat import CHAT_MODES, ChatMessage, ChatSession
from app.database.models.exams import (
    DIFFICULTIES,
    TEST_STATUSES,
    Test,
    TestQuestion,
    TestResult,
)
from app.database.models.goals import (
    GOAL_STATUSES,
    LearningGoal,
    StudySession,
    UsageStatistic,
)
from app.database.models.notes import Note
from app.database.models.schedule import (
    NOTIFICATION_KINDS,
    SCHEDULE_KINDS,
    Notification,
    Reminder,
    Schedule,
)
from app.database.models.system import (
    AIProviderSetting,
    Announcement,
    ErrorLog,
    SystemSetting,
)
from app.database.models.user import (
    EDUCATION_LEVELS,
    EXPLANATION_FORMATS,
    SUBJECTS,
    RefreshToken,
    User,
    UserSettings,
    UserSubject,
)

__all__ = [
    "AIProviderSetting",
    "Announcement",
    "ChatMessage",
    "ChatSession",
    "ErrorLog",
    "LearningGoal",
    "Notification",
    "Note",
    "RefreshToken",
    "Reminder",
    "Schedule",
    "StudySession",
    "SystemSetting",
    "Test",
    "TestQuestion",
    "TestResult",
    "UsageStatistic",
    "User",
    "UserSettings",
    "UserSubject",
    "CHAT_MODES",
    "DIFFICULTIES",
    "EDUCATION_LEVELS",
    "EXPLANATION_FORMATS",
    "GOAL_STATUSES",
    "NOTIFICATION_KINDS",
    "SCHEDULE_KINDS",
    "SUBJECTS",
    "TEST_STATUSES",
]

