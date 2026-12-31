# Learn Lessons and My Study Plan

## Readiness and Mark Recovery

- Open **O/L Readiness Check** from the account menu or My Study Plan. Each core subject has six original questions across three Grade 10 or Grade 11 topics. English Language uses English questions. The other subjects use Sinhala questions and the controls follow the account language.
- The result shows scores for the sampled topics and links to suggested first-week lessons and past-paper practice. The latest result for each subject is saved. My Study Plan prioritizes the first reading task for missed topics when students open or reschedule a plan for those subjects.
- In written results, open **Mark Recovery** below the marking points for an answer that lost marks. Write a new answer and select **Check rewrite**. The latest scored rewrite is saved, and the comparison uses the original point values and original rubric text. This applies to graded individual written answers with stored marking points.
- Run `python -m pytest --run-postgres -k "rewrite or readiness"` and `npm --prefix apps/web run test:e2e -- -g "Mark Recovery|O/L readiness"` to check both flows. The tests use original fixtures and a simulated grading provider.

This plan extends the signed-in Examiner AI workspace for Grade 10 and Grade 11 O/L students. A student opens a textbook-linked lesson, saves a revision note, tries a quick check, and sees the result inform later revision. The tables below record the integration points and delivery sequence.

## Existing routes and services

| Area | Existing implementation | How the new workflow uses it |
| --- | --- | --- |
| Subject navigation | `GET /subjects`, `apps/web/app/lib/navigation.ts`, and `components/workspace.tsx` | Add Learn Lessons under each subject and My Study Plan to the signed-in workspace. Extend the current guarded route parser and same-origin API allowlist. |
| Textbook chapters | `GET /exam/chapters?subject_id=…`, `exam/chapters.py`, and `exam/engine.py::chapter_bank` | Reuse subject-scoped book, grade, chapter and section resolution. The current chapter response ID comes from the first matching textbook chunk and can change when chunks are rebuilt. Persist a lesson's own ID and its existing document/chapter identity. Resolve the live chapter ID at the API boundary. |
| Textbook citations | `GET /library`, `GET /documents/{document_id}/pdf`, `schemas/study.py::Citation`, and `PdfPane` in the workspace dialog | Use the existing authenticated reader. Store a document ID, source checksum and one-based PDF page for each reference. Show the printed page label separately when available. |
| Study Desk | Streaming `POST /ask`, `GET /study/history/{conversation_id}`, and `components/study-desk.tsx` | Pass a validated lesson context into a lesson-scoped conversation and reuse the current subject and topic filtering, citation display and bilingual input. Resolve lesson scope server-side. Existing `topic_id` identifies a Topic row and is distinct from a chapter response ID. |
| Question selection and marking | `exam/engine.py::eligibility`, `eligible_questions`, `ExamSession`, `SessionAnswer`, `Attempt`, and `Grade` | Reuse the question bank, option IDs, rubric points and normal save/submit/result lifecycle. Use reviewed lesson-to-question links for quick checks. The chapter bank supplies past-paper MCQ candidates and has no written-question coverage contract. |
| Results and mistakes | `GET /sessions/{id}/result`, `GET /sessions/{id}/review/{question_id}`, `GET /progress`, and `GET /progress/{subject_id}` | Use submitted answers, marks and accepted choices to derive mistakes. Keep a separate activity purpose for quick checks and revision so paper comparisons continue to group actual papers. The current report is paginated, so the planner should query the underlying records with ownership filters. |
| Admin and ownership | `services/auth.py::current_user` and the Admin role dependency used by `routers/admin.py` | Protect lesson draft, review and publication operations with the existing admin check. Use the authenticated student ID for notes, completion, attempts and plans. |

## Science pilot inventory

A local metadata query on 2026-12-18 found the following. Chapter matching counts are candidates from the current index and selection logic.

| Check | Local result | Implementation implication |
| --- | --- | --- |
| Extracted Science textbooks | Two Sinhala-medium books, one per grade | Start with Sinhala material. Show the published lesson language in the English interface. English lesson text is available once a reviewed translation is published. |
| Indexed chapter entries | 21 for Grade 10 and 16 for Grade 11 | The indexed chapter identifiers are numeric. Review titles and boundaries against the actual textbook before displaying them as lesson names. |
| Past-paper MCQs matched and deduplicated by chapter | 40 total. Three Grade 11 chapters and zero Grade 10 chapters have at least five. | Short quick checks use the real reviewed count. Confirm that an item covers the specific lesson and that any question figure is available before linking it. |
| Rubric-backed written questions | Six eligible Science items, with three chapter matches. No indexed chapter has both five MCQs and two rubric-backed written candidates. | Review or author written items and marking points for the pilot. A Part II booklet or Word transcription can supply question wording, but a separately verified rubric is needed for scored subquestions. |

For a pilot, choose three to five reviewed lessons across the two grades as coverage allows, including a diagram-led lesson and a calculation example. Each published lesson needs verified page references, accurate figures and formulas, notes, and reviewed practice links. Start with fewer published lessons if review coverage is smaller. Keep source files and private content local under the existing [data policy](data-policy.md).

The inventory can be reproduced against the local database in a read-only SQLAlchemy session. Resolve the Science subject by slug, call `chapter_bank(db, subject_id)` to count chapters by grade and sum the deduplicated MCQ lists, then select Science questions using `eligibility("essay")`. Use `chapters` and `match_question` to count written candidates in each chapter. Record counts only in tracked documentation.

## Lesson workflow and data contracts

- **Browse** using `/subjects/{slug}/lessons`. Deep-link to an individual lesson at `/subjects/{slug}/lessons/{lesson_id}`. The API returns published lessons grouped by verified grade and chapter. Provide distinguishable empty, loading, and retry states.
- **Read** the explanation, worked examples, Key Theory, and available Short Note views. Store content language and publication state. Display reviewed diagrams with descriptions and authorized page or asset links. Validate references against the intended document and checksum before publication.
- **Save a note** through an idempotent save or remove operation keyed by student and lesson note. Saved Notes opens the lesson and the saved note. An unavailable variant remains unavailable until reviewed content is published.
- **Try a quick check** with up to five MCQs and two written or structured items selected server-side from the lesson's eligible links. Display the available counts before starting. Use a stable attempt ID and resume the same active check on refresh. Return questions and options while active, then expose accepted choices, rubrics, and model answers after submission. Use answer keys for MCQs. Written responses can use rubric-guided self-review if automated grading is unavailable. Record assisted estimates and self-review separately from verified marks.
- **Track learning** with an explicit completion action, plus separate quick-check results. A saved start or answer can show In progress. Completing the reading shows Completed. Assessed missing or incorrect responses can show Needs review alongside the reading status. Opening a lesson, saving a note, or completing the reading adds no mastery evidence. Retry attempts are new records and preserve the earlier result.
- **Publish** with admin-only draft, review and publication actions. The student never receives draft data or a marking key before submitting. Reuse any existing access controls for paid content when available. No billing or payment integration is part of this sequence.

Use typed endpoints under `/lessons` for the catalogue, lesson details, saved notes, and completion. Add a lesson-scoped quick-check start endpoint and use the existing session endpoints for the active attempt and results. Derive student ownership from the account dependency. Use unique keys or conflict-safe writes for saves, completion and attempt creation, and preserve the original record on retry.

## Plan workflow and scheduling assumptions

`/study-plan` opens the signed-in planner, with Today, This Week and Exam Countdown views. Use a typed API under `/study-plan` for settings, schedule refresh, and task actions.

- **Inputs:** Exam date, selected subjects, study weekdays, daily minutes, and IANA time zone. Default to `Asia/Colombo` for the local pilot. Store each study date as a local calendar date and use that time zone to determine the current day and weekday. Validate past exam dates, an empty subject list or weekday selection, and unusable daily capacity. Keep the exam day visible in the countdown and schedule routine preparation up to the preceding day.
- **Deterministic schedule:** With the same plan, local date, learning records and content, return the same tasks in the same order. Use a stable tie-break by subject, lesson order and activity ID. Each task has an estimated duration, reason, status and internal deep link. Fit tasks within that day's remaining minutes. Return work that cannot fit as unscheduled and explain why.
- **Priorities:** Include due mistake review, unfinished lessons in the selected subjects, and a weekly mixed review. Increase emphasis on timed practice and mistakes as the exam approaches. Use attempted questions as evidence for weakness. When no practice evidence exists, use reviewed lesson order and label the topic as unassessed.
- **Rescheduling:** Rebuild only unfinished work when capacity or exam dates change, or a study day passes. Keep completed tasks, historical results and activity links. Use a stable occurrence identity and a transaction when regenerating to avoid duplicate tasks under refresh or concurrent requests.
- **Daily revision:** Schedule wrong and skipped items for the next eligible study day, with successful retries moving to longer configurable intervals, initially three and then seven days. Use the student's submitted result to update the next due date and one current due record per student and question. Bring up the related note and original question where available.
- **Weekly revision:** Use the lessons studied during the student's local week. Prefer a mix of eligible topics and a written item when reviewed content supports it. Show the result and the topics it affects. Move incomplete review work into remaining capacity and update the following week's priorities without changing completed tasks.

## Delivery sequence

| Step | Commit | Verification target |
| --- | --- | --- |
| 1 | `docs(learning): define lesson and study plan workflows` | Verify repository reuse points, pilot coverage, routes and data rules. |
| 2 | `feat(lessons): add the textbook-linked lesson catalogue` | Apply the Alembic revision to a test database and verify chapter links and publication filtering. |
| 3 | `feat(web): add lesson browsing and the lesson reader` | Test subject entry, deep links, empty chapters, figures, citations and Study Desk context on desktop and phone. |
| 4 | `feat(lessons): add key theory and saved short notes` | Check note variants, save/reopen/remove, ownership and source links. |
| 5 | `feat(practice): add lesson MCQs and written quick checks` | Check real availability counts, resumption, accepted choices after submission and exclusion from past-paper comparisons. |
| 6 | `feat(progress): track lesson completion and practice results` | Verify independent reading completion, mistakes and immutable earlier attempts. |
| 7 | `feat(planner): add study preferences and exam dates` | Validate account scope, date, weekdays, time zone and capacity preview. |
| 8 | `feat(planner): generate and rebalance daily study tasks` | Check reproducibility, missed days, short windows, date changes, capacity limits and concurrent retries. |
| 9 | `feat(web): add the today view and exam countdown` | Check task deep links, completion and rescheduling across refresh and sign-in. |
| 10 | `feat(revision): schedule daily reviews from mistakes` | Check due dates, longer intervals after success and deduplication. |
| 11 | `feat(revision): add weekly mixed review and plan updates` | Verify that a short bank stays usable and results alter future priorities. |
| 12 | `feat(admin): add reviewed lesson publishing and the science pilot` | Verify admin role, drafts, reviewed references, genuine pilot availability and the free sample. |
| 13 | `test(learning): verify the complete lesson and revision journey` | Cover the full student journey, mobile and bilingual UI, ownership, failed saves, and timed-paper regressions. Update student and admin documentation. |

Follow the [repository checks](../AGENTS.md#commands) on every commit. Use synthetic or original fixtures and fake providers in automated tests. Run PostgreSQL migration and ownership checks for database changes, and Playwright for changed student or admin flows.


## Publishing the Science pilot

Open **Admin → Lessons**, choose Science, and select a Grade 10 or Grade 11 indexed textbook chapter. Enter a title, summary, lesson language and display order. The content field starts with a lesson schema. Write reviewed explanations in each section's paragraphs, worked examples in `examples`, core definitions or equations in `key_theory`, and note variants in `notes`. Use one-based `pdf_page` numbers. Optional printed page labels are displayed separately. Add a `figure` page reference to a section or example to display its source diagram. Optional `region` coordinates use integers between 0 and 1000 for `left`, `top`, `right` and `bottom`, measured from the top-left of the PDF page.

Link reviewed question-bank IDs in teaching order. Check the original wording, figures, answer keys and written rubric against the official material, then save the draft and confirm publication. Update a published lesson by unpublishing it, editing and reviewing it, and publishing it again. A replaced textbook requires renewed source review. Mark an approved lesson **Feature as a free sample** to badge it in the catalogue. The signed-in product currently has no payment system.

The local Science pilot has four Sinhala lessons. Each lesson has original quick-check questions, worked examples, and short, medium, and detailed notes. The local database stores the lessons and question links. The private source PDFs and the local import file under `data/lesson-review/` stay outside Git.

| Grade | Topic | Printed textbook pages |
| --- | --- | --- |
| 10 | Distance and displacement | 23–24 |
| 10 | Newton’s second law | 85–86 |
| 11 | Mass fraction in mixtures | 39–40 |
| 11 | Mechanical waves | 68, 70 |


## Use Learn Lessons and My Study Plan

1. Sign in and open **Subjects → Learn Lessons** inside a subject. Select Grade 10 or 11, then open a lesson from its chapter group. Use the textbook button under a figure to open the original page.
2. Save an available variant under **Short notes**. Reopen it through **Saved notes** from that subject’s lesson catalogue. **Mark reading complete** records reading progress.
3. Select **Start or resume quick check** when reviewed questions are available. MCQs receive marking-key scores. Written answers have rubric-guided self-review after submission.
4. Open **My Study Plan** from the signed-in header. Set the exam date, subjects, weekdays, daily minutes and time zone. **Today** and **This Week** show scheduled tasks. **Exam countdown** shows reading coverage and scheduled timed papers. **Reschedule** fits unfinished work into the remaining days, with a list of work that could not fit.
5. Open **Daily revision** when a missed MCQ is due. A correct retry increases its interval, and another miss brings it forward. **Weekly revision** mixes questions from recently studied lessons, including a written question when available. Results compare the same MCQ with your previous recorded marks when a prior result exists.

Apply the local schema with the normal Alembic upgrade. The reproducible checks for this workflow are:

- `.\.venv\Scripts\python.exe -m pytest --run-postgres apps/api/tests/test_learning.py apps/api/tests/test_planner.py`
- `npm.cmd --prefix apps/web run test:e2e -- -g "learn lessons|study planner"`

## Chapter guides

After extraction and indexing, run `.\.venv\Scripts\python.exe -m app.ingest.publish_guides` from the root for a transaction that rolls back. Add `--apply` to install locally. Only the six matching editions are covered. The installer checks file hashes and page coverage, corrects chunk chapter labels without replacing chunk IDs or embeddings, and skips matching lesson titles in the same edition, including unpublished drafts. Use Admin for subsequent editorial changes. Other editions need their own page review.

The six original guide files use one line per chapter. Fields are first PDF page, Sinhala topic, English focus, cloze sentence with the answer first inside brackets and three slash-separated distractors, application and exam tip. The next chapter start ends each reading range. Pages include original exercises and any trailing book matter. The guide is a revision aid. Read the in-app Sinhala textbook pages for the full treatment. Check the original explanations and marking points with a subject teacher before commercial release.

The bank starts with one English recall MCQ and one two-mark application prompt per chapter. The four existing Sinhala Science lessons remain separate. The normal five and two caps apply as reviewed banks grow. The planner links to reading blocks of up to five pages, estimating two minutes per page with a five-minute minimum. Checks follow their reading task and weekly misses link back to available notes.
