'use strict';

const cancelSos = '<button type="button" class="button primary huge" data-cancel-sos data-go="B1/ready">I’m OK</button>';
function countdown(title, seconds, noContacts = false, resumed = false) {
  const next = noContacts ? 'C4/call' : 'C2/sending';
  return card(countRing(seconds), 'sos countdown-panel') +
    titleCard(title, noContacts ? 'You have no emergency contacts, so nobody will be messaged.' :
      'At zero, Sahi starts sending your location to your contacts.', stack(cancelSos, noContacts ?
        btn('Call for help', 'C4/call', 'ghost') : btn('Send now', next, 'ghost')) +
      (resumed ? '<p class="caption">Countdown resumed after restart.</p>' : ''), 'count-actions') +
    `<span hidden data-count-next="${next}"></span>`;
}
register('C', 'C1', 'Countdown', 'FR-SOS-1 FR-SOS-2', [
  state('crash', 'crash 30 s', countdown('Possible crash', 30), 'Starts after a possible crash. Alarm, speech and haptics start immediately. The parked Emergency setting can change this to 45 or 60 seconds.'),
  state('not-responding', 'driver not responding 30 s', countdown('Driver not responding', 30), 'Starts after the unit reports that the driver is not responding. Uses the same setting as the crash countdown.'),
  state('manual', 'manual 10 s', countdown('Sending SOS', 10), 'Hold for 2 seconds to trigger. Release early to stop the hold. I’m OK cancels on this phone before dispatch. A watch cannot cancel.'),
  state('no-contacts', 'no contacts', countdown('Possible crash', 30, true), 'At expiry no message is attempted. 123 is available by tap only.'),
]);
function delivery(title, copy, mona, karim) {
  const contact = (name, number, rows) =>
    card(`<div class="spread"><h2>${name}</h2><small>${number}</small></div>` + rows.join(''), 'delivery-list');
  return page('Emergency', 'B1/ready', titleCard(title, copy, '', 'dispatch'),
    contact('Mona Hassan', sampleMona, mona), contact('Karim Ali', sampleKarim, karim),
    dock(btn('I’m OK now', 'C3/confirm', 'primary huge'), btn(icon('phone') + 'Call for help', 'C4/call')));
}
function deliveryRows(phone, cloud, push) {
  const glyphs = { Delivered:'delivered', Sent:'sent', Failed:'failed', Unknown:'unknown',
    Queued:'clock', Waiting:'clock', Sending:'clock' };
  return [phone,cloud,push].map((detail,i) => {
    const status = detail.split(' ')[0];
    const label = detail.replace(' · receipt received','').replace(' · no delivery report yet',' · no report yet');
    return `<div class="channel"><span>${['Phone SMS','Sahi SMS','App alert'][i]}</span><strong class="${status}">${icon(glyphs[status] || 'minus')}${label}</strong></div>`;
  });
}
register('C', 'C2', 'Delivery per contact', 'FR-SOS-4 FR-SOS-5 FR-CON-4 FR-CON-6 FR-SOS-9', [
  state('sending', 'sending', delivery('Sending SOS', 'Your phone’s text goes first.', deliveryRows('Sending', 'Waiting for phone SMS', 'Queued'),
    [...deliveryRows('Sending', 'Waiting for phone SMS', 'Not enrolled')]),
    'Phone SMS is primary. Sahi’s cloud SMS is the coordinated fallback. Cloud push sends an alert only. The two SMS paths are coordinated per contact to avoid duplicates.'),
  state('mixed', 'mixed results', delivery('Help requested', 'Check which messages reached your contacts.', deliveryRows('Delivered · receipt received', 'Not needed', 'Sent'),
    deliveryRows('Failed', 'Sent · no delivery report yet', 'Not enrolled')), 'Sent is a submission confirmation. Delivered requires a delivery report. Opening an SMS composer confirms neither.'),
  state('queued', 'queued, no signal', delivery('Waiting for signal', 'Messages are queued and will retry when signal returns.', deliveryRows('Queued', 'Queued', 'Queued'),
    deliveryRows('Queued', 'Queued', 'Not enrolled')), 'The queue survives restart. Cloud copies of coordinates expire within 24 hours, including queued jobs.'),
  state('failed', 'one failed with retry', delivery('One contact not reached', 'You can retry or call for help.', deliveryRows('Delivered · receipt received', 'Not needed', 'Sent'),
    [...deliveryRows('Failed', 'Failed', 'Not enrolled'), row('Retry for Karim', '', 'C2/sending')]), 'Retries are tracked for the affected contact and coordinated across channels.'),
  state('unknown', 'status unknown', delivery('Delivery status unknown', 'Your phone could not confirm what happened.', deliveryRows('Unknown', 'Waiting for confirmation', 'Sent'),
    deliveryRows('Unknown', 'Waiting for confirmation', 'Not enrolled')), 'Unknown covers a missing submission result. A confirmed send without a receipt stays Sent.'),
  state('acknowledged', 'acknowledged by a contact', delivery('Mona is on it', 'Mona has seen your SOS and is taking action.', [...deliveryRows('Sent · no delivery report yet', 'Not needed', 'Sent'),
    row('Acknowledged by Mona', '17:35', '', 'person')], deliveryRows('Sent · no delivery report yet', 'Not needed', 'Not enrolled')),
    'Acknowledged is a person’s reply and does not change any delivery status.'),
  state('opted-out', 'contact opted out of push', delivery('Help requested', 'Mona can still receive a text.', deliveryRows('Sent · no delivery report yet', 'Not needed', 'Opted out'),
    deliveryRows('Delivered · receipt received', 'Not needed', 'Not enrolled')), 'Opting out of app alerts does not remove SMS coverage.'),
]);
register('C', 'C3', 'Send the all clear', 'FR-SOS-6', [
  state('confirm', 'confirm', sheet('C2/mixed', titleCard('Tell your contacts you’re OK', 'Sahi will send an all clear to everyone on this SOS.', stack(primary('Send all clear', 'C3/sending'), btn('Keep SOS active', 'C2/mixed', 'ghost')))),
    'After dispatch, ending SOS sends a retraction. The contact’s active emergency changes when the update arrives.'),
  state('sending', 'sending', page('All clear', 'C2/mixed', scene(envelope('clock')), titleCard('Sending all clear', 'Waiting for confirmation that your messages were sent.')),
    'The prototype previews confirmed submission. In the app an unsent message stays queued or failed.'),
  state('sent', 'sent', page('All clear', 'C2/mixed', scene(envelope('sent')), titleCard('All clear sent', 'Messages were sent. Delivery hasn’t been confirmed.', stack(primary('Done', 'B1/ready')))),
    'Sent means submission was confirmed. It does not imply delivery or that someone read the message.'),
]);
register('C', 'C4', 'Call for help', 'FR-SOS-7', [
  state('call', 'tap to call 123, never dialled automatically', page('Call for help', 'C2/mixed', card(icon('phone') + '<strong>123</strong>', 'dial'), titleCard('Call an ambulance', 'Tap to open the phone dialler with 123.',
    stack('<button type="button" class="button primary" data-dial="123">Call 123</button><p class="caption" data-dial-feedback role="status" hidden>Dialler · 123</p>', btn('Back to Drive', 'B1/ready', 'ghost')))),
    'The prototype previews the dialler and places no call. In the app, the driver must tap to open it.'),
]);
register('C', 'C5', 'Recovered after restart', 'FR-SOS-1 FR-SOS-5', [
  state('resumed', 'countdown resumed', countdown('Possible crash', 18, false, true), 'The saved incident resumes against its original deadline. A cancelled incident cannot resume.'),
  state('already-sent', 'was already sent', page('Emergency', 'B1/ready', scene(envelope('sent')), titleCard('SOS was already sent', 'Your phone recovered the original request. Check its delivery status.', stack(primary('Check messages', 'C2/mixed')))),
    'A restart does not submit the original request again.'),
]);
const smsExamples = {
  sos: 'Sahi SOS: Ahmed may have crashed. Location 30.4659,31.1848 at 17:34 EET, 22 Dec 2026. Please call now.',
  stale: 'Sahi SOS: Ahmed may have crashed at 17:34 EET, 22 Dec 2026. Last location 30.4659,31.1848 at 17:29 EET (5 min old). Please call now.',
  allClear: 'Sahi: Ahmed is OK, sent at 17:38 EET, 22 Dec 2026. SOS location was 30.4659,31.1848 at 17:34 EET.',
};
const sms = body => page('Messages', 'C2/mixed', list('', row('Ahmed Nabil', '+20 120 000 0003', '', 'person')),
  card(`<small>Tuesday, 22 December</small><p class="sms-body">${body}</p><small>SMS</small>`, 'sms'));
register('C', 'C6', "Contact's SMS", 'FR-SOS-4 FR-SOS-6', [
  state('sos', 'SOS', sms(smsExamples.sos), 'This is a sample SMS body. Coordinates and the local time are included as plain text.'),
  state('stale', 'stale location', sms(smsExamples.stale), 'A fix older than 2 minutes is explicitly marked with its age.'),
  state('all-clear', 'all clear', sms(smsExamples.allClear), 'The all clear states the time and labels the coordinates as the earlier SOS location.',
    'Decision: Include the original SOS location and time in the all-clear SMS so the contact can match it to the incident.'),
]);
