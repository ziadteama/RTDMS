# Voice clips

Egyptian Arabic alert voice (ADR-023). Played by `src/services/voice-clips.ts`; the English text in `src/i18n` is the fallback.

ElevenLabs, model `eleven_v4`, voice "Laila - Calm and Heartfelt" (`oua9NqBQkGutJTPyaTFT`), 2026-12-23.
**Recorded on the free plan, which has no commercial licence. Re-record on a paid plan before real users.**

| File | Prompt | Used for |
|---|---|---|
| `phone` | [firm] [caring] سيب الموبايل دلوقتي... يستنّى شوية. | phone in use |
| `drowsy` | [softly] [concerned] شكلك تعبان... اقف وارتاح شوية. | drowsy |
| `distracted` | [firm] [caring] بُص قدامك... عينك عالطريق. | eyes off the road |
| `hands` | [firm] [caring] إيديك الاتنين عالدركسيون. | drinking |
| `general` | [calm] [firm] ركّز في السواقة. | any other alert |
| `danger` | [calm] [firm and reassuring] محتاجين نقف على جنب دلوقتي... بالراحة. | strongest alarm |
| `sos-30` | [calm] [reassuring] هنطلب مساعدة كمان تلاتين ثانية. [short pause] لو كله كويس... ندوس على "أنا تمام". | countdown at 30 s |
| `sos-10` | same, with كمان عشر ثواني | countdown at 10 s |
| `sos-soon` | same, with كمان ثواني | any other time left |

Rules for new lines (owner): speak to the driver directly, as an order («بص», «سيب», «اقف»), never "let's"; never shouting or startling; nothing that sounds like the news.
Nothing played while the crash alarm is listening may contain an OK word («تمام», «كويس»): the phone could hear itself and cancel the SOS. The SOS clips are safe because they only play when that alarm is off.

After recording: `scripts/voice-clip.sh <recording.mp3> <clip>` trims silence and evens out the loudness.

Still to record as direct orders; the files above hold the earlier wording:

| File | Prompt |
|---|---|
| `danger` | [calm] [firm and reassuring] اقف على جنب دلوقتي... بالراحة. |
| `sos-30` | [calm] [reassuring] هنطلب مساعدة كمان تلاتين ثانية. [short pause] لو كويس... دوس على "أنا تمام". |
| `sos-10` | same, with كمان عشر ثواني |
| `sos-soon` | same, with كمان ثواني |
