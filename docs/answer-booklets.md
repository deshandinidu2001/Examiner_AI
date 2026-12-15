# Part II answer booklets

Choose **Timed practice → Essay → Past paper**, select a subject and year, then start. **Full paper** also includes the keyed MCQs. Both parts share the total timer. Start a new session to use the booklet on a previously saved per-question exam.

- Use the question numbers to open the relevant PDF pages. Follow the printed instructions for compulsory and optional questions. **Insert number** starts an answer at the end of the booklet. You can also type subpart numbers.
- Use the toolbar for bold text, tables, drawings and undo. Click in a table to add rows and columns. For History, choose a map, type a label and tap the map to place it. Leave the label empty for freehand drawing. Insert the finished drawing before time expires.
- **Upload handwritten paper** accepts a PDF or multiple JPEG and PNG images. Number your answers clearly. The browser converts the pages to images and appends them in selection order. Check legibility before submitting. Each import allows up to 24 pages and 40 MB of source files. The complete saved booklet allows 28 images and about 8 MB of serialized content. Avoid including names, exam identifiers or other private details.
- The editor saves after a short pause, periodically while typing and before submitting or returning to MCQs. Wait for **Saved** before refreshing. The server enforces the deadline.
- After submission use **Your answers** and **Marking scheme** for manual comparison. **Review with Gemini** sends the answers, including page images, along with the matching paper and scheme to the selected Gemini model. It requires a server-side `GEMINI_API_KEY`. Scores use raw marks for reviewed parts only, plus MCQ marks in full mode. These are practice estimates. Check the linked PDF pages for errors, especially for handwriting, optional parts and maps.

## Implementation

Apply Alembic revision 0011. A matched essay paper uses `booklet: true` when starting a session. The client reads and writes `/sessions/{id}/booklet` with the student's bearer token. The scheme and review endpoints require a submitted or expired session. Review verifies document type, subject, year and file checksum, and checks returned page numbers, question ranges, duplicates and mark bounds. A saved review is reused. The checks cannot establish that a model read the handwriting correctly.

The six audited local papers have question page references in the private essay corrections. The two History map inserts follow the configured question pages. A matched paper without a layout can still be paged manually. Per-question generated and topic exercises continue to use the rubric workflow.
