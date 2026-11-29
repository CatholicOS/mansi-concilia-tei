# Mansi, *Sacrorum Conciliorum Nova et Amplissima Collectio* — TEI XML

Raw OCR transcriptions of Giovanni Domenico Mansi's *Sacrorum Conciliorum Nova et Amplissima Collectio* (reprint of the 1692–1769 edition), encoded as TEI P5 XML. **The text is uncorrected machine output.** This repository exists so that the OCR can be proofread and turned into clean TEI, one volume at a time.

## Contents

| Path | What it is |
|---|---|
| `tei/` | One `*.tei.xml` per source PDF (57 files: 55 volumes/parts plus 2 conspectus indexes) |
| `stats/` | Per-volume OCR statistics (`pages`, `lines`, `chars`, `mean_conf`) |
| `sources.csv` | Index of every TEI file: source PDF name, size, mean OCR confidence, correction status |
| `scripts/` | The pipeline that produced the files (`ocr_all.sh`, `ocr_volume.sh`, `hocr2tei.py`) |
| `logs/ocr.log` | Log of the full OCR run |

Total: 33,383 page images. Mean OCR confidence per volume ranges from **50.9 (vol. 045) to 82.3**. The lowest-confidence volumes (045, 006, 007, 011, 040) need the most work.

## Source

The page images are the PDFs published on [Documenta Catholica Omnia](https://www.documentacatholicaomnia.eu/) (400 dpi bitonal scans, file names like `1692-1769,_Mansi_JD,_Sacrorum_Conciliorum_Nova_Amplissima_Collectio_Vol_053_(Conc_Vat_I_Pars_2_3),_LT.pdf`). The exact PDF name for each TEI file is in `sources.csv` and in the file's `<teiHeader>`. The PDFs themselves (about 3.3 GB) are **not** stored in this repository.

## How the files were made

1. Each PDF page was rendered and OCRed with Tesseract (`-l lat --psm 3`, hOCR output).
2. `scripts/hocr2tei.py` converted the hOCR to TEI P5: `<pb n=…/>` for pages, `<lb/>` for lines, two-column detection, and margin notes split from the main text.
3. Nothing was proofread. The `<respStmt>` in each header says "automated, uncorrected".

To rerun a volume: `scripts/ocr_volume.sh <pdf> <outdir>` (needs `tesseract` with the Latin model, `pdftoppm`/`pdfinfo` and Python 3; the scripts still contain the original author's paths for `hocr2tei.py` and the work directory, so adjust `PY` and `MANSI_WORK` first).

## Correcting a volume

1. Pick a volume, preferably one with status `raw-ocr` in `sources.csv`, and say so (an issue or a branch named `correct/vol_NNN` avoids two people working on the same one).
2. Open the matching PDF alongside the TEI file and compare page by page. `<pb n="…"/>` numbers are the PDF page numbers.
3. Fix the OCR errors in the text. Typical problems: misread long-s and abbreviations, Greek passages read as Latin, column order, and running heads or marginal notes in the wrong place.
4. Keep the file valid TEI P5 and keep `<pb>` elements in order.
5. When a volume is finished, change its `status` in `sources.csv` (`raw-ocr` → `in-progress` → `corrected`) and update the `<respStmt>` in the header.
6. Open a pull request. One volume per pull request keeps reviews manageable.

## Known limits

- Tesseract has no dedicated model for these early-modern typefaces. Expect errors in abbreviations, ligatures, Greek, and footnote markers.
- Multi-part volumes carry a part suffix (`vol_017_p1`, `vol_017_p2`, …).
- Page and line structure comes from the OCR layout analysis and may be wrong on pages with unusual layout.
