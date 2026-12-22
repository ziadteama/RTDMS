-- Namespace the keys for per-install and per-source limits. IP keys are hashed.
CREATE TABLE invite_attempts (
  key text PRIMARY KEY,
  attempts jsonb NOT NULL DEFAULT '[]'
);
