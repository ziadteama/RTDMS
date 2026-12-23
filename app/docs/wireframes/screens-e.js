'use strict';

const settingsPage = (title, ...cards) => page(title, 'E1/default', ...cards);
register('E', 'E1', 'Settings home', 'FR-SET-1', [
  state('default', 'default', titleCard('Settings', 'Unit connected', car('ok'), 'health settings-home') +
    list('', row('Your unit', '', 'E2/connected', 'unit'), row('Unit update', '', 'E3/current', 'update')) +
    list('', row('Alerts', '', 'E4/default', 'bell'), row('Emergency', '', 'E5/default', 'shield'), row('Emergency contacts', '', 'E6/list', 'person')) +
    list('', row('Privacy and my data', '', 'E7/default', 'shield'), row('Devices and registrations', '', 'E8/list', 'phone'), row('Permissions', '', 'A3/granted', 'check'),
      row('Keep Sahi running', '', 'A4/steps', 'settings'), row('About', '', 'E9/default', 'unknown')) +
    card(segments('Theme', ['Dark', 'Light'], 'Dark', 'theme')) + tabs('Settings'),
    'Settings are reachable while parked. The theme switch applies to the phone contents.'),
]);
const connectedUnit = () => list('Your Sahi unit', row('Status', 'Connected', '', 'check'), row('Calibrate', 'Done', 'A6/intro', 'focus'),
  row('Unit update', '', 'E3/current', 'update'), row('Connect a different unit', '', 'A5/button', 'bluetooth'), row('Forget this unit', '', 'E2/forget','trash'));
register('E', 'E2', 'Your unit', 'FR-UNT-1 FR-UNT-5 FR-UNT-6 FR-ACC-3', [
  state('connected', 'connected', settingsPage('Your unit', scene(unitArt(), 'Paired with this phone'), connectedUnit()), 'One owner phone can change settings or forget this unit. Replacing it requires secure pairing.'),
  state('offline', 'offline', settingsPage('Your unit', scene(unitArt('minus')), titleCard('Unit not connected', 'Check that it is powered on and nearby.', stack(primary('Try connection again', 'E2/connected'))),
    list('', row('Check your protection', '', 'B5/offline'), row('Forget this unit', '', 'E2/forget','trash'), row('Reset ownership', 'Use when your old phone is lost.', 'E2/reset'))),
    'Phone-only protection can continue when its own requirements are met.'),
  state('forget', 'forget confirm', sheet('E2/connected', titleCard('Forget this unit?', 'You will need to pair again to reconnect.',
    stack(primary(icon('trash') + 'Forget unit', 'E2/offline'), btn('Keep unit', 'E2/connected', 'ghost')))), 'Confirms removal of the current phone’s pairing.'),
  state('reset', 'lost-phone reset', page('Your unit', 'E2/offline', scene(unitArt('lock')), titleCard('Lost your old phone?', 'Use the reset steps printed with your unit to remove its old owner. Then pair again on this phone.',
    stack(primary('Start pairing', 'A5/button'), btn('Back to your unit', 'E2/offline', 'ghost')))),
    'Physical access is required to reset the previous owner. A new pairing code cannot replace a bound owner.',
    'Decision: Refer to the unit’s printed reset steps until the physical reset gesture is confirmed.'),
]);
const unitUpdate = (glyph, title, detail, extra = '') => page('Unit update', 'E1/default',
  scene(glyph === 'drive' ? car('drive') : unitArt(glyph)),
  titleCard(title, detail, extra, 'update-copy'));
register('E', 'E3', 'Unit update', 'FR-UNT-6', [
  state('current', 'up to date', unitUpdate('check', 'Your unit is up to date', 'Current version · 1.0', stack(btn('Check for updates', 'E3/available'))), 'Version shown is a sample.'),
  state('available', 'available', unitUpdate('update', 'Update available', 'Version 1.1 improves reconnecting after a drive.',
    '<p>Current version · 1.0</p><p>Park and keep the unit powered until the update finishes.</p>' +
    stack(primary('Update when parked', 'E3/downloading'), btn('Later', 'E2/connected', 'ghost'))), 'Check the update is authentic before installation. The example version and release note are illustrative.',
    'Decision: Show a sample reconnect fix as the update’s release note.'),
  state('moving', 'blocked while moving', unitUpdate('drive', 'Park to update', 'Your unit keeps watching while you drive. Park to install the update.'), 'If motion starts before installation, block the update.'),
  state('downloading', 'downloading', unitUpdate('update', 'Downloading update', 'Keep the unit powered and your phone nearby.',
    '<div class="spread"><strong>Version 1.1</strong><span>64%</span></div>' + progress('Update download', 64) + '<small>Next, your unit will restart.</small>'), 'The update is verified before the unit restarts. The progress is a sample snapshot.'),
  state('restarting', 'restarting', unitUpdate('retry', 'Unit restarting', 'Driver alerts are paused while the unit restarts. Stay parked.',
    '<div class="spread"><strong>Version 1.1</strong><span>Restarting</span></div><progress aria-label="Unit restarting"></progress>'), 'The unit can protect until reboot begins.'),
  state('done', 'done', unitUpdate('check', 'Update complete', 'Your Sahi unit is connected again.', stack(primary('Done', 'E2/connected'))), 'Show success after the restarted unit reconnects and passes its checks.'),
  state('rollback', 'rolled back', unitUpdate('retry', 'Previous version restored', 'The update didn’t start correctly. Your unit is back on version 1.0.',
    stack(primary('Done', 'E2/connected'))), 'Shown when the update fails to boot and the unit restores its previous version.'),
  state('failed', 'failed', unitUpdate('failed', 'Couldn’t finish the update', 'Your unit is still on its current version.',
    stack(primary('Try again', 'E3/available'))), 'Covers failed download or verification before installation.'),
  state('offline', 'offline', unitUpdate('minus', 'Can’t check for updates', 'Connect to your Sahi unit and check your internet connection.',
    stack(primary('Try again', 'E3/current'), btn('Check your unit', 'E2/offline'))), 'No update starts while the required connections are unavailable.',
    'Decision: Ask for both the unit connection and internet until the update transfer path is confirmed.'),
]);
register('E', 'E4', 'Alerts', 'FR-ALT-4 FR-ALT-5', [
  state('default', 'default', settingsPage('Alerts', card(car('away') + heading('Driving alerts','Choose a category to adjust it.'), 'health'), list('Alert categories', row('Looking away', 'Normal', 'E4/category', 'away'), row('Drowsiness', 'Normal', 'E4/category', 'heavy'),
    row('Phone use', 'Normal', 'E4/category', 'phone'), row('Drinking', 'Normal', 'E4/category', 'drive')),
    list('Getting started', row('First-week gentle start', 'On', 'E4/gentle')), card('<button type="button" class="button secondary" data-test-alert>' + icon('bell') + ' Test alert</button><p class="caption" data-alert-feedback role="status" hidden>Test alert played</p>')),
    'Park to change alert preferences. Each category uses plain sensitivity levels. Repeats are spaced to reduce distraction.'),
  state('gentle', 'first-week gentle start', page('Alerts', 'E4/default', scene(car('ok')), titleCard('First-week gentle start', 'Sahi eases you into reminders during your first week. Strong warnings still sound.',
    toggle('Gentle start', true, 'gentle') + stack(primary('Done', 'E4/default')))), 'Repeated reminders can be spaced further apart during the first week.'),
  state('category', 'one category opened', page('Alerts', 'E4/default', scene(car('away')), titleCard('Looking away', 'Choose how early Sahi reminds you.',
    segments('Sensitivity', ['Low', 'Normal', 'High'], 'Normal', 'sensitivity') + toggle('Sound and voice', true, 'alertSound') + toggle('Vibration', true, 'alertVibration') + stack(primary('Done', 'E4/default')))),
    'This is the sample layout for each alert category. Controls apply to the open category.'),
]);
register('E', 'E5', 'Emergency', 'FR-SOS-2 FR-SOS-3', [
  state('default', 'default, countdown 30/45/60', settingsPage('Emergency', card('<h2>SOS countdown</h2><p>Applies after a possible crash or when the driver doesn’t respond. Manual SOS gives you 10 seconds.</p>' +
    segments('Time to cancel', ['30 s', '45 s', '60 s'], '30 s', 'countdown'), 'emergency-settings'),
    list('Protection', row('Crash detection', 'On · Arms when speed and location are ready.', 'E5/crash-off', 'shield'), row('Emergency contacts', '2 contacts', 'E6/list', 'person'),
      row('Call for help', '123 · Tap to call', 'C4/call', 'phone'))), 'Changing the countdown affects future automatic incidents. SOS always requires a tap to open the dialler.'),
  state('crash-off', 'crash detection off confirm', sheet('E5/default', titleCard('Turn off crash detection?', 'Sahi won’t start an SOS after a possible crash. You can still hold for SOS.',
    stack('<button type="button" class="button primary" data-crash-off data-go="E5/default">Turn off crash detection</button>', btn('Keep it on', 'E5/default', 'ghost')))),
    'Confirm before disabling automatic crash detection. Manual SOS remains available.'),
]);
register('E', 'E6', 'Contacts', 'FR-SOS-8 FR-CON-2', [
  state('list', 'list with role and state', settingsPage('Emergency contacts', scene(envelope('person')), list('Your contacts', row('Mona Hassan', sampleMona + ' · SMS and app alerts · Active', 'E6/edit', 'person'),
    row('Karim Ali', sampleKarim + ' · SMS only · Active', 'E6/edit', 'person')),
    dock(primary('Add contact', 'A7/form'), btn('Invite to Sahi', 'E6/invite'))), 'SMS-only contacts can still receive SOS. The app role is optional.'),
  state('edit', 'edit', page('Emergency contacts', 'E6/list', titleCard('Edit Mona’s contact', '', contactFields('Mona Hassan', sampleMona) + toggle('Active contact') +
    stack(primary('Save', 'E6/list'), btn('Send test message', 'A8/not-sent'), btn(icon('trash') + 'Remove contact', 'E6/remove', 'ghost')), 'edit-contact')), 'The example edits Mona. Changes need a valid Egyptian mobile number.'),
  state('remove', 'remove confirm', sheet('E6/list', titleCard('Remove Mona?', 'Mona will stop getting new help requests from you.',
    stack(primary(icon('trash') + 'Remove contact', 'E6/list'), btn('Keep contact', 'E6/list', 'ghost')))), 'Removing a contact also ends their invitation or registration for this driver.'),
  state('invite', 'invite to Sahi', page('Emergency contacts', 'E6/list', scene(envelope('person')), titleCard('Invite a contact to Sahi', 'Send this code to Mona to enter in Sahi.',
    '<div class="invitation-code">642 018</div>' + stack(primary('Done', 'E6/list')))),
    'Invitation enrollment is optional and requires verification and consent.'),
]);
register('E', 'E7', 'Privacy and my data', 'FR-SET-3 FR-SET-4 FR-SET-6 FR-CLP-4', [
  state('default', 'default', settingsPage('Privacy and my data',
    list('Your choices', row('Pause monitoring', 'Pause alerts, trips and automatic crash detection.', 'B1/paused', 'pause'), row('Heart rate', 'Saved with trips by default', 'E7/heart', 'heart'),
      row('Keep trips and clips', 'Choose how long they stay.', 'E7/retention', 'clock'), row('Export my data', '', 'E7/export', 'share'), row('Delete all data', '', 'E7/delete', 'trash')), privacyFacts()),
    'Settings are available without an account. Clip export requires its own consent.'),
  state('heart', 'heart-rate disclosure and delete', page('Privacy and my data', 'E7/default', titleCard('Heart rate', 'Your watch readings stay on this phone. They don’t affect your score.',
    watchArt(), 'privacy-title'), card(toggle('Save heart rate with trips', true, 'heartRate') + '<p>Saving is on by default. Turn it off to stop saving new readings.</p>'), dock('<button type="button" class="button secondary" data-delete-heart>Delete saved heart rate</button><p class="caption" data-heart-feedback role="status" hidden>Heart-rate history deleted.</p>')),
    'Deleting readings leaves trips and scores in place. Heart rate does not indicate tiredness.',
    'Decision: Confirm heart-rate deletion inline before the prototype reports deletion.'),
  state('retention', 'retention', page('Privacy and my data', 'E7/default', titleCard('Keep trips and clips', 'Choose how long to keep copies on this phone.',
    dataJourney('path','clock'), 'privacy-title'), card(segments('Trips', ['30 days', '90 days', 'Until deleted'], 'Until deleted', 'tripRetention')), card(
    segments('Clips', ['7 days', '30 days', 'Until deleted'], '30 days', 'clipRetention')),
    dock(primary('Done', 'E7/default'))),
    'Cloud SOS coordinates expire within 24 hours regardless of local retention.',
    'Decision: Offer 30 days, 90 days or manual deletion for trips, and 7 days, 30 days or manual deletion for clips.'),
  state('export', 'export', page('Privacy and my data', 'E7/default', titleCard('Export my data', 'Create a copy of your trips and settings. Exported files may be kept by the app you share them with.',
    '', 'privacy-title'), list('In your export', row('Trips', 'Your saved drives', '', 'path'), row('Settings', 'Your preferences', '', 'settings')),
    list('Kept separate', row('Clips', 'Share each clip from its player.', '', 'clip'), row('Heart rate', 'Readings stay on this phone.', '', 'heart')),
    dock('<button type="button" class="button primary" data-share>Create export</button><p class="caption" data-share-feedback role="status" hidden>Choose an app for your export.</p>', btn('Share a clip separately', 'D7/filled'))),
    'The local export does not send data automatically.',
    'Decision: Keep clips and heart-rate readings out of the general export. Use the clip-specific consent for sharing footage.'),
  state('delete', 'delete all confirm', sheet('E7/default', titleCard('Delete all data?', 'This removes trips, clips, heart rate, contacts and settings on this phone. Sahi will remove your cloud registrations and SOS records.',
    '<p>This can’t be undone. Sahi will start again at consent.</p>' + stack(primary(icon('trash') + 'Delete all data', 'A2/default'), btn('Keep my data', 'E7/default', 'ghost')))),
    'The prototype returns to consent without touching any real data.'),
]);
register('E', 'E8', 'Devices and registrations', 'FR-ACC-3', [
  state('list', 'list', settingsPage('Devices and registrations', scene(unitArt('phone')), list('Paired unit', row('Your Sahi unit', 'Owned by this phone', 'E2/connected', 'unit')),
    list('Contact registrations', row('Mona Hassan', 'App alerts active', 'E8/revoke', 'person'))),
    'The driver can manage a paired unit or revoke a contact’s app registration.'),
  state('revoke', 'revoke confirm', sheet('E8/list', titleCard('Remove Mona’s app access?', 'Mona will no longer receive app alerts from you. Texts still go to active contacts.',
    stack(primary(icon('trash') + 'Remove app access', 'E8/list'), btn('Keep access', 'E8/list', 'ghost')))),
    'Revoking app access invalidates the registration. SMS coverage is controlled separately.'),
]);
register('E', 'E9', 'About', 'FR-SET-1 FR-SET-5', [
  state('default', 'default (hidden Diagnostics entry noted)', settingsPage('About', card(signature + '<p>Stay Sahi.</p>' + onRoad('ok'), 'welcome'),
    list('Driver alerts, trip scores and SOS', row('Version', '1.0'), row('Privacy and my data', '', 'E7/default', 'shield'))),
    'Diagnostics is hidden. Tap the version seven times in the app to open the team-only entry. It is not an approval screen.'),
]);
