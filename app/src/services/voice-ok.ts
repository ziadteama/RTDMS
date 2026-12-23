/**
 * Did the driver say they are OK? Input: what the recognizer heard (alternatives, best first).
 * Only a short answer counts: a radio or a passenger talking in long sentences must not cancel
 * the SOS. English and Egyptian Arabic, since the recognizer follows the phone's language. No
 * "aah" (اه): a moan must never read as an answer. A "not" or a call for help in any alternative
 * wins over an OK word: a missed "I'm OK" costs a tap on the button, a wrong one costs the SOS.
 */
const OK_WORDS = [
  'ok', 'okay', 'fine', 'alright', 'cancel', 'yes', 'yeah',
  'تمام', 'كويس', 'كويسه', 'كويسة', 'نعم', 'ايوه', 'ايوة', 'أيوه', 'أيوة', 'اوكي', 'أوكي', 'الغاء', 'إلغاء', 'بخير',
];
const NOT_OK_WORDS = new Set([
  'no', 'not', 'nope', 'never', 'cannot', 'dont', 'cant', 'isnt', 'aint', 'help', 'hurt',
  'مش', 'ومش', 'مو', 'لا', 'لأ', 'ولا', 'ما', 'مانيش', 'مانش', 'ليس', 'لست', 'غير',
  'الحقني', 'الحقوني', 'إلحقني', 'إلحقوني', 'ساعدني', 'ساعدوني', 'اسعاف', 'إسعاف',
]);
const MAX_WORDS = 5;

const wordsOf = (text: string) =>
  text
    .toLowerCase()
    .replace(/\p{M}/gu, '') // Arabic short-vowel marks
    .replace(/n['’]t\b/g, 'nt') // don't -> dont
    .replace(/\bi['’]?m\b|\bi am\b/g, ' ')
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .split(/\s+/)
    .filter(Boolean);

export function isOkPhrase(heard: readonly string[]): boolean {
  const all = heard.map(wordsOf);
  if (all.some((words) => words.some((w) => NOT_OK_WORDS.has(w)))) return false;
  return all.some((words) => words.length > 0 && words.length <= MAX_WORDS && words.some((w) => OK_WORDS.includes(w)));
}
