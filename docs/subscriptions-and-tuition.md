# Student subscriptions and tuition workspace

| Step | Deliverable | Status |
| --- | --- | --- |
| 1 | Add a teacher role, dedicated account provisioning, and independent teacher and operator authentication sessions. | Done |
| 2 | Build separate Sinhala and English staff sign-in pages with original education sketches, restrained animation, and reduced-motion support. | Done |
| 3 | Replace access to the student-side Admin panel with distinct teacher and platform operator workspaces. Put content operations in the operator console. | Planned |
| 4 | Let teachers open classes and share, rotate, or close join codes. Let signed-in students join or leave classes. | Planned |
| 5 | Let teachers assign reviewed papers and due dates. Give students an assignments page and link their submitted attempts to the assignment. | Planned |
| 6 | Show teachers completion and commonly missed marking points for their own assignments. Aggregate only reviewed responses. | Planned |
| 7 | Let a teacher turn a common mistake into homework with an instruction, due date, and related practice. | Planned |
| 8 | Add Free and Plus entitlements and a grading-credit ledger. Reserve during grading and charge only for a completed grading operation. | Planned |
| 9 | Add subscription checkout, renewal events, receipts, and cancellation with provider configuration and idempotent event handling. | Planned |
| 10 | Show the student's plan, grading allowance, renewal, receipts, and cancellation status in a bilingual subscription workspace. | Planned |
| 11 | Add a 30-day or 60-day Exam Sprint based on exam date, time available, and weak topics. | Planned |
| 12 | Add weekly reviewed mock sets with feedback and follow-up questions that test the same skill with a different question. | Planned |
| 13 | Publish Mathematics method, Science diagram, and interactive 3D History map practice with scoring and a free sample. | Planned |
| 14 | Show a weekly progress report with weak topics and next actions. Give the student control over exporting it for a parent or tutor. | Planned |
| 15 | Package reviewed notes, flashcards, and quizzes for offline revision. Validate and deduplicate results on reconnect. | Planned |
| 16 | Add the offline reader, quizzes, download and deletion controls, and sync status. | Planned |
| 17 | Verify student, teacher, and operator journeys, including authorization, billing fixtures, mobile layouts, and offline reconnect. | Planned |

## Teacher account provisioning

Apply Alembic head. A platform operator can create a teacher account from a local terminal. The command prompts for the password and uses a dedicated email address. Student registration creates a student account.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.teacher_account 'teacher@example.com' --language si
```

Teacher requests use `/auth/teacher/` for login, refresh, logout, and profile. Operator requests use `/auth/admin/`. Each uses a separate HttpOnly refresh cookie and only accepts refresh tokens issued for that portal. Teachers have access to their own tuition classes as those routes are added. Platform content tools stay under administrator authorization. During the UI transition, operators can also sign in through the existing workspace.

Open `/teacher/login` for teachers and `/admin/login` for operators. To verify the authentication boundary with original fixtures, run the following checks.

```powershell
.\.venv\Scripts\python.exe -m pytest --run-postgres apps/api/tests/test_auth.py
npm.cmd --prefix apps/web test
```
