'use strict';

const tripDate = 'Tue 22 Dec · 17:13 · 46 min';
const tripEvents = () => list('During this drive', row('Looked away', '17:17', 'D5/reason', 'eye', 'away'), row('Heavy eyes', '17:34', 'D3/incident', 'eye', 'drowsy'));
register('D', 'D1', 'Trips list', 'FR-TRP-1 FR-TRP-4', [
  state('filled', 'filled with rolling 14-day score and weekly trend',
    titleCard('Trips', 'A usual week for you.', '<div class="inline-metric"><strong>91</strong><span>Last 14 days</span></div>') +
    card('<h2>Weekly trend</h2>' + weekChart() + '<div class="spread caption"><span>16 Nov</span><span>Usual range 86 to 94</span></div>', 'trend') +
    tripCard('One heavy-eyed moment', tripDate + ' · 2 alerts', '91', 'D2/scored') +
    tripCard('Steady the whole way', 'Mon 21 Dec · 32 min · No alerts', '100', 'D2/no-alerts', []) +
    list('', row('Weekly coaching', '', 'D6/default', 'path'), row('Clips', '', 'D7/filled', 'clip')) + tabs('Trips'),
    'Latest trips first. The sample rolling score and weekly trend use only scored driver trips, stored locally.'),
  state('empty', 'empty', titleCard('Trips', 'A recap will show after your first drive.') +
    titleCard('No trips yet', 'Your drives and scores show up here.', '', 'center empty') + tabs('Trips'),
    'Trips remain accessible offline when parked.'),
]);
const recap = (...cards) => page('Trip recap', 'D1/filled', ...cards);
register('D', 'D2', 'Trip recap', 'FR-TRP-3', [
  state('scored', 'scored', recap(titleCard('One heavy-eyed moment', tripDate, scoreRing(91), 'recap'),
    card('<h2>A steady start</h2><p>No alerts in the first four minutes.</p><h2>Take a break sooner</h2><p>Plan a stop before the last stretch.</p>'),
    tripEvents(), list('', row('Why this score', 'See how each alert affected it.', 'D4/list'), row('Replay trip', '', 'D3/default', 'path'), row('Clips', '', 'D7/filled', 'clip'))),
    'Shown after the trip ends and while parked. The arc and visible number show the same score.'),
  state('no-alerts', 'no alerts', recap(titleCard('Steady the whole way', 'Mon 21 Dec · 32 min', scoreRing(100), 'recap'),
    titleCard('No alerts recorded', 'Keep taking breaks on longer drives.', primary('Back to trips', 'D1/filled'))), 'No deductions are listed when no alerts were recorded.'),
  state('short', 'too short to score', recap(titleCard('Too short to score', 'This trip ended before there was enough driving to score it.', stack(primary('Back to trips', 'D1/filled'))), list('Trip details', row('Duration', '42 seconds'))), 'The trip is retained and excluded from score trends.'),
  state('preparing', 'preparing', recap(titleCard('Preparing your recap', 'Saving this trip on your phone.', '<progress aria-label="Preparing trip recap"></progress>')), 'Shown while the trip is finalised locally.'),
  state('failed', "couldn't finish", recap(titleCard('Couldn’t finish this trip', 'Try saving the trip again.', stack(primary('Try again', 'D2/preparing'), btn('Back to trips', 'D1/filled')))), 'Retry finalisation without duplicating the trip.'),
]);
function replay(kind) {
  const incident = kind === 'incident';
  const gap = kind === 'gap';
  const events = gap ? [...sampleEvents, { x: 250, kind: 'gap' }] : sampleEvents;
  const message = gap ? ['Monitoring gap at 17:42', 'Your unit disconnected here.'] :
    incident ? ['Heavy eyes at 17:34', 'Repeated alarm sounded.'] : ['Set off at 17:13', 'Sahi connected and the trip started.'];
  return page('Trip replay', 'D2/scored',
    incident ? titleCard('Your drive', tripDate, car('drowsy'), 'repeated replay-hero') : titleCard('Your drive', tripDate),
    card(drivePath(events, incident ? 194 : gap ? 250 : 16) +
      '<div class="path-controls"><div class="spread caption"><span>17:13</span><span>17:59</span></div>' +
      `<label class="field">Move through the drive<input type="range" min="0" max="46" value="${incident ? 21 : gap ? 29 : 0}" data-scrub></label></div>`, 'trend'),
    titleCard(...message), tripEvents(),
    list('', incident ? row('Open incident clip', 'Clip saved by your unit.', 'D8/unit', 'clip') :
      row(gap ? 'Check your unit' : 'See the monitoring gap', '', gap ? 'B5/offline' : 'D3/gap')));
}
register('D', 'D3', 'Trip replay', 'FR-TRP-6', [
  state('default', 'default', replay('default'), 'Move the time marker along the trip path. The event list also provides discrete targets.'),
  state('incident', 'with incident and clip link', replay('incident'), 'Scrubbing or selecting the event shows its time, alert and clip link.'),
  state('gap', 'monitoring gap', replay('gap'), 'The monitoring gap is marked as a labelled event and does not count as a driving alert.'),
]);
const whyScore = open => page('Why this score', 'D2/scored', titleCard('Two alerts affected your score', 'This drive scored 91 out of 100.'),
  list('Deductions',
    row('Looked away · −3 points', '17:17 · Looked away for 3 seconds', 'D5/reason', 'eye', 'away'),
    row('Heavy eyes · −6 points', '17:34 · Eyes closed for 3 seconds', 'D4/opened', 'eye', 'drowsy')),
  open ? titleCard('Heavy eyes at 17:34', 'Your eyes stayed closed for 3 seconds. The repeated alarm sounded.',
    stack(primary('Review alert', 'D5/reason'), btn('Close deduction', 'D4/list', 'ghost'))) : '');
register('D', 'D4', 'Why this score', 'FR-TRP-2', [
  state('list', 'list of deductions with evidence', whyScore(false), 'Explain the sample score in points and evidence for each alert.'),
  state('opened', 'one opened', whyScore(true), 'Opening a deduction reveals its evidence and a way to review it.'),
]);
const alertDetail = (...cards) => page('Alert detail', 'D4/list', ...cards);
register('D', 'D5', 'Alert detail: why, and was it wrong', 'FR-ALT-6 FR-TRP-5', [
  state('reason', 'reason', alertDetail(titleCard('Heavy eyes at 17:34', 'Your eyes stayed closed for 3 seconds. The repeated alarm sounded.', '', 'alert-evidence'),
    list('Review this alert', row('This was wrong', 'Tell Sahi to leave this alert out of your score.', 'D5/wrong'),
      row('I was a passenger', 'Leave the whole trip out of your score.', 'D5/passenger'))),
    'Feedback works locally while parked.'),
  state('wrong', 'this was wrong', alertDetail(titleCard('Mark the alert as wrong', 'This alert will be removed from your score.',
    '<label class="field">Note (optional)<textarea rows="3" placeholder="What happened?"></textarea></label>' +
    stack(primary('Save feedback', 'D5/updated'), btn('Cancel', 'D5/reason', 'ghost')))), 'Recompute after saving the dispute.'),
  state('passenger', 'I was a passenger', alertDetail(titleCard('You were a passenger', 'This trip stays in your history and is left out of your driving score.',
    stack(primary('Mark as passenger', 'D5/updated'), btn('Cancel', 'D5/reason', 'ghost')))), 'Recompute the rolling score without this trip.'),
  state('updated', 'score updated', alertDetail(titleCard('Score updated', 'Your change was saved.',
    '<div class="inline-metric"><strong>97</strong><span>New score, was 91</span></div>' + stack(primary('Back to recap', 'D2/scored')))),
    'After a wrong-alert report, the sample trip goes from 91 to 97 for heavy eyes or from 91 to 94 for looking away. After marking a passenger trip, the rolling score updates and this trip is left out.'),
  state('failed', "couldn't save", alertDetail(titleCard('Couldn’t save', 'Your change is still here. Try saving it again.', stack(primary('Retry', 'D5/updated'), btn('Back to alert', 'D5/reason')))),
    'The original score stays visible until the change is saved.'),
]);
register('D', 'D6', 'Weekly coaching', 'FR-TRP-4', [
  state('default', 'default', page('Weekly coaching', 'D1/filled', titleCard('A usual week for you', 'Your last drive had one heavy-eyed moment.'),
    titleCard('Plan a stop before the last stretch', 'A short break can help before you get tired.'),
    card(weekChart() + '<div class="spread caption"><span>16 Nov</span><span>This week</span></div>', 'trend'),
    list('', row('Review your last trip', tripDate, 'D2/scored', 'path'))), 'Compares your drives with your own usual range. The tip is based on a recorded event.'),
  state('not-enough', 'not enough drives', page('Weekly coaching', 'D1/filled', titleCard('Still learning your usual', 'A few scored drives will help Sahi show what’s usual for you.', primary('Back to trips', 'D1/filled'))), 'Shown when there are not enough scored drives for individual coaching.'),
]);
const clipShelf = (...cards) => page('Clips', 'D1/filled', ...cards);
const clipThumb = (label, detail, go) => `<button type="button" class="row clip-row" data-go="${go}"><span class="clip-thumb" aria-hidden="true">${cameraArt('clip', '')}</span><span>${label}<small>${detail}</small></span>${icon('next')}</button>`;
register('D', 'D7', 'Clips', 'FR-CLP-1 FR-CLP-3', [
  state('filled', 'filled with storage meter', clipShelf(titleCard('Saved clips', 'Clips appear after an incident.', '<h2>Phone storage</h2>' + progress('Clip storage', 32) + '<small>32 MB of 100 MB</small>'),
    list('22 December', clipThumb('Heavy eyes · 17:34', '16 MB · On your unit', 'D8/unit'),
      clipThumb('Possible crash · 08:42', '16 MB · On this phone', 'D8/downloaded')),
    list('21 December', clipThumb('Possible crash · 14:12', '16 MB · On this phone', 'D8/downloaded'))),
    'Each entry shows its recording time, type, size and where it is stored.',
    'Decision: Use a sample 100 MB clip storage limit to show the meter and full state.'),
  state('empty', 'empty', clipShelf(titleCard('No clips', 'Clips appear after an incident.', '', 'empty center')), 'The list only shows saved incident clips.'),
  state('unreachable', 'unit out of reach', clipShelf(titleCard('Can’t reach your Sahi unit', 'Connect to your unit to open clips stored there.', primary('Check connection', 'E2/offline')),
    list('On this phone', clipThumb('Possible crash · 08:42', '16 MB · Available offline', 'D8/downloaded'))),
    'Downloaded clips remain playable. No live camera preview appears in the library.'),
  state('expired', 'clip expired', clipShelf(titleCard('Clip expired', 'Your unit no longer has this clip.', primary('Back to clips', 'D7/filled'))), 'Shown when an incident exists but its clip has expired.'),
  state('full', 'storage full', clipShelf(titleCard('Clip storage is full', 'Delete a saved clip before downloading another.', progress('Clip storage full', 100)),
    list('On this phone', clipThumb('Possible crash · 08:42', '16 MB · Delete this clip', 'D8/delete'))), 'Downloading stalls until there is space to store the clip.'),
]);
const player = (...cards) => page('Clip player', 'D7/filled', ...cards);
register('D', 'D8', 'Clip player', 'FR-CLP-2 FR-CLP-3', [
  state('unit', 'on the unit only', player(titleCard('Incident clip', 'Tue 22 Dec · 16 MB · On your unit'),
    card('<div class="clip-placeholder">' + icon('clip') + '</div><p>Download to play on this phone.</p>' + primary('Download clip', 'D8/downloading'))),
    'The download uses your unit’s Wi-Fi and can be resumed.'),
  state('downloading', 'downloading', player(titleCard('Downloading clip', 'Keep your phone near your unit.',
    progress('Clip download', 62) + '<p>10 MB of 16 MB</p>' + stack(primary('Pause download', 'D8/paused'), btn('View finished download', 'D8/downloaded', 'ghost')))),
    'The prototype uses a sample progress snapshot.'),
  state('paused', 'paused', player(titleCard('Download paused', '10 MB of 16 MB saved.',
    progress('Clip download paused', 62) + stack(primary('Resume download', 'D8/downloading'), btn('Back to clips', 'D7/filled', 'ghost')))),
    'The download resumes from the amount already saved when the unit is reachable.'),
  state('downloaded', 'downloaded, with impact marker at 0 s', player(titleCard('Possible crash', 'Tue 22 Dec · 08:42 · On this phone'),
    card(cameraArt('clip', 'Sample saved clip') + '<div class="clip-timeline"><label class="field">Clip position<input type="range" min="-15" max="10" value="0" data-clip-range></label><div class="clip-labels"><span>−15 s</span><span>Impact · 0 s</span><span>+10 s</span></div></div>' +
      stack('<button type="button" class="button secondary" data-play>' + icon('play') + ' Play clip</button>')),
    list('', row('Share clip', '', 'D9/default', 'clip'), row('Delete download', '', 'D8/delete'))),
    'The marker is aligned to impact at 0 seconds. The illustration and moving playhead stand in for recorded video.'),
  state('delete', 'delete confirm', player(titleCard('Delete this download?', 'This removes the copy on your phone. A copy may still be on your unit.',
    stack(primary('Delete download', 'D7/empty'), btn('Keep clip', 'D8/downloaded', 'ghost')))),
    'Confirm before deleting. A unit copy remains available while it is retained there.'),
]);
register('D', 'D9', 'Share consent', 'FR-CLP-4', [
  state('default', 'default', page('Share clip', 'D8/downloaded', titleCard('Share this clip?', 'The clip may show your face or other people in the car. The app you share it with may save or upload a copy.'),
    card('<p>Sahi keeps your clip here until you choose to share it.</p>' + stack(
      '<button type="button" class="button primary" data-share>Agree and open share sheet</button><p class="caption" data-share-feedback role="status" hidden>Share sheet preview · Choose an app on Android.</p>',
      btn('Keep clip private', 'D8/downloaded', 'ghost')))),
    'Consent is required each time before opening the Android share sheet. The prototype never exports a file.'),
]);
