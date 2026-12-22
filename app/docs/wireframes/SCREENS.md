# Sahi 1.0 wireframes: screen checklist

Source: Product Docs `04 PRD - SRS` and `05 UX Flows and Wireframes` section 3. Look: `app/docs/DESIGN.md` (Headlights).
Each line is `ID | screen | states that must be shown | requirements`. States are separated by `;`.

## A. First run
A1 | Choose your role | driver or emergency contact | FR-CON-1
A2 | Consent | default | FR-SET-6, FR-ACC-4
A3 | Permissions | some missing; all granted; blocked, open system settings | FR-SET-2
A4 | Keep Sahi running (realme / ColorOS battery and auto-launch steps) | steps to do; done | FR-SET-2
A5 | Pair your unit | press the button; searching with window countdown; scan QR; type code; paired; no unit found; wrong code; window expired; Bluetooth off; belongs to another phone; unit needs an update (contract mismatch) | FR-UNT-1, FR-UNT-5
A6 | Eye and position calibration | intro; framing; eyes open; eyes closed; good result; poor result; failed | FR-UNT-3, FR-CLP-5
A7 | Add emergency contacts | empty; add form; invalid number; added | FR-SOS-8
A8 | Test message per contact | not sent; sending; delivered; not confirmed | FR-SOS-8
A9 | You are ready | default | FR-DRV-4

## B. Drive
B1 | Parked | ready; connecting; unit offline; can't see your face; needs calibration; paused; no GPS; monitoring gap found on last drive | FR-DRV-1, FR-DRV-4, FR-DRV-5, FR-SET-7, FR-SOS-3
B2 | Driving, all good | default; no GPS; unit lost while driving; can't see you (no alert) | FR-DRV-3, FR-DRV-6, FR-DET-4
B3 | Driving alert | looking away; drinking; drowsy; phone; strongest alarm | FR-ALT-1, FR-ALT-3
B4 | Notifications and lock screen | monitoring this trip; alert; unit lost; monitoring stopped | FR-DRV-6, FR-ALT-2, FR-SET-7
B5 | Detection health | all good; checking; problems, each with one fix; unit offline (phone-only protection) | FR-UNT-4, FR-UNT-5, FR-DRV-4

## C. SOS
C1 | Countdown | crash 30 s; driver not responding 30 s; manual 10 s; no contacts | FR-SOS-1, FR-SOS-2
C2 | Delivery per contact | sending; mixed results; queued, no signal; one failed with retry; status unknown; acknowledged by a contact; contact opted out of push | FR-SOS-4, FR-SOS-5, FR-CON-4, FR-CON-6
C3 | Send the all clear | confirm; sending; sent | FR-SOS-6
C4 | Call for help | tap to call 123, never dialled automatically | FR-SOS-7
C5 | Recovered after restart | countdown resumed; was already sent | FR-SOS-1, FR-SOS-5
C6 | Contact's SMS | SOS; stale location; all clear | FR-SOS-4, FR-SOS-6

## D. Trips
D1 | Trips list | filled with rolling 14-day score and weekly trend; empty | FR-TRP-1, FR-TRP-4
D2 | Trip recap | scored; no alerts; too short to score; preparing; couldn't finish | FR-TRP-3
D3 | Trip replay | default; with incident and clip link; monitoring gap | FR-TRP-6
D4 | Why this score | list of deductions with evidence; one opened | FR-TRP-2
D5 | Alert detail: why, and was it wrong | reason; this was wrong; I was a passenger; score updated; couldn't save | FR-ALT-6, FR-TRP-5
D6 | Weekly coaching | default; not enough drives | FR-TRP-4
D7 | Clips | filled with storage meter; empty; unit out of reach; clip expired; storage full | FR-CLP-1, FR-CLP-3
D8 | Clip player | on the unit only; downloading; paused; downloaded, with impact marker at 0 s; delete confirm | FR-CLP-2, FR-CLP-3
D9 | Share consent | default | FR-CLP-4

## E. Settings
E1 | Settings home | default | FR-SET-1
E2 | Your unit | connected; offline; forget confirm; lost-phone reset | FR-UNT-1, FR-UNT-5, FR-UNT-6, FR-ACC-3
E3 | Unit update | up to date; available; blocked while moving; downloading; restarting; done; rolled back; failed; offline | FR-UNT-6
E4 | Alerts | default; first-week gentle start; one category opened | FR-ALT-4, FR-ALT-5
E5 | Emergency | default, countdown 30/45/60; crash detection off confirm | FR-SOS-2, FR-SOS-3
E6 | Contacts | list with role and state; edit; remove confirm; invite to Sahi | FR-SOS-8, FR-CON-2
E7 | Privacy and my data | default; heart-rate disclosure and delete; retention; export; delete all confirm | FR-SET-3, FR-SET-4, FR-SET-6, FR-CLP-4
E8 | Devices and registrations | list; revoke confirm | FR-ACC-3
E9 | About | default (hidden Diagnostics entry noted) | FR-SET-1, FR-SET-5

## F. Emergency contact mode
F1 | Accept an invitation | enter code; declined | FR-CON-2
F2 | Verify phone | enter number; enter code; wrong code | FR-CON-2, FR-ACC-2
F3 | Contact consent | default | FR-CON-2
F4 | Push notification | alert only: no name, number or location | FR-CON-3
F5 | Inbox | empty; loading; list; error; offline | FR-CON-3
F6 | Emergency detail | active; "I'm on it" sent; driver says they're OK; offline; location expired after 24 h | FR-CON-3, FR-CON-4, FR-ACC-4
F7 | Contact settings | default; opt out confirm; also use Sahi as a driver | FR-CON-2, FR-CON-5

## Requirements with no screen of their own
FR-DRV-2, FR-ALT-7, FR-SOS-9, FR-SOS-10, FR-UNT-2, FR-UNT-7, FR-ACC-1, FR-DET-1, FR-DET-2, FR-DET-3, FR-DET-5, FR-DET-6
