# Student subscriptions and tuition workspace

| Step | Deliverable | Status |
| --- | --- | --- |
| 1 | Add a teacher role, dedicated account provisioning, and independent teacher and operator authentication sessions. | Done |
| 2 | Build separate Sinhala and English staff sign-in pages with original education sketches, restrained animation, and reduced-motion support. | Done |
| 3 | Replace access to the student-side Admin panel with distinct teacher and platform operator workspaces. Put content operations in the operator console. | Done |
| 4 | Let teachers open classes and share, rotate, or close join codes. Let signed-in students join or leave classes. | Done |
| 5 | Let teachers assign reviewed papers and due dates. Give students an assignments page and link their submitted attempts to the assignment. | Done |
| 6 | Show teachers completion and commonly missed marking points for their own assignments. Aggregate only reviewed responses. | Done |
| 7 | Let a teacher turn a common mistake into homework with an instruction, due date, and related practice. | Done |
| 8 | Add Free and Plus entitlements and a grading-credit ledger. Reserve during grading and charge only for a completed grading operation. | Done |
| 9 | Add subscription checkout, renewal events, receipts, and cancellation with provider configuration and idempotent event handling. | Done |
| 10 | Show the student's plan, grading allowance, renewal, receipts, and cancellation status in a bilingual subscription workspace. | Done |
| 11 | Add a 30-day or 60-day Exam Sprint based on exam date, time available, and weak topics. | Done |
| 12 | Add weekly reviewed mock sets with feedback and follow-up questions that test the same skill with a different question. | Done |
| 13 | Publish Mathematics method, Science diagram, and interactive 3D History map practice with scoring and a free sample. | Done |
| 14 | Show a weekly progress report with weak topics and next actions. Give the student control over exporting it for a parent or tutor. | Done |
| 15 | Package reviewed notes, flashcards, and quizzes for offline revision. Validate and deduplicate results on reconnect. | Done |
| 16 | Add the offline reader, quizzes, download and deletion controls, and sync status. | Done |
| 17 | Verify student, teacher, and operator journeys, including authorization, billing fixtures, mobile layouts, and offline reconnect. | Planned |

## Teacher account provisioning

Apply Alembic head. A platform operator can create a teacher account from a local terminal. The command prompts for the password and uses a dedicated email address. Student registration creates a student account.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.teacher_account 'teacher@example.com' --language si
```

Teacher requests use `/auth/teacher/` for login, refresh, logout, and profile. Operator requests use `/auth/admin/`. Each uses a separate HttpOnly refresh cookie and accepts refresh tokens issued for that portal. Operators manage platform content in `/console`.

Open `/teacher/login` for teachers and `/admin/login` for operators. To verify the authentication boundary with original fixtures, run the following checks.

```powershell
.\.venv\Scripts\python.exe -m pytest --run-postgres apps/api/tests/test_auth.py
npm.cmd --prefix apps/web test
```

## PayHere configuration

Set the merchant and app credentials, the public HTTPS app URL, and the approved monthly LKR amount through the environment. Checkout stays unavailable until these values are configured. Set `BILLING_SANDBOX=true` for provider testing. The app verifies the form notification and confirms the payment against the Merchant API before enabling Plus. Provider payment IDs deduplicate receipts. [Recurring API](https://support.payhere.lk/api-&-mobile-sdk/recurring-api) · [Subscription Manager API](https://support.payhere.lk/api-&-mobile-sdk/subscription-manager-api)

## History map

The game uses a simplified Sri Lanka coastline from public-domain [Natural Earth 1:10m](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-countries/). The 3D view extrudes the coastline for visual depth. Marking uses geographic distance with a 22 km tolerance. Reference sites follow the UNESCO entries for [Anuradhapura](https://whc.unesco.org/en/list/200/), [Polonnaruwa](https://whc.unesco.org/en/list/201/), [Sigiriya](https://whc.unesco.org/en/list/202/), [Kandy](https://whc.unesco.org/en/list/450/), and [Galle](https://whc.unesco.org/en/list/451/).

## Offline revision

While online, open a published lesson and select **Download for offline revision**. Open the pack from the lesson or from **Account → Offline revision**. The reader downloads the reviewed notes and keyed questions available for that lesson. A lesson with notes only has no quiz. Downloads are stored on this browser and can be deleted from the reader. Sign-out removes the currently active offline account from the reader.

The service worker caches the static reader files. Downloaded materials and pending results are stored by account in IndexedDB. Quiz results sync when the reader reconnects or when the student returns to the online workspace. Downloads expire at the end of paid access or after 30 days, whichever comes first. A queued result has a 14-day grace period to sync after the pack expires.
