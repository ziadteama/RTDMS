'use strict';

const tripDate = 'Tue 22 Dec · 17:13–17:59 · 46 min';
const alertRow = (away, go, points = false) => {
  const [label, time, reason, amount, glyph, severity] = away
    ? ['Looked away','17:17','Looked away for 3 seconds','−3','away','short_beep']
    : ['Heavy eyes','17:34','Eyes closed for 3 seconds','−6','heavy','repeated'];
  return `<button class="row event" data-go="${go}" data-incident="${away?'away':'drowsy'}">
    <i class="${severity}">${icon(glyph)}</i><span><strong>${label}</strong>${points ? '<small>'+reason+'</small>' : ''}</span>
    <time>${time}</time>${points ? '<b>'+amount+'</b>' : ''}${icon('next')}</button>`;
};
const tripEvents = () => list('2 alerts', alertRow(true,'D5/reason'), alertRow(false,'D3/incident'));
const weekly = () => weekChart() + '<div class="spread caption"><span>16 Nov</span><span>Usual range 86–94</span><span>This week</span></div>';
const trend = () => card('<h2>Weekly trend</h2>' + weekly(), 'trend');
const summary = (title, detail, score) =>
  `<div class="summary"><div>${heading(title, detail)}</div>${scoreRing(score)}</div>`;
const overview = (title, detail, score, alerts = sampleEvents) => card(summary(title,detail,score) + drivePath(alerts), 'recap');
const tripLink = (title, detail, score, go) =>
  `<button class="row history" data-go="${go}"><span>${title}<small>${detail}</small></span><b>${score}</b>${icon('next')}</button>`;
register('D', 'D1', 'Trips list', 'FR-TRP-1 FR-TRP-4', [
  state('filled', 'filled with rolling 14-day score and weekly trend',
    head('Trips') +
    card(summary('A usual week for you', 'Score over the last 14 days', 91) +
      '<h2>Weekly trend</h2>' + weekly(), 'trend rolling') +
    list('Recent drives', tripLink('Your eyes got heavy', 'Tue 22 Dec · 46 min · 2 alerts', 91, 'D2/scored'),
      tripLink('Steady the whole way', 'Mon 21 Dec · 32 min · No alerts', 100, 'D2/no-alerts')) +
    list('', row('Weekly coaching', 'Plan your next break', 'D6/default', 'path'), row('Clips', '', 'D7/filled', 'clip')) + tabs('Trips'),
    'Latest trips first. The sample rolling score and weekly trend use only scored driver trips, stored locally.'),
  state('empty', 'empty', head('Trips') + titleCard('No trips yet', 'Your first drive will show up here.', onRoad('ok'), 'empty') + tabs('Trips'),
    'Trips remain accessible offline when parked.'),
]);
const recap = (...cards) => page('Trip recap', 'D1/filled', ...cards);
register('D', 'D2', 'Trip recap', 'FR-TRP-3', [
  state('scored', 'scored', recap(overview('Your eyes got heavy', tripDate, 91),
    list('', row('Why this score', '', 'D4/list', 'path'),
      row('Monitoring gap at 17:42', '', 'D3/gap', 'clock')),
    tripEvents(), card('<h2>Take a break sooner</h2><p>Your eyes got heavy 21 minutes in.</p>', 'calm'),
    card(btn(icon('play')+'Replay trip','D3/default') + btn(icon('clip')+'Clips','D7/filled'), 'recap-links')),
    'Shown after the trip ends and while parked. The arc and visible number show the same score.'),
  state('no-alerts', 'no alerts', recap(overview('Steady the whole way', 'Mon 21 Dec · 32 min', 100, []), scene(car('ok')),
    titleCard('No alerts recorded', 'Keep taking breaks on longer drives.', primary('Back to trips', 'D1/filled'))), 'No deductions are listed when no alerts were recorded.'),
  state('short', 'too short to score', recap(scene(onRoad('ok')), titleCard('Too short to score', 'This trip ended before there was enough driving to score it.', '<p>Duration · 42 seconds</p>' + stack(primary('Back to trips', 'D1/filled')))), 'The trip is retained and excluded from score trends.'),
  state('preparing', 'preparing', recap(scene(phoneArt('path')), titleCard('Preparing your recap', 'Saving this trip on your phone.', '<progress aria-label="Preparing trip recap"></progress>')), 'Shown while the trip is finalised locally.'),
  state('failed', "couldn't finish", recap(scene(phoneArt('failed')), titleCard('Couldn’t finish this trip', 'Try saving the trip again.', stack(primary('Try again', 'D2/preparing'), btn('Back to trips', 'D1/filled')))), 'Retry finalisation without duplicating the trip.'),
]);
function replayMoment(minute) {
  const time = '17:' + (minute + 13);
  const [title, copy, face, tone, link] = ({
    0: ['Set off', 'Your unit connected and the trip started.', 'ok'],
    4: ['Looked away', 'The short alarm sounded.', 'away', 'short_beep', row('Review alert', '', 'D5/reason', 'eye', 'away')],
    21: ['Heavy eyes', 'The repeated alarm sounded.', 'drowsy', 'repeated', row('Open incident clip', 'Saved on your unit', 'D8/unit', 'clip')],
    29: ['Monitoring gap', 'Your unit disconnected here.', 'offline', '', row('Check your unit', '', 'B5/offline', 'unit')],
    46: ['Trip ended', '46 minutes · 2 alerts', 'ok'],
  })[minute] || ['On the road', 'No alert at this point.', 'drive'];
  return titleCard(title + ' at ' + time, copy, car(face), 'replay-hero ' + (tone || '')) +
    list('', link || row('See the monitoring gap', '17:42', 'D3/gap', 'clock'));
}
function replay(kind) {
  const minute = {incident:21, gap:29, default:0}[kind];
  const events = [...sampleEvents, { x:pathX(29), kind:'gap' }];
  return page('Trip replay', 'D2/scored',
    card('<h2>' + tripDate + '</h2>' + drivePath(events, pathX(minute)) +
      '<div class="path-controls"><div class="spread caption"><span>17:13</span><span>17:59</span></div>' +
      `<input aria-label="Move through the drive" aria-valuetext="17:${13+minute}" type="range" min="0" max="46" value="${minute}" data-scrub></div>`, 'trend replay'),
    `<div class="moment">${replayMoment(minute)}</div>`, tripEvents());
}
register('D', 'D3', 'Trip replay', 'FR-TRP-6', [
  state('default', 'default', replay('default'), 'Move the time marker along the trip path. The event list also provides discrete targets.'),
  state('incident', 'with incident and clip link', replay('incident'), 'Scrubbing or selecting the event shows its time, alert and clip link.'),
  state('gap', 'monitoring gap', replay('gap'), 'The monitoring gap is marked as a labelled event and does not count as a driving alert.'),
]);
const whyScore = open => page('Why this score', 'D2/scored',
  overview('Two alerts affected your score', 'Started at 100 points', 91),
  card('<h2>Points taken off</h2>' + alertRow(true,'D5/reason',true) +
    alertRow(false,open?'D4/list':'D4/opened',true), 'list deductions'),
  open ? card('<h2>Heavy eyes at 17:34</h2><p>Your eyes stayed closed for 3 seconds. The repeated alarm sounded.</p>' +
    stack(primary('Review alert', 'D5/reason'), btn('Close deduction', 'D4/list', 'ghost')), 'evidence') :
    card('<h2>91 out of 100</h2><p>Choose an alert to review it. You can tell Sahi if it was wrong.</p>', 'calm'));
register('D', 'D4', 'Why this score', 'FR-TRP-2', [
  state('list', 'list of deductions with evidence', whyScore(false), 'Explain the sample score in points and evidence for each alert.'),
  state('opened', 'one opened', whyScore(true), 'Opening a deduction reveals its evidence and a way to review it.'),
]);
const alertDetail = (...cards) => page('Alert detail', 'D4/list', ...cards);
register('D', 'D5', 'Alert detail: why, and was it wrong', 'FR-ALT-6 FR-TRP-5', [
  state('reason', 'reason', alertDetail(titleCard('Heavy eyes at 17:34', 'Your eyes stayed closed for 3 seconds. The repeated alarm sounded.', car('drowsy'), 'alert-evidence repeated'),
    list('Review this alert', row('This was wrong', 'Tell Sahi to leave this alert out of your score.', 'D5/wrong'),
      row('I was a passenger', 'Leave the whole trip out of your score.', 'D5/passenger'))),
    'Feedback works locally while parked.'),
  state('wrong', 'this was wrong', sheet('D5/reason', titleCard('Mark the alert as wrong', 'This alert will be removed from your score.',
    '<label class="field">Note (optional)<textarea rows="3" placeholder="What happened?"></textarea></label>' +
    stack(primary('Save feedback', 'D5/updated'), btn('Cancel', 'D5/reason', 'ghost')))), 'Recompute after saving the dispute.'),
  state('passenger', 'I was a passenger', sheet('D5/reason', titleCard('You were a passenger', 'This trip stays in your history and is left out of your driving score.',
    stack(primary('Mark as passenger', 'D5/updated'), btn('Cancel', 'D5/reason', 'ghost')))), 'Recompute the rolling score without this trip.'),
  state('updated', 'score updated', alertDetail(scene(phoneArt('check')), titleCard('Score updated', 'Your change was saved.',
    '<div class="inline-metric"><strong>97</strong><span>New score, was 91</span></div>' + stack(primary('Back to recap', 'D2/scored')))),
    'After a wrong-alert report, the sample trip goes from 91 to 97 for heavy eyes or from 91 to 94 for looking away. After marking a passenger trip, the rolling score updates and this trip is left out.'),
  state('failed', "couldn't save", alertDetail(scene(phoneArt('failed')), titleCard('Couldn’t save', 'Your change is still here. Try saving it again.', stack(primary('Retry', 'D5/updated'), btn('Back to alert', 'D5/reason')))),
    'The original score stays visible until the change is saved.'),
]);
register('D', 'D6', 'Weekly coaching', 'FR-TRP-4', [
  state('default', 'default', page('Weekly coaching', 'D1/filled', titleCard('A usual week for you', 'Your last drive had one heavy-eyed moment.'),
    trend(),
    card('<h2>Plan a stop before the last stretch</h2><p>A short break can help before you get tired.</p>' + onRoad('ok'), 'coach'),
    list('', row('Review your last trip', tripDate, 'D2/scored', 'path'))), 'Compares your drives with your own usual range. The tip is based on a recorded event.'),
  state('not-enough', 'not enough drives', page('Weekly coaching', 'D1/filled', scene(onRoad('ok')), titleCard('Still learning your usual', 'A few scored drives will help Sahi show what’s usual for you.', primary('Back to trips', 'D1/filled'))), 'Shown when there are not enough scored drives for individual coaching.'),
]);
const clipShelf = (...cards) => page('Clips', 'D1/filled', ...cards);
const clipThumb = (label, detail, go, recording = 'morning') => `<button type="button" class="row clip-row" data-recording="${recording}" data-go="${go}"><span class="clip-thumb" aria-hidden="true">${cameraArt('clip', '') + icon(go === 'D8/unit' ? 'update' : 'play')}</span><span>${label}<small>${detail}</small></span>${icon('next')}</button>`;
register('D', 'D7', 'Clips', 'FR-CLP-1 FR-CLP-3', [
  state('filled', 'filled with storage meter', clipShelf(card('<div class="spread"><h2>Phone storage</h2><small>32 MB of 100 MB</small></div>' + progress('Clip storage', 32) +
      '<p>Clips appear after an incident.</p>', 'storage'),
    list('22 December', clipThumb('Heavy eyes · 17:34', '16 MB · On your unit', 'D8/unit'),
      clipThumb('Possible crash · 08:42', '16 MB · On this phone', 'D8/downloaded')),
    list('21 December', clipThumb('Possible crash · 14:12', '16 MB · On this phone', 'D8/downloaded', 'earlier'))),
    'Each entry shows its recording time, type, size and where it is stored.',
    'Decision: Use a sample 100 MB clip storage limit to show the meter and full state.'),
  state('empty', 'empty', clipShelf(scene(film('clip')), titleCard('No clips', 'Clips appear after an incident.')), 'The list only shows saved incident clips.'),
  state('unreachable', 'unit out of reach', clipShelf(scene(unitArt('minus')), titleCard('Can’t reach your Sahi unit', 'Connect to your unit to open clips stored there.', primary('Check connection', 'E2/offline')),
    list('On this phone', clipThumb('Possible crash · 08:42', '16 MB · Available offline', 'D8/downloaded'))),
    'Downloaded clips remain playable. No live camera preview appears in the library.'),
  state('expired', 'clip expired', clipShelf(scene(film('clock')), titleCard('Clip expired', 'Your unit no longer has this clip.', primary('Back to clips', 'D7/filled'))), 'Shown when an incident exists but its clip has expired.'),
  state('full', 'storage full', clipShelf(scene(film('clip')), titleCard('Clip storage is full', 'Delete a saved clip before downloading another.', progress('Clip storage full', 100)),
    list('On this phone', clipThumb('Possible crash · 08:42', '16 MB · Delete this clip', 'D8/delete'))), 'Downloading stalls until there is space to store the clip.'),
]);
const player = (...cards) => page('Clip player', 'D7/filled', ...cards);
register('D', 'D8', 'Clip player', 'FR-CLP-2 FR-CLP-3', [
  state('unit', 'on the unit only', player(scene(film('update')), titleCard('Heavy eyes at 17:34', 'Tue 22 Dec · 16 MB · On your unit',
    '<p>Download to play on this phone.</p>' + stack(primary('Download clip', 'D8/downloading')))),
    'The download uses your unit’s Wi-Fi and can be resumed.'),
  state('downloading', 'downloading', player(scene(film('update'), 'Heavy eyes · 17:34'), titleCard('Downloading clip', 'Keep your phone near your unit.',
    progress('Clip download', 62) + '<p>10 MB of 16 MB</p>' + stack(primary('Pause download', 'D8/paused')))),
    'The prototype uses a sample progress snapshot.'),
  state('paused', 'paused', player(scene(film('pause'), 'Heavy eyes · 17:34'), titleCard('Download paused', '10 MB of 16 MB saved.',
    progress('Clip download paused', 62) + stack(primary('Resume download', 'D8/downloading'), btn('Back to clips', 'D7/filled', 'ghost')))),
    'The download resumes from the amount already saved when the unit is reachable.'),
  state('downloaded', 'downloaded, with impact marker at 0 s', player(titleCard('Possible crash', 'Tue 22 Dec · 08:42 · On this phone'),
    card(cameraArt('clip', 'Saved clip') + '<div class="clip-timeline"><label class="field"><span class="spread">Clip position<output data-position>0 s</output></span><input type="range" min="-15" max="10" value="0" data-clip-range></label><div class="clip-labels"><span>−15 s</span><span>Impact · 0 s</span><span>+10 s</span></div></div>' +
      stack('<button type="button" class="button secondary" data-play>' + icon('play') + ' Play clip</button>')),
    list('', row('Share clip', '', 'D9/default', 'share'), row('Delete download', '', 'D8/delete', 'trash'))),
    'The marker is aligned to impact at 0 seconds. The illustration and moving playhead stand in for recorded video.'),
  state('delete', 'delete confirm', sheet('D8/downloaded', titleCard('Delete this download?', 'This removes the copy on your phone. A copy may still be on your unit.',
    stack(primary(icon('trash') + 'Delete download', 'D7/empty'), btn('Keep clip', 'D8/downloaded', 'ghost')))),
    'Confirm before deleting. A unit copy remains available while it is retained there.'),
]);
register('D', 'D9', 'Share consent', 'FR-CLP-4', [
  state('default', 'default', sheet('D8/downloaded', titleCard('Share this clip?', 'The clip may show your face or other people in the car. The app you share it with may save or upload a copy.'),
    card('<p>Sahi keeps your clip here until you choose to share it.</p>' + stack(
      '<button type="button" class="button primary" data-share>Agree and open share sheet</button><p class="caption" data-share-feedback role="status" hidden>Choose an app to share with.</p>',
      btn('Keep clip private', 'D8/downloaded', 'ghost')))),
    'Consent is required each time before opening the Android share sheet. The prototype never exports a file.'),
]);
