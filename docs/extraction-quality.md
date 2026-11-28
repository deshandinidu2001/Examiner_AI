# Page extraction quality

Extraction profile `v2 | tesseract v5.5.3.20260724 | sin+eng | 220 dpi`.

Scores range from 0 to 1 and summarize supported characters, text volume, and Tesseract word confidence for OCR output. Character accuracy requires labelled pages.
Initial OCR scores below 0.45 use adaptive thresholding. The result with the higher score is retained.
Pages below 0.55 are listed using 1-based PDF page numbers.

| Document | Pages | Embedded | OCR | Mean score | Low-quality pages | Missing pages |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| <code>History/2023/2023_answer.pdf</code> | 13 | 0 | 13 | 0.747 | 1–2 | — |
| <code>History/2023/2023_paper.pdf</code> | 10 | 0 | 10 | 0.750 | 10 | — |
| <code>History/2024/2024_answer.pdf</code> | 24 | 0 | 24 | 0.738 | 10, 12–13 | — |
| <code>History/2024/2024_paper.pdf</code> | 10 | 0 | 10 | 0.731 | 8, 10 | — |
| <code>History/2025/2025_answer.pdf</code> | 21 | 0 | 21 | 0.752 | 5, 8, 20 | — |
| <code>History/2025/2025_paper.pdf</code> | 11 | 0 | 11 | 0.747 | 8–9 | — |
| <code>History/Text Book/Grade 10 History Sinhala Medium.pdf</code> | 148 | 0 | 148 | 0.856 | 8, 18–19, 36, 40, 53, 62, 72, 87, 97 | — |
| <code>History/Text Book/Grade 11 History Sinhala Medium.pdf</code> | 168 | 1 | 167 | 0.904 | 10, 83, 85, 109 | — |
| <code>Science/2020/2020_answer.pdf</code> | 36 | 0 | 36 | 0.820 | 13 | — |
| <code>Science/2020/2020_paper.pdf</code> | 12 | 0 | 12 | 0.783 | — | — |
| <code>Science/2021/2021_answer.pdf</code> | 21 | 0 | 21 | 0.719 | 6–7 | — |
| <code>Science/2021/2021_paper.pdf</code> | 12 | 0 | 12 | 0.763 | — | — |
| <code>Science/2022/2022_answer.pdf</code> | 20 | 0 | 20 | 0.707 | 6 | — |
| <code>Science/2022/2022_paper.pdf</code> | 12 | 0 | 12 | 0.757 | 6 | — |
| <code>Science/2023/2023_answer.pdf</code> | 20 | 0 | 20 | 0.707 | 6 | — |
| <code>Science/2023/2023_paper.pdf</code> | 12 | 0 | 12 | 0.757 | 6 | — |
| <code>Science/2024/2024_answer.pdf</code> | 28 | 0 | 28 | 0.728 | 1, 7–8 | — |
| <code>Science/2024/2024_paper.pdf</code> | 13 | 0 | 13 | 0.729 | 13 | — |
| <code>Science/2025/2025_answer.pdf</code> | 29 | 0 | 29 | 0.727 | 11–12 | — |
| <code>Science/2025/2025_paper.pdf</code> | 14 | 0 | 14 | 0.777 | — | — |
| <code>Science/Text Book/Grade 10 Science Sinhala Medium.pdf</code> | 424 | 0 | 424 | 0.872 | — | — |
| <code>Science/Text Book/Grade 11 Science Sinhala Medium.pdf</code> | 451 | 0 | 451 | 0.872 | 10, 90, 233 | — |

Processed 1,509 pages across 22 files. 43 pages fell below the quality threshold.
