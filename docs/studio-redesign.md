# Studio, My Study Plan and Progress

Studio uses the lesson language for study content and the account language for controls. The workspace includes Audio Overview, Slide Deck, Flashcards, Quiz, Short Note and Mind Map. Source buttons open the indexed textbook page, and the concept map can also jump to the corresponding section of the lesson.

## Text quality and materials

- The textbook reader removes identifiable OCR remnants at display time. It keeps legitimate book titles, formula labels, images, and original PDF links.
- Studio draws its material from editorial notes and sufficiently readable textbook passages. It filters duplicate, generic and wrong-language material. If a chapter has no suitable material, its original textbook stays available.
- The Grade 10 Sinhala chapters *අතීතයෙන් කතාවක්* and *සාහිත්‍ය නිර්මාණ විචාරය* have original Sinhala explanations, recall prompts and six authored self-check questions between them. The corrupt transcription on literature PDF page 224 opens through the original page link.
- Audio uses a matching browser voice when installed, with a transcript available on every device. Playback position, bookmarks, flashcard reviews and annotations use the existing account storage.
- Quiz shows published questions that match the lesson language, authored checks, or source-linked recall prompts. Only a timed assessment creates an exam result. The local draft generation command now requests the lesson language for new question drafts.

## Study dashboards

My Study Plan shows the weekly calendar, daily targets, activity cards, revision and study preferences. Progress shows reading coverage, quick checks, answer accuracy, time, and paper comparisons. The charts show actual attempt data and offer a text view of their values.

Run `npm --prefix apps/web test`, `npm --prefix apps/web run test:e2e`, and `python -m pytest --run-postgres` from the repository root. The browser suite covers Studio tools, annotation persistence, Sinhala questions, lesson sources, plan completion and progress filters. Browser speech playback depends on the voice packages installed on the device.

The local catalogue audit found usable Studio concepts in all 233 published lessons across the six subjects. The two Sinhala chapter packs were authored for this redesign. The other lessons use the filtered textbook and editorial material available to each chapter.
