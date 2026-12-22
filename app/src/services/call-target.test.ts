import { callNumber } from './call-target';

describe('callNumber', () => {
  const contacts = [{ phone: '+201001234567' }, { phone: '+201112223333' }];
  it('calls the first contact when turned on', () => expect(callNumber('contact', contacts)).toBe('+201001234567'));
  it('never falls back to emergency services with no contacts', () => expect(callNumber('contact', [])).toBeNull());
  it('calls nobody when off', () => expect(callNumber('off', contacts)).toBeNull());
  it('ignores a value from an older store', () => expect(callNumber('ambulance' as never, contacts)).toBeNull());
});
