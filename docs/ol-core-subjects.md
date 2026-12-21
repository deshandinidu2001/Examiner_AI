# O/L core subject sources

The local catalogue imports Buddhism, English Language, History, Mathematics, Science, and Sinhala Language and Literature. The exam year is the leading year printed on the paper. For example, 2025(2026) is listed under 2025. The local source set covers exam years 2021–2025 and includes Grade 10 and 11 books. English Language uses the English pupil's books. The other PDFs use Sinhala.

## Local catalogue setup

Run these commands at the repository root after starting Compose.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.ingest.ol_catalogue data/ol-sources/import.json
.\.venv\Scripts\python.exe -m app.ingest.ol_catalogue data/ol-sources/import.json --extract
```

With no manifest argument, the command registers the six subjects only. The private manifest is a JSON list with a subject slug, a kind, a path under data/ol-sources, and either a grade or a year. The kinds are paper, scheme, and textbook. Confirm the cover, grade, subject, medium, and exam year before including a source. Several site filenames use the sitting year or an older label. The local downloads.json contains the source page and download URL for each file. Keep PDFs, manifests containing private paths, and the database outside Git.

The importer reuses the existing local document for a matching subject/year/kind, or a matching textbook grade. It ignores documents marked for review. For this installation the source audit confirmed that the old Science 2023 records duplicated the Science 2022 files. The original rows and files were preserved, the wrongly labelled entries were held for review, and verified Science 2023 sources were registered separately.

## Library and practice

Registered paper and textbook PDFs appear in the subject Library while OCR runs. Study Desk retrieval requires indexed textbook text. Learn Lessons requires chapter metadata and reviewed publication. Marking schemes follow the existing authenticated review rules. Downloaded source PDFs do not create exam sessions or grading keys.

O/L Mathematics and English papers include structured exercises. The Sinhala paper can include a third written section. Review the printed paper sections, optional questions, timings, marking scheme and rubric before publishing practice for a new subject or year. Use the Library link from Paper Practice to read originals while exercise setup is pending.

## Sources

- [Past Papers Wiki O/L papers and schemes](https://pastpapers.wiki/o-l-past-papers-and-answers-in-sinhala-tamil-and-english-medium/)
- [Grade 10 textbooks](https://pastpapers.wiki/grade-10-textbooks-school-textbooks-free-download/)
- [Grade 11 textbooks](https://pastpapers.wiki/grade-11-textbooks-school-textbooks-free-download/)
