import { isOkPhrase } from './voice-ok';

describe('isOkPhrase', () => {
  it.each([
    [["I'm OK"]],
    [['i am okay']],
    [['yes']],
    [["I'm fine"]],
    [['cancel']],
    [['تمام']],
    [['أنا كويس']],
    [['ايوه انا بخير']],
    [['تَمام']], // with a short-vowel mark
    [['hello there', "I'm okay"]], // a later alternative counts
  ])('accepts %j', (heard) => {
    expect(isOkPhrase(heard)).toBe(true);
  });

  it.each([
    [[]],
    [['']],
    [['help']],
    [['اه']], // a moan must not cancel
    [['آه آه']],
    [['okay so the traffic on the ring road is heavy this morning']], // radio, too long
    [['Miami']], // "i am" inside a word is not an answer
  ])('rejects %j', (heard) => {
    expect(isOkPhrase(heard)).toBe(false);
  });
});

describe('a driver who says they are not OK', () => {
  it.each([
    ['أنا مش تمام'], ['مش كويس'], ['لا مش كويسة'], ['أنا مُش تمام'], ['تمام الحقوني'],
    ['I am not ok'], ["I'm not okay"], ["don't cancel"], ['don’t cancel'], ["it isn't fine"], ['yes help me'],
  ])('never cancels the SOS: %s', (text) => {
    expect(isOkPhrase([text])).toBe(false);
  });

  it('is believed even when another alternative dropped the "not"', () => {
    expect(isOkPhrase(['أنا تمام', 'أنا مش تمام'])).toBe(false);
    expect(isOkPhrase(['i am ok', 'i am not ok'])).toBe(false);
  });

  it('does not stop a real OK', () => {
    for (const text of ['أنا تمام', 'أنا كويسة', "I'm OK", 'im ok', 'I am fine', 'cancel']) expect(isOkPhrase([text])).toBe(true);
  });
});
