-- 008_auth_login_lockout.sql
-- Добавлено 30.11.2026: счётчик неверных входов и срок блокировки пользователя.

BEGIN;

ALTER TABLE psychology.users
    ADD COLUMN IF NOT EXISTS failed_login_attempts INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS locked_until TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS last_login TIMESTAMPTZ;

COMMIT;

SELECT column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_schema = 'psychology'
  AND table_name = 'users'
  AND column_name IN ('failed_login_attempts', 'locked_until', 'last_login')
ORDER BY column_name;
