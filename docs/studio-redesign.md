# Studio, My Study Plan and Progress

Studio uses the lesson language for study content and the account language for controls. The workspace includes Audio Overview, Slide Deck, Flashcards, Quiz, Short Note and Mind Map. Source buttons open the indexed textbook page, and the concept map can also jump to the corresponding section of the lesson.

## Text quality and materials

- Scanned chapters use Original layout by default. The reader fits the complete authenticated source page across the reading column and offers the textbook viewer for zooming in. Selectable text keeps the detected passages and figures, with a source link on each page for checking OCR.
- The Grade 10 Sinhala alphabet and C.W.W. Kannangara chapters have source-checked section titles and original study materials. The alphabet chapter's selectable view restores the missing arrow diagram, alphabet table, and short and long vowel strips. It also corrects the misread vowel count on PDF page 17.
- Flashcards ask about defined terms or named chapter concepts and keep the supporting textbook page available. Mind Map groups concepts under meaningful headings. Material with no reliable concept name remains available through the original reader and any applicable notes.
- Studio draws its material from editorial notes and sufficiently readable textbook passages. It filters duplicate, generic and wrong-language material. If a chapter has no suitable material, its original textbook stays available.
- The Grade 10 Sinhala chapters *අතීතයෙන් කතාවක්* and *සාහිත්‍ය නිර්මාණ විචාරය* have original Sinhala explanations, recall prompts and six authored self-check questions between them. The corrupt transcription on literature PDF page 224 opens through the original page link.
- Audio uses a matching browser voice when installed, with a transcript available on every device. Playback position, bookmarks, flashcard reviews and annotations use the existing account storage.
- Quiz shows published questions that match the lesson language, authored checks, or source-linked recall prompts. Only a timed assessment creates an exam result. The local draft generation command now requests the lesson language for new question drafts.

## Study dashboards

My Study Plan shows the weekly calendar, daily targets, activity cards, revision and study preferences. Progress shows reading coverage, quick checks, answer accuracy, time, and paper comparisons. The charts show actual attempt data and offer a text view of their values.

Learn Lessons, the chapter reader, Library, Progress, and My Study Plan follow the same page gutters. On smaller screens the reading and dashboard panels stack. In the PDF dialog, scroll with the mouse wheel, trackpad, or touch. The page counter follows your position. Use Fit width to enlarge the document, or enter a page number to jump to it.

Run `npm --prefix apps/web test`, `npm --prefix apps/web run test:e2e`, and `python -m pytest --run-postgres` from the repository root. The browser suite covers Studio tools, annotation persistence, Sinhala questions, lesson sources, plan completion and progress filters. Browser speech playback depends on the voice packages installed on the device.

Four Sinhala chapter packs have authored Studio content. Other lessons use filtered textbook and editorial material from the chapter. The catalogue can have fewer flashcards or map branches where the chapter's extraction does not supply clear concepts.

The local audit checked 233 published lessons and found source-backed flashcards and map branches in 199. The chapter reader remains available for the other 34. Live browser checks covered the full alphabet page and its figures at desktop width, all six Studio tools, a map-to-reader jump, and the Kannangara flashcard at 360 px.
