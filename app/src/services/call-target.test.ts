import { callNumber } from './call-target';

describe('callNumber', () => {
  const contacts = [{ phone: '+201001234567' }, { phone: '+201112223333' }];
  it('calls the first contact by default', () => expect(callNumber('contact', contacts, '123')).toBe('+201001234567'));
  it('falls back to the emergency number with no contacts', () => expect(callNumber('contact', [], '123')).toBe('123'));
  it('calls the emergency number when chosen', () => expect(callNumber('ambulance', contacts, '112')).toBe('112'));
  it('calls nobody when off', () => expect(callNumber('off', contacts, '123')).toBeNull());
});
