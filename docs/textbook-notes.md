# Textbook notes reader

## Local source inventory

Run `python -m app.ingest.chapter_audit` with the local API environment. Add `--layout` to inspect candidate images and PDF drawing clusters directly. The command prints counts only. Source PDFs, extracted text, and image crops stay outside Git.

| Subject | Grade 10 lessons | Grade 11 lessons | Unique chapter pages |
| --- | ---: | ---: | ---: |
| Buddhism | 23 | 23 | 304 |
| English | 14 | 10 | 276 |
| History | 10 | 8 | 296 |
| Mathematics | 32 | 25 | 771 |
| Science | 22 | 17 | 851 |
| Sinhala | 23 | 26 | 450 |

The local baseline has 12 textbooks, 233 published lessons, and 2,948 distinct chapter pages. Four reviewed Science lessons have editorial content without a chapter range. Two chapter pages have no extracted text. The indexed page text for 2,677 pages came from OCR. The existing reader keeps a single image per section, so its figure counts describe the old reader rather than the number of figures in the books.

The reader uses the local edition checksum and published chapter ranges. Retain the original PDF links for diagrams, equations, complex tables, and OCR that needs review. A PDF drawing cluster is a layout candidate. It can also be a frame or a decoration.

## Build and publish

Run `python -m app.ingest.chapter_reader` for a dry run or add `--apply` to update the private database. Repeat `--subject <slug>` to limit the run. The command publishes against the existing lesson IDs and keeps their editorial notes, checks, and progress.

Native text and assets use their bounding boxes to maintain page reading order. The indexed OCR supplies the text for scans or legacy fonts. On those pages, detected illustrations follow the text in their source order. Ruled native tables can expose selectable cells. Scanned or merged tables use original image crops. Pages with missing or low-confidence text keep their direct PDF reference.

## Verify coverage and navigation

`python -m app.ingest.chapter_audit --require-reader` checks that the generated reader has every page in each published chapter range. The local run covered 2,948 pages in 229 chapter readers. The other four published lessons use their reviewed editorial content. The automatic pass detected 4,226 illustration candidates and 675 table candidates. These are extraction counts. A candidate can include diagram labels, a decorative border, or an adjacent element. Use the original page link for manual review of figures and scanned text.

The browser regression for the textbook notes opens a chapter on a narrow phone, jumps to another section, loads an illustration and table, opens the original PDF, and switches chapters within the grade. Run it with `npm --prefix apps/web run test:e2e -- -g "textbook notes link"`.
