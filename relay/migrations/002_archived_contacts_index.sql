-- Retained contact consent is queried on opt-out and install deletion.
CREATE INDEX archived_contacts ON installations USING gin ((profile->'archived') jsonb_path_ops);
