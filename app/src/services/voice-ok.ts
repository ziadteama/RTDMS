/**
 * Did the driver say they are OK? Input: what the recognizer heard (alternatives, best first).
 * Only a short answer counts: a radio or a passenger talking in long sentences must not cancel
 * the SOS. English and Egyptian Arabic, since the recognizer follows the phone's language. No
 * "aah" (اه): a moan must never read as an answer.
 */
const OK_WORDS = [
  'ok', 'okay', 'fine', 'alright', 'cancel', 'yes', 'yeah',
  'تمام', 'كويس', 'كويسه', 'كويسة', 'نعم', 'ايوه', 'ايوة', 'أيوه', 'أيوة', 'اوكي', 'أوكي', 'الغاء', 'إلغاء', 'بخير',
];
const MAX_WORDS = 5;

export function isOkPhrase(heard: readonly string[]): boolean {
  return heard.some((text) => {
    const words = text
      .toLowerCase()
      .replace(/\p{M}/gu, '') // Arabic short-vowel marks
      .replace(/i'?m|i am/g, ' ')
      .replace(/[^\p{L}\p{N}\s]/gu, ' ')
      .split(/\s+/)
      .filter(Boolean);
    return words.length > 0 && words.length <= MAX_WORDS && words.some((w) => OK_WORDS.includes(w));
  });
}
