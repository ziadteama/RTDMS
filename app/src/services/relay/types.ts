/** Cloud SOS v2 (`Product Docs/openapi/sos-service-v2.yaml`; `relay/src/http/router.ts` is what runs). */
export type CloudChannel = 'sms' | 'push';
export type CloudState = 'not_applicable' | 'queued' | 'sent' | 'delivered' | 'failed' | 'unknown' | 'undeliverable';
export type AckKind = 'seen' | 'on_my_way' | 'called_driver';
export type Acknowledgement = { kind: AckKind; at: string };
export type CloudContact = {
  id: string;
  name: string;
  phone_last4: string;
  status: 'invited' | 'accepted' | 'declined' | 'opted_out' | 'invalid';
  has_app: boolean;
  /** Only on the answer that created the code; keep it in memory only. */
  invite_code?: string;
  invite_expires_at?: string;
};
export type CloudDelivery = {
  contact_id: string;
  phone_last4: string;
  sms: CloudState;
  push: CloudState;
  acknowledgements: Acknowledgement[];
};
export type CloudEmergency = {
  client_id: string;
  status: 'active' | 'resolved' | 'retracted';
  contacts: CloudDelivery[];
};
export type EmergencyCreate = {
  client_id: string;
  kind: 'crash' | 'manual' | 'unresponsive';
  t_event: number;
  location: { lat: number; lon: number; accuracy_m?: number; fix_at?: number } | null;
  channels: CloudChannel[];
};
