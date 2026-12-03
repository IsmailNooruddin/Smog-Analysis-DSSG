# Final submission: manuscript, poster and venue strategy

Trans-Boundary Smog Prediction: Crop Fires and Climate Traps across Punjab (Pakistan and India).
Munir Tariq (10067), Ismail Nooruddin (09958), Bilal Ayub (09716).

| File | What it is |
|---|---|
| `Final_Manuscript.pdf` / `.docx` | The final paper in IEEE two-column format. It has 8 pages, including 39 references. It has 8 tables and 10 vector figures, 3 of which are diagrams. |
| `Supplement.pdf` / `.docx` | Tables S1–S10, 4 pages. They hold the full confidence intervals, all drift tests, the data checks and the source page of every venue fact. |
| `Poster_A1.pdf` | The print file: A1 landscape (841 × 594 mm), 2.6 MB, all fonts embedded. The map is 400 DPI, and everything else is vector. |
| `Poster_A1.pptx` | The editable poster, in the style of the team's PFEC poster. The text, pipeline diagram, icons, 4 confusion matrices and 5 charts are PowerPoint objects. Only the map is an image. |

## Where each requirement is covered

| Requirement | Marks | Where |
|---|---|---|
| Final manuscript, Sections I–VII | 2.0 | `Final_Manuscript.pdf`, pages 1–7 |
| Academic poster | 2.5 | `Poster_A1.pdf` |
| Target publication strategy | 0.5 | Section VIII of the manuscript, pages 7–8, and Supplement Table S10 |

| Poster rule | Result |
|---|---|
| A1 PDF under 10 MB | 841 × 594 mm (landscape), 2.6 MB |
| At least 300 DPI | The only image is the map, at 400 DPI. The gradient bars are vector. |
| Title about 85 pt, headings about 36 pt | 85 pt and 36 pt |
| Body text at least 24 pt | 24 pt or more. Chart, table, map and diagram text is 20 pt or more. |
| Problem → data → modeling and fairness → policy | Left column: Problem Statement, Primary Datasets, Data Pipeline. Centre: map and spike days, then Modeling. Right: Fairness Audit, Challenges & Limitations, Key Policy Takeaways. |
| Confusion matrices, ROC and fairness trade-off curves | Modeling has the ROC curves, cost curve and 4 confusion matrices. Fairness Audit has the tier rates and the trade-off curve. The charts have labelled axes. |

## Build steps

Run these from the repository root, not from this folder. The scripts need the raw fire files, the saved models and
`docs/tables/`. Nothing is trained again.

```
python -m pip install -r requirements.txt
python -m pip install docx2pdf pymupdf pywin32      # PDF export, Windows with Word and PowerPoint
npm install
python docs/manuscript/make_figures_m6.py           # figures, map and m6_* tables
python docs/manuscript/build_manuscript_m6.py       # text of the paper and the supplement
node docs/manuscript/render_docx.js 6               # Final_Manuscript.docx
node docs/manuscript/render_docx.js 6s              # Supplement.docx
python docs/manuscript/export_pdf_m6.py             # both PDFs, with page and image checks
python docs/poster/build_poster.py                  # Poster_A1.pptx
python docs/poster/export_poster.py                 # Poster_A1.pdf, with the poster checks
python docs/manuscript/check_numbers_m6.py          # every decimal number against the tables
```

**After editing a file by hand**, run only its export script. The build and render scripts overwrite hand edits.
- **Poster:** edit `Poster_A1.pptx`, save and close it, then run `python docs/poster/export_poster.py`.
- **Paper or supplement:** edit the `.docx`, save and close it, then run `python docs/manuscript/export_pdf_m6.py`.

Use these scripts instead of "Save as PDF". In our exports, Word and PowerPoint reduced the map to 200 DPI. The
scripts put the full-resolution map back.

## Checks

- **Numbers:** `check_numbers_m6.py` compares 1,431 decimal numbers with `docs/tables/` and the parameter files. They
  are in the paper, supplement, figures and poster. All match. Whole numbers, dates and venue facts are outside this check.
- **Scores:** the saved models give the same counts, ROC-AUC, PR-AUC and costs as `m5_three_way_counts.csv`. The
  figure script stops if they differ.
- **Figures:** the figure script stops if text overlaps, a legend covers data, or text leaves its box. Text must be at
  least 7 pt, except for subscripts. The data colours passed a colour-blindness check. Amber has low contrast on
  white, so amber series also have their own marker shape and a label.
- **Repeat run:** a second full run gave byte-identical figures, tables and text data (27 files).

## Before you submit

- **AI use:** check the course rules. COMPASS (2026 call) and EDS both require authors to disclose AI use. The paper
  does not have this statement yet, and the authors must write it.
- **COMPASS 2027:** its dates were not on the official pages on 30 November 2026. The paper gives the 2026 dates and
  labels them. Check https://compass.acm.org/ again before you submit.
- **Length for COMPASS:** Sections I–VII have about 3,300 words, without tables and captions. The 2026 call warned of
  desk rejection for papers under 4,000 words.
- **Logo:** the poster has no logo, as the team chose. There is space to the right of the title.
