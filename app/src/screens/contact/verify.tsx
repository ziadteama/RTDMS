/** F2: prove the phone number with a texted code. */
import { useState } from 'react';

import { Button } from '@/components/button';
import { CodeField, Field } from '@/components/field';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope, PhoneSettings } from '@/components/illustrations';
import { Text } from '@/components/text';
import { useNow } from '@/hooks/use-now';
import { useT, type StringKey } from '@/i18n';
import { contactApi, enterContactRole, RESEND_MS, sendCode, useContact, verifyCode } from '@/services/contact-role';
import { isValidPhone, normalizeE164 } from '@/services/phone';

import { backTo, Page, Unavailable, useGo } from './parts';

export default function Verify() {
  const t = useT();
  const go = useGo();
  const [number, setNumber] = useState(() => useContact.getState().phone || (useContact.getState().identity?.phone ?? ''));
  const [step, setStep] = useState<'number' | 'code' | 'wrong'>('number');
  const [code, setCode] = useState('');
  const [error, setError] = useState<StringKey | null>(null);
  const [busy, setBusy] = useState(false);
  const sentAt = useContact((s) => s.codeSentAt);
  const now = useNow(1000);
  const wait = sentAt ? Math.min(RESEND_MS / 1000, Math.max(0, Math.ceil((sentAt + RESEND_MS - now) / 1000))) : 0;
  const back = backTo('/role');

  if (!contactApi.configured()) return <Unavailable title={t('verify.title')} onBack={back} />;

  const send = async () => {
    const phone = normalizeE164(number);
    if (!isValidPhone(phone)) return setError('verify.badNumber');
    setBusy(true);
    setError(null);
    const result = await sendCode(phone);
    setBusy(false);
    // Asking again for the same number within the cooldown: the first code is still the one to type.
    if (result === 'sent' || (result === 'wait' && useContact.getState().phone === phone)) {
      setCode('');
      setStep('code');
      if (result === 'wait') setError('verify.wait');
    } else setError(result === 'wait' ? 'verify.wait' : result === 'offline' ? 'verify.offline' : 'verify.badNumber');
  };

  const verify = async () => {
    if (!/^\d{6}$/.test(code)) return setError('verify.sixDigits');
    setBusy(true);
    setError(null);
    const result = await verifyCode(code);
    setBusy(false);
    if (result === 'wrong') return setStep('wrong');
    if (result !== 'verified') return setError(result === 'wait' ? 'verify.wait' : 'verify.offline');
    const { identity, invite } = useContact.getState();
    // Already agreed before (a new phone check after 30 days): straight back to the inbox.
    if (identity?.consented && !invite) {
      enterContactRole();
      go('/contact/inbox');
    } else go('/contact/consent');
  };

  const note = error ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(error)}</Text> : null;

  if (step === 'number') {
    return (
      <Page title={t('verify.title')} step={2} onBack={back}>
        <Scene><PhoneSettings glyph="sms" switches={false} /></Scene>
        <TitleCard title={t('verify.numberTitle')} copy={t('verify.numberCopy')}>
          <Field label={t('contacts.phone')} value={number} onChangeText={(v) => { setNumber(v); setError(null); }} keyboardType="phone-pad" autoComplete="tel" />
          {note}
          <Button title={t('verify.send')} loading={busy} onPress={() => void send()} />
        </TitleCard>
      </Page>
    );
  }
  const wrong = step === 'wrong';
  return (
    <Page title={t('verify.title')} step={2} onBack={() => { setStep('number'); setError(null); }}>
      <Scene><Envelope glyph={wrong ? 'failed' : 'lock'} /></Scene>
      <TitleCard title={t(wrong ? 'verify.wrong' : 'verify.codeTitle')} copy={t(wrong ? 'verify.wrongCopy' : 'verify.codeCopy')}>
        <CodeField label={t('verify.codeLabel')} placeholder={t('invite.hint')} value={code} maxLength={6} onChangeText={(v) => { setCode(v); setError(null); }} />
        {note}
        <Button title={t(wrong ? 'common.retry' : 'verify.verify')} loading={busy} onPress={() => void verify()} />
        <Button title={wait ? t('verify.againIn', { n: wait }) : t('verify.again')} variant="secondary" disabled={!!wait || busy} onPress={() => void send()} />
        <Button title={t('verify.change')} variant="ghost" onPress={() => { setStep('number'); setError(null); }} />
      </TitleCard>
    </Page>
  );
}
