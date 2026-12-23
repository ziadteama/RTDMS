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
