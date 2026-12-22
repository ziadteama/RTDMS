import { normalizeE164 } from '@/services/phone';

/** FR-SOS-8: an Egyptian mobile number (010, 011, 012, 015) as E.164, or null. */
export function egyptianMobile(raw: string): string | null {
  const phone = normalizeE164(raw);
  return /^\+201[0125]\d{8}$/.test(phone) ? phone : null;
}
