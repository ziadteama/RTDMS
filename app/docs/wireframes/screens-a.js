'use strict';

function guide(title, back, step, total, ...cards) {
  const track = `<div class="steps" aria-label="Step ${step} of ${total}">${Array.from({length:total}, (_,i)=>`<i class="${i < step ? 'past' : ''}"></i>`).join('')}</div>`;
  return head(title, back).replace('</header>', `<small>${step} of ${total}</small></header>`) + track + cards.join('');
}
const setup = (title, back, ...cards) => guide(title, back, [
  'Before you start', 'Permissions', 'Phone setup', 'Pair your unit', 'Calibrate',
  'Emergency contacts', 'Test message', 'Setup complete',
].indexOf(title) + 1, 8, ...cards);
const sampleMona = '+20 100 000 0001';
const sampleKarim = '+20 110 000 0002';
const privacyFacts = () => list('What Sahi keeps',
  row('Video and face data', 'The camera works on your Sahi unit. Video and face data stay on the unit, except saved clips you download or choose to share.', '', 'eye'),
  row('Trips, clips and heart rate', 'Trips and clips stay on this phone and your unit. Heart rate is saved on this phone by default. You can stop saving it or delete it.', '', 'phone'),
  row('During an SOS', 'Location and contact details go through Sahi’s cloud. Cloud copies of coordinates are removed within 24 hours.', '', 'shield'));
register('A', 'A1', 'Choose your role', 'FR-CON-1 FR-ACC-1', [
  state('role', 'driver or emergency contact', card(signature + '<p>Stay Sahi.</p>' + onRoad('ok'), 'welcome') +
    card('<h1>How will you use Sahi?</h1>' +
      row('I’m a driver', 'Set up your unit and driving alerts.', 'A2/default', 'drive') +
      row('I’m an emergency contact', 'Get help requests from a driver who invited you.', 'F1/code', 'person'), 'roles'),
  'The contact route skips driver permissions and pairing. Driving and SOS work without creating an account.'),
]);
register('A', 'A2', 'Consent', 'FR-SET-6 FR-ACC-4', [
  state('default', 'default', setup('Before you start', 'A1/role',
    titleCard('Sahi watches for tired eyes', 'Here is what it uses and what it keeps.', '', 'calm'),
    privacyFacts(), dock(primary('Agree and continue', 'A3/missing'))),
  'Consent is recorded before monitoring starts. You can pause monitoring and manage what is saved in Settings.'),
]);
const permissionList = granted => list('Android permissions', ...[
  ['Notifications', 'Trip status and alerts', 'bell'],
  ['Location', 'Crash detection and SOS', 'pin'],
  ['Nearby devices', 'Connect to your unit', 'unit'],
  ['SMS', 'Send help requests from this phone', 'sms'],
  ['Physical activity', 'Help detect a crash', 'drive'],
].map(([name, use, glyph]) => row(name, granted ? 'Allowed' : use, '', granted ? 'check' : glyph)));
register('A', 'A3', 'Permissions', 'FR-SET-2', [
  state('missing', 'some missing', setup('Permissions', 'A2/default', titleCard('Allow safety features', 'Android asks before Sahi uses these features.'), permissionList(false),
    dock(primary('Allow permissions', 'A3/granted'))),
  'Allow permissions represents returning from the Android permission prompts.'),
  state('granted', 'all granted', setup('Permissions', 'A2/default', titleCard('All permissions allowed', 'Sahi can use the safety features below.'), permissionList(true), dock(primary('Continue', 'A4/steps'))),
  'Continue is available when the permission check passes.'),
  state('blocked', 'blocked, open system settings', setup('Permissions', 'A3/missing', scene(phoneArt('pin')), titleCard('Location is blocked', 'Open Android settings and allow location for Sahi. Crash detection needs it.',
    stack(primary('Open system settings', 'A3/granted'), btn('Back to permissions', 'A3/missing', 'ghost')))),
  'The prototype shows the granted state after a simulated return from Android settings.'),
]);
register('A', 'A4', 'Keep Sahi running (realme / ColorOS battery and auto-launch steps)', 'FR-SET-2', [
  state('steps', 'steps to do', setup('Phone setup', 'A3/granted', scene(phoneArt('settings',true)), titleCard('Keep Sahi running', 'On realme and ColorOS phones, allow Sahi to run in the background.'),
    list('In your phone settings', row('1. Allow background activity', 'Settings → Battery → App battery management → Sahi'),
      row('2. Turn on auto-launch', 'Settings → Apps → Auto launch → Sahi')), dock(primary('I’ve done both', 'A4/done'), btn('Open phone settings', 'A4/done', 'ghost'))),
  'Menu names can vary by Android version. Return to Sahi after both changes.',
  'Decision: Use a manual confirmation for the two phone settings.'),
  state('done', 'done', setup('Phone setup', 'A4/steps', scene(phoneArt('check',true)), titleCard('Phone setup complete', 'Sahi can keep running in the background when your phone allows it.', stack(primary('Continue', 'A5/button')))),
  'The completion screen reflects the driver’s confirmation.'),
]);
const pair = (title, copy, actions, art, extra = '') => setup('Pair your unit', 'A4/done',
  scene(art), titleCard(title, copy, extra + stack(...actions), 'guide-copy'));
register('A', 'A5', 'Pair your unit', 'FR-UNT-1 FR-UNT-5 FR-UNT-2', [
  state('button', 'press the button', pair('Press the button on the unit', 'Turn on your Sahi unit. Press its pairing button when you’re ready.', [primary('I pressed the button', 'A5/searching')], unitArt('button')),
    'The physical button opens a short pairing window. One phone can own the unit at a time.'),
  state('searching', 'searching with window countdown', pair('Looking for your unit', 'Pair while the light on the unit is blinking.', [primary('Scan QR code', 'A5/scan'), btn('Type code', 'A5/code'), btn('Can’t find it', 'A5/not-found', 'ghost')], '<div class="pair-clock">' + countRing(60) + '</div>'),
    'The countdown shows the time left in the physical pairing window. It expires if the unit is not paired.',
    'Decision: Show a 60-second sample pairing window and offer both code-entry methods as soon as the unit is found.'),
  state('scan', 'scan QR', pair('Scan your unit’s code', 'Find the QR code on the label that came with your unit.', [btn('Type code instead', 'A5/code')], qrArt()),
    'The mock scanner stands in for the Android QR scanner. It does not show any camera video.'),
  state('code', 'type code', pair('Type the pairing code', 'Use the code on the label that came with your unit.', [primary('Pair unit', 'A5/paired'), btn('Scan code instead', 'A5/scan')], qrArt(), field('Pairing code', '', 'text', 'Enter code')),
    'The unit checks the code during the active pairing window. The state switcher shows rejected attempts.'),
  state('paired', 'paired', pair('Your unit is paired', 'This is the owner phone for your Sahi unit.', [primary('Calibrate', 'A6/intro')], unitArt()), 'Only the paired owner phone can manage this unit.'),
  state('not-found', 'no unit found', pair('Can’t find your Sahi unit', 'Check it’s powered on and nearby, then press its pairing button again.', [primary('Try again', 'A5/button')], unitArt('minus')), 'Shown when the search ends with no unit.'),
  state('wrong-code', 'wrong code', pair('That code didn’t match', 'Check the label on your unit and try again.', [primary('Try again', 'A5/code')], qrArt()), 'The unit stays unpaired.'),
  state('expired', 'window expired', pair('Pairing time ran out', 'Press the button on the unit to start again.', [primary('Start again', 'A5/button')], unitArt('clock')), 'An expired window cannot accept a code.'),
  state('bluetooth-off', 'Bluetooth off', pair('Turn on Bluetooth', 'Sahi needs Bluetooth to find your unit nearby.', [primary('Open Bluetooth settings', 'A5/button')], unitArt('bluetooth')), 'Returns to pairing after a simulated Android settings visit.'),
  state('owned', 'belongs to another phone', pair('Unit belongs to another phone', 'Forget the unit on the other phone first. If you lost that phone, reset ownership on your unit.', [primary('Reset ownership', 'E2/reset')], unitArt('lock')), 'No takeover through code entry.'),
  state('update', 'unit needs an update (contract mismatch)', pair('Your unit needs an update', 'Park and update your unit before you pair it.', [primary('View update', 'E3/available')], unitArt('update')), 'Shows when this app and unit cannot work together.'),
]);
const calibration = (title, copy, actions, view = 'open', extra = '') => setup('Calibrate', 'A5/paired',
  card(cameraArt(view, 'Camera view'), 'calibration-preview'),
  titleCard(title, copy, extra + stack(...actions)));
register('A', 'A6', 'Eye and position calibration', 'FR-UNT-3 FR-CLP-5', [
  state('intro', 'intro', calibration('Park and sit as you drive', 'Put the phone down and look where you would watch the road. A voice tells you what to do.', [primary('Start', 'A6/framing')]),
    'Parked only. The illustration represents live video from the unit. Audio cues let you look away from the phone.'),
  state('framing', 'framing', calibration('Check the camera view', 'Look straight ahead and hold still.', [primary('Continue', 'A6/open')], 'open',
    list('', row('Face in view', 'Ready', '', 'check'), row('Light and head position', 'Ready', '', 'check'))),
    'Continue when your face, lighting and head position are suitable.'),
  state('open', 'eyes open', calibration('Keep your eyes open', 'Look straight ahead for 10 seconds.', [primary('Next step', 'A6/closed')], 'open', progress('Eyes open', 6, 10)), 'A spoken cue starts the 10-second measurement. The progress shown is a sample.'),
  state('closed', 'eyes closed', calibration('Close your eyes', 'Keep them closed for 3 seconds.', [primary('See result', 'A6/good')], 'closed', progress('Eyes closed', 2, 3)), 'A spoken cue tells you when to open your eyes. The progress shown is a sample.'),
  state('good', 'good result', setup('Calibrate', 'A6/intro', titleCard('Calibration complete', 'Sahi can see your eyes and head position.', car('ok') + stack(primary('Continue', 'A7/empty')), 'center')), 'Save a successful calibration on the unit.'),
  state('poor', 'poor result', setup('Calibrate', 'A6/intro', scene(unitArt('focus')), titleCard('Let’s try that again', 'Adjust the camera and make sure your eyes are lit.', stack(primary('Try again', 'A6/framing')))), 'A weak reading asks for another pass.'),
  state('failed', 'failed', setup('Calibrate', 'A6/intro', scene(unitArt('failed')), titleCard('Couldn’t calibrate', 'Check that your unit is on and connected.', stack(primary('Try again', 'A6/intro'), btn('Check your unit', 'B5/offline')))), 'A failed run leaves the prior calibration unchanged if there was one.'),
]);
const contactFields = (name, number) => field('Name', name, 'text', 'Mona Hassan') + field('Phone number', number, 'tel', sampleMona) + '<small>Use an Egyptian mobile number.</small>';
const contactForm = (invalid = false) => setup('Emergency contacts', 'A7/empty', scene(envelope('person')), titleCard('Add someone you trust', 'They can get a text if you need help.',
  contactFields('Mona Hassan', invalid ? '+20 100' : '') +
  (invalid ? '<p role="alert">Enter a full Egyptian mobile number.</p>' : '') +
  stack('<button type="button" class="button primary" data-contact-save data-go="A7/added">Save contact</button>')));
register('A', 'A7', 'Add emergency contacts', 'FR-SOS-8', [
  state('empty', 'empty', setup('Emergency contacts', 'A6/good', scene(phoneArt('person')), titleCard('No emergency contacts yet', 'Add someone you trust so Sahi can tell them if you need help.', stack(primary('Add contact', 'A7/form'), btn('Skip for now', 'A9/default', 'ghost')))),
    'Skipping leaves 123 available as a tap-to-call action.'),
  state('form', 'add form', contactForm(), 'Save checks the mobile number before adding the contact. Use the sample number to test the happy path.'),
  state('invalid', 'invalid number', contactForm(true), 'TalkBack announces the error and the number stays editable.'),
  state('added', 'added', setup('Emergency contacts', 'A7/empty', scene(phoneArt('check')), list('Your contacts', row('Mona Hassan', sampleMona, 'A8/not-sent', 'person')), dock(primary('Test message', 'A8/not-sent'), btn('Add another', 'A7/form'))),
    'The test is per contact and is clearly marked as a test.'),
]);
const testMessage = (glyph, title, copy, actions) => setup('Test message', 'A7/added', scene(envelope(glyph)), titleCard(title, copy), list('Recipient', row('Mona Hassan', sampleMona, '', 'person')), dock(...actions));
register('A', 'A8', 'Test message per contact', 'FR-SOS-8', [
  state('not-sent', 'not sent', testMessage('sms', 'Send a test message', 'Your phone sends a text to let Mona know you added this number.', [primary('Send test', 'A8/sending'), btn('Skip test', 'A9/default', 'ghost')]), 'The test contains no emergency location.'),
  state('sending', 'sending', testMessage('clock', 'Sending test', 'Waiting for your phone to confirm.', [primary('Continue', 'A9/default'), btn('View test status', 'A8/delivered')]), 'The prototype previews a successful delivery report.'),
  state('delivered', 'delivered', testMessage('delivered', 'Test delivered', 'Your phone received a delivery report.', [primary('Continue', 'A9/default')]), 'Requires a delivery report.'),
  state('unconfirmed', 'not confirmed', testMessage('unknown', 'Test delivery not confirmed', 'Ask Mona if your text arrived, or try again.', [primary('Try again', 'A8/sending'), btn('Continue', 'A9/default')]), 'Missing delivery information is shown separately.'),
]);
register('A', 'A9', 'You are ready', 'FR-DRV-4', [
  state('default', 'default', setup('Setup complete', 'A8/not-sent', titleCard('You are ready', 'Check that your unit can see you before you set off.', onRoad('ok'), 'center'),
    list('Before your first drive', row('Check your protection', 'See your unit, camera and emergency settings.', 'B5/good', 'shield')), dock(primary('Go to Drive', 'B1/ready'))),
    'The parked screen checks current readiness when it opens.'),
]);
