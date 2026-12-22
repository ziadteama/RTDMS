'use strict';

function parked(title, copy, face, fix = '', badge = '') {
  const paused = face === 'paused';
  return card((paused ? '' : chip(badge || (face === 'offline' ? 'Unit not connected' : 'Unit connected'), 'unit')) +
      heading(title, copy) + car(face) + `<div class="drive-controls">
      ${circleControl('Calibrate', 'focus', 'A6/intro')}${hold(true)}
      ${circleControl(paused ? 'Resume' : 'Pause', paused ? 'play' : 'pause', paused ? 'B1/ready' : 'B1/paused')}
      </div>`, 'center parked') +
      list('', fix || row('Check your protection', '', 'B5/good', 'shield')) +
      tripCard('Your eyes got heavy', 'Tue 22 Dec · 46 min · 2 alerts', '91', 'D2/scored') +
      '<div class="tiles">' + btn('This week <strong>91</strong>', 'D6/default', 'tile') +
        btn('Emergency contacts <strong>2</strong>', 'E6/list', 'tile') + '</div>' + tabs('Drive');
}
register('B', 'B1', 'Parked', 'FR-DRV-1 FR-DRV-4 FR-DRV-5 FR-SET-7 FR-SOS-3', [
  state('ready', 'ready', parked('Ready when you are', 'Sahi can see you.', 'ok', row('Crash detection is on', 'Ready to arm when you set off.', 'B5/good', 'shield')),
    'The trip starts when the unit connects. Simulate speed above 10 km/h using the controls outside the phone.'),
  state('connecting', 'connecting', parked('Looking for your unit', 'This takes a few seconds.', 'offline', '', 'Connecting'), 'Shown while reconnecting. It clears on its own if the unit responds.'),
  state('offline', 'unit offline', parked('Can’t find your unit', 'Check that it’s powered on.', 'offline', row('Check your protection', 'Your phone can still detect a crash when armed.', 'B5/offline', 'shield')), 'Phone-only crash detection and manual SOS can work without the unit.'),
  state('no-face', "can't see your face", parked('Can’t see your face', 'Adjust the camera so Sahi can see you.', 'noFace', row('Check the camera', '', 'B5/problems', 'eye')), 'A missing face has no alert tone or warning colour.'),
  state('calibrate', 'needs calibration', parked('Calibrate before you set off', 'Sahi needs to learn your eye and head position.', 'ok', row('Start calibration', '', 'A6/intro', 'focus')), 'Shown if calibration is missing or out of date.'),
  state('paused', 'paused', parked('Monitoring is paused', 'No alerts, trips or crash detection.', 'paused'), 'Pause is explicit and logs a gap. Manual SOS remains available.'),
  state('no-gps', 'no GPS', parked('Crash detection is off', 'No GPS. Your unit can still see you.', 'ok', row('Move to an open area', 'Check your location again.', 'B5/problems', 'pin')), 'Unit alerts can continue. Crash detection needs a current location and motion.'),
  state('gap', 'monitoring gap found on last drive', parked('Check your last drive', 'Sahi stopped in the background during it.', 'ok',
    row('Keep Sahi running', 'Allow background activity and auto-launch.', 'A4/steps', 'settings')), 'Shown when a missing heartbeat is detected on restart.'),
]);

const moving = (title, copy, face, fill = 'calm', speed = '62 km/h') =>
  card(`<span class="speed">${speed}</span><div class="moving-car">${car(face)}</div><div><h1>${title}</h1><p>${copy}</p></div>`, 'driving ' + fill) + hold();
register('B', 'B2', 'Driving, all good', 'FR-DRV-3 FR-DRV-6 FR-DET-4 FR-DRV-2', [
  state('default', 'default', moving('All good', 'Eyes on the road', 'drive'), 'Above 10 km/h the phone shows state, speed and hold-for-SOS only. Unlock below 7 km/h. Trip end follows a unit-disconnect timeout.'),
  state('no-gps', 'no GPS', moving('No GPS', 'Crash detection is off', 'drive', 'calm', 'Speed unavailable'), 'When speed is unavailable during a trip, keep the driving lock until a safe unlock is established.'),
  state('unit-lost', 'unit lost while driving', moving('Unit not connected', 'Sahi is not watching', 'offline', 'neutral'), 'A connection loss is surfaced promptly and clears on reconnect without a tap.'),
  state('no-face', "can't see you (no alert)", moving('Can’t see you', 'Face alerts are paused', 'noFace', 'neutral'), 'Calm notice only. No warning tone, vibration or severity colour.'),
]);
register('B', 'B3', 'Driving alert', 'FR-ALT-1 FR-ALT-3 FR-ALT-7 FR-DET-1 FR-DET-2 FR-DET-3 FR-DET-5 FR-DET-6', [
  state('away', 'looking away', moving('Eyes on<br>the road', 'You are looking away', 'away', 'short_beep'), 'Short warning. The unit leads with its buzzer. Text and the gaze direction also convey the alert.'),
  state('drinking', 'drinking', moving('Both hands<br>on the wheel', 'Drinking while driving', 'away', 'short_beep'), 'Decision: Use the short distraction warning and the aside face for the drinking example.'),
  state('drowsy', 'drowsy', moving('Take a<br>break soon', 'You look drowsy', 'drowsy', 'repeated'), 'Repeated alarm, voice and vibration mirror the unit. Heart rate is information only.'),
  state('phone', 'phone', moving('Put the<br>phone down', 'Phone in use', 'phone', 'continuous'), 'A continuous warning and the downward gaze distinguish phone use.'),
  state('max', 'strongest alarm', moving('Pull over<br>and rest', 'Strongest alarm', 'max', 'max'), 'Highest alarm, with a slow car pulse when motion is allowed. A watch can vibrate and cannot cancel SOS.'),
]);
const noticeBrand = '<div class="notice-brand">' + signature + '</div>';
const lockNotice = (title, copy, panel = '') => `<div class="lockscreen"><div class="lock-time">17:34</div><p>Tuesday, 22 December</p>${card(noticeBrand + heading(title, copy), 'notification ' + panel)}</div>`;
register('B', 'B4', 'Notifications and lock screen', 'FR-DRV-6 FR-ALT-2 FR-SET-7 FR-UNT-7', [
  state('monitoring', 'monitoring this trip', lockNotice('Monitoring this trip', 'Your unit is connected.'), 'Persistent while driving, including with the screen off. The unit can still alert if the phone disconnects.'),
  state('alert', 'alert', lockNotice('Take a break soon', 'You look drowsy', 'repeated'), 'Voice and vibration mirror the alert with the phone locked.'),
  state('lost', 'unit lost', lockNotice('Unit not connected', 'Sahi is not watching.'), 'Restores monitoring status on reconnect.'),
  state('stopped', 'monitoring stopped', lockNotice('Monitoring stopped', 'Open Sahi when parked to check your phone settings.'), 'A stopped session is recorded as a gap where Android allows detection.'),
]);
const health = (...cards) => page('Detection health', 'B1/ready', ...cards);
register('B', 'B5', 'Detection health', 'FR-UNT-4 FR-UNT-5 FR-DRV-4 FR-SOS-10', [
  state('good', 'all good', health(titleCard('Ready when you are', 'Last checked just now.', car('ok'), 'health'),
    list('Your protection', row('Unit connected', 'Ready', 'E2/connected', 'unit'), row('Camera sees you', 'Ready', 'A6/framing', 'eye'),
      row('Calibration is current', 'Ready', 'A6/intro', 'focus'), row('Crash detection is on', 'Arms when you set off.', 'E5/default', 'shield'),
      row('Emergency contacts set', '2 contacts', 'E6/list', 'person'), row('Phone permissions allowed', 'Ready', 'A3/granted', 'check'))),
    'Parked only. While driving, a concise status replaces the full checklist.'),
  state('checking', 'checking', health(scene(unitArt('clock')), titleCard('Checking', 'Sahi is checking your protection.', '<progress aria-label="Checking protection"></progress>')),
    'The last confirmed status is replaced when a new check finishes.'),
  state('problems', 'problems, each with one fix', health(titleCard('Check before you set off', 'Last checked just now.'),
    list('What needs attention', row('Camera blocked', 'Clear the view and check framing.', 'A6/framing', 'eye'),
      row('Eyes hard to see', 'Check the view without sunglasses while parked.', 'A6/framing', 'focus'),
      row('Unit is too warm', 'Park in a cool place and check again.', 'B5/checking', 'unit'),
      row('Unit needs an update', 'Update while parked.', 'E3/available', 'settings'),
      row('No GPS', 'Move to an open area and check again.', 'B5/checking', 'pin'))),
    'Illustrates each problem with one recovery action. Show only the items that need attention.'),
  state('offline', 'unit offline (phone-only protection)', health(scene(unitArt('minus')), titleCard('Unit not connected', 'Your phone can still detect a crash when armed. Driver alerts need the unit.'),
    list('What you can do', row('Check the unit', 'Make sure it’s on and nearby.', 'E2/offline', 'unit'),
      row('Check crash detection', 'Review your emergency settings.', 'E5/default', 'shield'))),
    'Phone-only protection requires the phone permissions, fresh GPS and motion.'),
]);
