'use strict';

const enrol = (step, title, back, ...cards) => guide(title, back, step, 3, ...cards);
const contactPage = (title, back, ...cards) => page(title, back, ...cards);
register('F', 'F1', 'Accept an invitation', 'FR-CON-2', [
  state('code', 'enter code', enrol(1, 'Emergency contact', 'A1/role', scene(envelope('person')), titleCard('Enter your invitation code', 'Enter the code the driver gave you.',
    field('Invitation code', '', 'text', 'Enter code') + stack(primary('Continue', 'F2/number'), btn('Decline invitation', 'F1/declined', 'ghost')))),
    'An invitation opens only the contact setup flow.'),
  state('declined', 'declined', enrol(1, 'Emergency contact', 'F1/code', scene(envelope('minus')), titleCard('Invitation declined', 'You won’t get app alerts for this invitation.',
    stack(primary('Done', 'A1/role')))), 'Declining leaves the driver’s SMS contact choices unchanged.'),
]);
register('F', 'F2', 'Verify phone', 'FR-CON-2 FR-ACC-2', [
  state('number', 'enter number', enrol(2, 'Verify phone', 'F1/code', scene(phoneArt('sms')), titleCard('Enter your phone number', 'Sahi sends a text to check that this number is yours.',
    field('Phone number', '', 'tel', sampleMona) + stack(primary('Send code', 'F2/code')))), 'Phone verification is required to enrol as an emergency contact.'),
  state('code', 'enter code', enrol(2, 'Verify phone', 'F2/number', scene(envelope('lock')), titleCard('Enter the code from your text', 'Use the code sent to your phone.',
    field('Verification code', '', 'text', 'Enter code') + stack(primary('Verify phone', 'F3/default'), btn('Change number', 'F2/number', 'ghost')))),
    'The Android SMS and verification service are represented by static states.'),
  state('wrong', 'wrong code', enrol(2, 'Verify phone', 'F2/number', scene(envelope('failed')), titleCard('That code didn’t match', 'Check your most recent text or request another code.',
    field('Verification code', '', 'text', 'Enter code') + stack(primary('Try again', 'F2/code'), btn('Send another code', 'F2/code')))), 'The contact is not signed in after an invalid code.'),
]);
register('F', 'F3', 'Contact consent', 'FR-CON-2', [
  state('default', 'default', enrol(3, 'Emergency contact', 'F2/code', titleCard('Get help requests in Sahi', 'You can see an emergency after you sign in. The notification only tells you there’s a help request.'),
    list('What you can see', row('Emergency details', 'The driver’s name, phone, time and location, if available.', '', 'shield'),
      row('Location expires', 'Sahi removes cloud copies of coordinates within 24 hours.', '', 'pin'),
      row('Your choice', 'You can turn off app alerts at any time.', '', 'bell')),
    card(stack(primary('Agree and open inbox', 'F5/empty'), btn('Decline', 'F1/declined', 'ghost')))),
    'Explicit consent is recorded after phone verification. Driver permissions are never requested here.'),
]);
register('F', 'F4', 'Push notification', 'FR-CON-3', [
  state('alert', 'alert only: no name, number or location', '<div class="lockscreen"><div class="lock-time">17:34</div><p>Tuesday, 22 December</p>' +
    card(noticeBrand + heading('Emergency alert', 'Sign in to see the help request.') + primary('Sign in to Sahi', 'F2/number'), 'notification sos') + '</div>',
    'The push contains only an alert. Signed-in contacts fetch the emergency details. A dual-role driver who is moving sees the generic notice and can call or acknowledge after authentication.'),
]);
const inbox = (...cards) => card(signature + '<h1>Emergency inbox</h1>', 'inbox-head') + cards.join('') +
  list('', row('Contact settings', '', 'F7/default', 'settings'));
const emergencyRow = () => row('Ahmed Nabil', 'Possible crash · Today, 17:34', 'F6/active', 'bell');
register('F', 'F5', 'Inbox', 'FR-CON-3', [
  state('empty', 'empty', inbox(scene(envelope('bell')), titleCard('No emergencies', 'You’ll be notified here if a driver asks for help.')),
    'After contact setup, an empty inbox waits for an emergency. Use the prototype push control to simulate one.'),
  state('loading', 'loading', inbox(scene(envelope('clock')), titleCard('Checking for requests', 'Checking your emergency inbox.',
    '<div class="skeleton" aria-hidden="true"><span></span><span></span><span></span></div>')),
    'Show a loading skeleton until the signed-in inbox is checked.'),
  state('list', 'list', inbox(card('<h2>Today</h2>' + emergencyRow(), 'list sos incoming'),
    card('<h2>Earlier</h2>' + row('Ahmed Nabil', 'Driver says they’re OK · Mon 21 Dec', 'F6/ok', 'check'), 'list archive')),
    'Names and times are shown only after sign-in.'),
  state('error', 'error', inbox(scene(envelope('failed')), titleCard('Couldn’t open your inbox', 'Check your connection and try again.', primary('Try again', 'F5/loading'))),
    'Retry fetches the inbox again.'),
  state('offline', 'offline', inbox(scene(envelope('minus')), titleCard('You’re offline', 'Showing saved requests. You can’t acknowledge offline.'),
    list('Saved', row('Ahmed Nabil', 'Possible crash · Today, 17:34', 'F6/offline', 'bell'))),
    'A cached list can be read offline. Acknowledgement waits for a connection.'),
]);
const contactActions = (ack = false, maps = true) => stack(
  ack ? primary('I’m on it', 'F6/on-it') : '',
  '<button type="button" class="button secondary" data-dial="+20 120 000 0003">' + icon('phone') + ' Call driver</button>' +
  '<p class="caption" data-dial-feedback role="status" hidden>Dialler · +20 120 000 0003</p>',
  maps ? '<button type="button" class="button secondary" data-maps>' + icon('pin') + ' Open Maps</button><p class="caption" data-map-feedback role="status" hidden>Maps · 30.4659, 31.1848</p>' : '');
const locationCard = () => card('<h2>Last location</h2>' + row('Near Banha', '30.4659, 31.1848 · 17:34', '', 'pin') +
  '<small>Location disappears after 24 hours.</small>', 'location');
const driverCard = (kind, copy) => card(chip(kind,'bell') + heading('Ahmed Nabil', copy), 'emergency-detail sos');
const emergencyDetail = (...cards) => contactPage('Emergency detail', 'F5/list', '<div class="request">' + cards.join('') + '</div>');
register('F', 'F6', 'Emergency detail', 'FR-CON-3 FR-CON-4 FR-ACC-4', [
  state('active', 'active', emergencyDetail(driverCard('Possible crash', 'Today, 17:34 · +20 120 000 0003'), locationCard(), card(contactActions(true))),
    'Visible after sign-in. Acknowledging lets the driver know someone is taking action. The dialler and Maps open only after a tap.'),
  state('on-it', '"I\'m on it" sent', emergencyDetail(driverCard('Possible crash', 'Today, 17:34 · +20 120 000 0003'), list('', row('You’re on it', 'Ahmed can see that you acknowledged.', '', 'check')),
    locationCard(), card(contactActions())), 'This acknowledgement is separate from SMS or app alert delivery.'),
  state('ok', "driver says they're OK", emergencyDetail(scene(envelope('check')), titleCard('Driver says they’re OK', 'Ahmed Nabil sent an all clear.'),
    list('Earlier emergency', row('Possible crash', 'Today, 17:34', '', 'check')), card(contactActions(false, false))),
    'The all clear retracts the active request. The driver’s signed-in contact can still call if concerned.'),
  state('offline', 'offline', emergencyDetail(titleCard('You’re offline', 'Showing a saved request. You can’t acknowledge offline.'),
    driverCard('Possible crash', 'Today, 17:34 · +20 120 000 0003'), card(contactActions(false, false))),
    'The cached emergency is readable. If the cached location is expired, omit it.'),
  state('expired', 'location expired after 24 h', emergencyDetail(driverCard('Possible crash', 'Yesterday, 17:34 · +20 120 000 0003'),
    titleCard('Location expired', 'Sahi removes the emergency location after 24 hours.', contactActions(false, false))),
    'Remove the coordinates and Maps action once the 24-hour limit is reached, including from any cached view.'),
]);
register('F', 'F7', 'Contact settings', 'FR-CON-2 FR-CON-5', [
  state('default', 'default', contactPage('Contact settings', 'F5/list', scene(phoneArt('check')), list('Your contact role', row('Verified phone', sampleMona, '', 'phone'),
    row('App alerts', 'On', 'F7/opt-out', 'bell'), row('Also use Sahi as a driver', '', 'F7/driver', 'drive'))),
    'Contact controls are separate from driver safety settings.'),
  state('opt-out', 'opt out confirm', sheet('F7/default', titleCard('Turn off app alerts?', 'Sahi won’t send you new app alerts from Ahmed. You can still get texts.',
    stack(primary('Turn off app alerts', 'F5/empty'), btn('Keep app alerts', 'F7/default', 'ghost')))),
    'An opted-out contact shows as such in the driver’s SOS results.'),
  state('driver', 'also use Sahi as a driver', contactPage('Contact settings', 'F7/default', scene(car('ok')), titleCard('Use Sahi as a driver too', 'Keep receiving help requests while you set up driving alerts on this phone.',
    stack(primary('Set up driving', 'A2/default'), btn('Go to Drive if already set up', 'B1/ready', 'ghost')))),
    'A contact can add the driver role without repeating contact verification. If driver setup is already complete, open Drive directly.'),
]);
