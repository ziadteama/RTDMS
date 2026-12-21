-- Install profiles embed at most five relationships. No plaintext secret.
CREATE TABLE installations (
  id uuid PRIMARY KEY,
  profile jsonb NOT NULL CHECK (jsonb_array_length(profile->'contacts') <= 5)
);
CREATE INDEX invites ON installations USING gin ((profile->'contacts') jsonb_path_ops);

-- One bounded recipient snapshot with independent channel and acknowledgement data.
-- Location lives only in the nullable column, never in details or the outbox.
CREATE TABLE emergencies (
  client_id uuid PRIMARY KEY,
  owner uuid NOT NULL REFERENCES installations ON DELETE CASCADE,
  created bigint NOT NULL,
  location jsonb,
  details jsonb NOT NULL CHECK (NOT (details ? 'location'))
);
CREATE INDEX expiry ON emergencies(created);
CREATE INDEX inbox ON emergencies USING gin ((details->'recipients') jsonb_path_ops);
CREATE INDEX owned ON emergencies(owner);

CREATE TABLE outbox (
  id uuid PRIMARY KEY,
  event uuid NOT NULL REFERENCES emergencies ON DELETE CASCADE,
  target uuid NOT NULL,
  channel text NOT NULL CHECK (channel IN ('sms','push')),
  retract boolean NOT NULL,
  due bigint NOT NULL,
  attempts integer NOT NULL DEFAULT 0,
  UNIQUE(event,target,channel,retract)
);
CREATE INDEX pending ON outbox(due);
