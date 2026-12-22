# LoanDoc AI

**Shan Li · Auto loan document verification with Python and Tesseract OCR**

A loan agreement and a bill of sale list a vehicle identification number (VIN) ending in **4526**. The insurance certificate says **4596**. LoanDoc shows the reviewer all three scans, highlights the differing digit and prepares a clarification request.

[![LoanDoc AI demo — three documents, one digit off](preview.png)](LoanDoc_AI_Demo.mp4?raw=true)

**[Watch or download the 90-second demo](LoanDoc_AI_Demo.mp4?raw=true)** · **[Download the sample report](LoanDoc_Layout_Test.html?raw=true)**

The video animates a review workflow using actual OCR results. The runnable software is a Python command-line tool that creates a local HTML report. Open the downloaded report in a browser to inspect the scans without installing Python.

## What can go wrong?

A space introduced by OCR can make two identical VINs look different. Removing whitespace fixed three field errors and eliminated one false alert in a small synthetic benchmark. The program retains the original OCR text for comparison.

| Measure | Raw OCR | After VIN whitespace removal |
| --- | ---: | ---: |
| Fields matching the generator labels exactly | 141 / 144 | 144 / 144 |
| Deliberate VIN mismatches detected | 4 / 4 | 4 / 4 |
| False alerts on matching packets | 1 / 8 | 0 / 8 |

These are **same-set results**. The correction followed inspection of the original errors. The 12 packets use 36 single-page PDFs, three templates and four rendering resolutions. This experiment does not establish accuracy on real loan documents.

### A second test isolates a parser limitation

Two new insurance scans use the same rearranged layout and vehicle number. Only the field label changes.

| Label on certificate | OCR text | Parser result |
| --- | --- | --- |
| VIN | Includes the number ending in 4586 | Flags the discrepancy with 4526 |
| Vehicle identification number | Includes the same number | Reports a missing VIN and withholds the draft |

In the second case the label matcher missed text that Tesseract read correctly. The [sample report](LoanDoc_Layout_Test.html?raw=true) places the source image, raw text and parsed fields side by side.

## Run locally

Use Python 3.12. From the project directory, install the dependencies and reproduce the saved evaluation.

```shell
python -m pip install -r requirements.txt
python -m unittest -v
python review.py
```

For a fresh run, install [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) with English language data. Make the executable available on PATH. On Windows, the program also checks the default Tesseract-OCR folder under Program Files.

```shell
python run_demo.py --open
```

This generates the test PDFs and opens the layout comparison. To run the exact packet from the video, use the three generated files below. You can also substitute three trusted, one-page synthetic PDFs.

```shell
python run_demo.py --open demo/packet01_scan1.pdf demo/packet01_scan2.pdf demo/packet01_scan3.pdf
```

To generate all 36 scans and rerun the benchmark, use the following commands. OCR results can vary across versions. The reference run used Tesseract 5.5.0.

```shell
python pipeline.py
python review.py --fresh
```

## Implementation

- [pipeline.py](pipeline.py) generates synthetic documents, renders pages with PyMuPDF, runs Tesseract and maps labelled text into fields. It compares file numbers, applicants, prices and VINs across a pre-grouped packet.
- [review.py](review.py) removes whitespace from VINs on a copy of the input, scores the result and prepares a template for a specific disagreement.
- [run_demo.py](run_demo.py) builds the local comparison report. [new_cases.py](new_cases.py) generates the two additional certificates.
- [benchmark.json](benchmark.json) contains the reference OCR output. [test_loandoc.py](test_loandoc.py) checks the benchmark, missing values, duplicate documents and draft behaviour.

## Scope and privacy

Use fictional data only. Reports embed the original pages and extracted values. Generated files stay in the local `demo/` directory. The review checkbox reveals a precomputed template. It does not record approval, send messages or make lending decisions.

This independent, AI-assisted prototype uses OCR and deterministic rules. It does not use an LLM, authenticate documents or establish that a vehicle identifier is genuine. Tesseract scores are uncalibrated. The next evaluation should use a separate set of varied layouts, labels and image quality levels.
