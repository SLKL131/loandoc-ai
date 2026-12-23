# LoanDoc AI

**Shan Li · Document verification for synthetic auto loan applications**

What should a reviewer do when an insurance certificate disagrees with the loan agreement? This Python prototype reads a pre-grouped packet, compares its fields and shows the reviewer what needs attention. It also tests whether a local language model improves on a fixed dealer request.

**[48-second results walkthrough](LoanDoc_Review.mp4?raw=true)** · [Download interactive replay](LoanDoc_Review.html?raw=true) · [Original OCR demo](LoanDoc_AI_Demo.mp4?raw=true) · [Original sample report](LoanDoc_Layout_Test.html?raw=true)

The walkthrough and replay show recorded examples. Open downloaded HTML files locally. The live application runs in a terminal. No email is sent and no lending decision is made.

## Findings

**Scan quality changed the review workload.** In a [paired study and replication](EVALUATION.md), the rules identified 58/80 VIN conflicts, with no false conflict flags in 80 controls. All 40 blurred packets required manual review. The report also covers a local SmolVLM pilot and a separate synthetic price-edit screen. The videos above show earlier experiments.

**The parser improved on unfamiliar layouts.** On 60 synthetic pages reserved for testing, denoising and broader field labels raised exact field matches from 172/240 to 233/240. Even so, five of ten planted VIN discrepancies still required a person to investigate.

**Templates won the routine follow-up comparison.** The template covered exactly the requested topics in six of six cases. Qwen3 did so in four of six. The validator blocked both overbroad drafts. Start with a template for these narrow requests.

## Try it locally

Use Python 3.12 in a virtual environment. On Windows, create it with `py -3.12 -m venv .venv` and use `.venv\Scripts\python.exe` in place of python below. On Linux or macOS, create it with `python3.12 -m venv .venv` and activate it with `source .venv/bin/activate`.

```shell
python -m pip install -r requirements.txt
python -m unittest -v
python run.py --packet 1
```

The agreement and bill of sale end in **4526**, the certificate in **4596**. Compare the draft with the source lines. Type **approve** to retain it in memory or press Enter to discard it. Try packet 2 to see a match skip inference. For changing requirements use `python run.py --followup --interactive`.

The launcher downloads [llama.cpp b7600](https://github.com/ggml-org/llama.cpp/releases/tag/b7600) and [Qwen3-0.6B Q4_K_M](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF) on first use, about 420 MB on Linux. It checks pinned SHA-256 digests and starts a loopback-only CPU server on a free port. No API key is required. Subsequent runs can use the cached assets offline. Linux x64 was tested. Windows x64 and Apple silicon presets are unverified. An existing local tool-capable server on port 11434 can be used via `python review_graph.py --local-model YOUR_ALIAS`.

## How decisions are made

```mermaid
flowchart TD
    A[Pre-grouped synthetic scans] --> B[Tesseract and field extraction]
    B --> C{Rule checks}
    C -->|Consistent| D[Match]
    C -->|Uncertain or ambiguous| E[Manual review]
    C -->|Isolated insurance VIN ending| F[Local Qwen3 tool call]
    F --> G{Both endings and question valid?}
    G -->|No| E
    G -->|Yes| H[LangGraph pauses for a reviewer]
    H --> I[Keep or discard draft]
```

- [VIN review](review_graph.py) checks document types, file IDs, applicant, price, policy presence and VIN agreement. Only the two VIN endings go to Qwen. Python verifies them and supplies the factual sentences. An invalid tool call or outage withholds the draft.
- [Follow-up study](followup.py) is a separate experiment. It recomputes pending items from successive snapshots, including missing forms, a disputed sale price and a missing policy number. It passes only topic names to the model. Wrong file IDs, duplicate documents or conflicting VINs prevent this type of request.
- The reviewer checkpoint is in memory. Evaluation runs simulate decisions. The question filter checks wording and required topics. It cannot establish semantic accuracy.

## Evaluation

### 1. Layout generalization

The generator creates 80 applications, each with a loan agreement, bill of sale and insurance certificate. Nine layouts were used in development and three reserved for testing. Each split includes clean, rotated, blurred and noisy pages. The two paths share the same source pages. The revised path applies a median filter and normalizes additional labels and punctuation.

| Test on 20 held-out applications | Original parser with VIN cleanup | Revised parser |
| --- | ---: | ---: |
| Exact field matches | 172/240 (71.7%) | 233/240 (97.1%) |
| Correct document types | 60/60 | 60/60 |
| Automatic VIN flags on planted conflicts | 0/10 | 5/10 |
| False flags on matching records | 0/10 | 0/10 |
| Applications sent for manual review | 20/20 | 6/20 |
| Median OCR time per page on test machine | 341 ms | 356 ms |

A positive prediction means the rules identified an isolated VIN conflict suitable for drafting. Manual review counts as no automatic flag. Revised precision was 5/5, recall 5/10 and F1 0.667. Five conflicts and one matching application went to review. The baseline made no positive predictions, so its precision is undefined. Field accuracy alone hides this distinction.

[Development records](evidence/development.json) · [Held-out records and errors](evidence/holdout.json) · [Generator and scoring](layout_benchmark.py)

The layouts are disjoint but the generator, fields and some names are shared. The split is small and synthetic. Variations in fonts, hardware or OCR versions may change results. Timings exclude PDF generation and reflect concurrent workers on one machine.

### 2. Dealer follow-up

In the first sequence the agreement arrives, then the bill of sale, then the insurance certificate. The request shrinks from two missing forms to one and then stops. Six snapshots require a request, one is complete and two are ambiguous. The fixed template and the model are evaluated against the same topic list.

| Method | Passed topic checks | Blocked |
| --- | ---: | ---: |
| Fixed template | 6/6 | 0 |
| Local Qwen3 | 4/6 | 2 |

In B1 the model asked for a price and policy number alongside the missing agreement. In C1 it added an unrelated policy question. Neither reached the approval step. An earlier prompt copied example topics into unrelated requests. The prompt was refined on these cases, so this comparison is exploratory.

[Example-guided prompt trial](evidence/prompt_trial.json) · [Final tool calls, timings and decisions](evidence/followup.json)

### 3. VIN workflow regression suite

All 20 expected routes were reproduced on saved records and after regenerating the original scans. Seven model calls preserved both endings, nine matches skipped the model and four exceptions went to review. The seven questions had identical wording. The suite uses the original parser on 12 applications, two replacement scans and six structured variations. These are separate from the 240-page study.

[Saved records run](evidence/saved_results.json) · [Fresh OCR run](evidence/fresh_results.json) · [Original cleanup experiment](OCR_BASELINE.md)

### A second test isolates a parser limitation

The original [layout report](LoanDoc_Layout_Test.html?raw=true) compares two replacement insurance certificates ending in **4586**. With the short VIN label the baseline caught the conflict. With “Vehicle identification number” it missed a value that OCR had read correctly. The revised parser recognizes the long label. Both examples are separate from packet 1 in the original video.

## Reproduce the experiments

| Command | Output |
| --- | --- |
| `python -m unittest -v` | 31 offline tests including scripted model failures and rescoring the archived OCR records |
| `python summarize.py` | Rescore the archived paired, price and vision trials |
| `python paired.py` | Generate paired stress tests and replication under demo/ |
| `python run.py --evaluate` | Live VIN workflow using saved OCR data |
| `python run.py --followup` | Template and live model comparison in demo/followup.json |
| `python run.py --fresh` | Regenerate original scans, run OCR and repeat the live VIN suite |
| `python layout_benchmark.py development` | Generate and score 180 development pages |
| `python layout_benchmark.py holdout` | Generate and score 60 held-out pages |
| `python run_demo.py --open` | Original template-only HTML report and replacement certificates |
| `python extract.py demo/packet01_scan1.pdf demo/packet01_scan2.pdf demo/renamed.pdf` | Run the revised parser on the long-label example after generating the report |

Fresh scans require Tesseract with English data on PATH or in the usual Windows folder. Recorded runs used Tesseract 5.5.0. The evidence directory contains the original measurements and is separate from new output. Use `python replay.py` to rebuild the offline viewer from archived results.

## Scope

Independent, AI-assisted portfolio project. Use fictional data only. The software assumes pre-grouped, single-page forms. It does not authenticate documents, detect fraud, segment mixed application bundles or establish accuracy on real loans. The VIN drafting model is text-only. The optional vision study runs separately. Reviewers must inspect the original records.
