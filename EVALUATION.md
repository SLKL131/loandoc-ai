# When should a loan file go to a reviewer?

A correct field count does not tell us how many applications can move forward. On the [original holdout](evidence/holdout.json), 233 of 240 fields matched, but the system recognized only 5 of 10 planted VIN conflicts automatically. In that generator, the application index determined both discrepancy status and image distortion. Matching and conflicting insurance certificates never shared a scan condition.

## 1. Matched VIN experiment

[Generator](paired.py) · [First set](evidence/paired.json) · [Replication](evidence/replication.json)

For each of 20 new fictional applications, render all three pages under the same condition. Keep the agreement and bill fixed within each pair. Change only the last digit of the insurance VIN in one copy. Repeat under all four conditions, using the same noise seed within each pair. Each set uses 10 distinct applications. These are repeated observations on familiar layouts, not 160 independent borrowers or a new layout holdout.

| Scan condition | Conflicts flagged / 20 | Conflicts to review | Controls matched / 20 | Controls to review |
| --- | ---: | ---: | ---: | ---: |
| Clean | 20 | 0 | 20 | 0 |
| Tilted 1.8° | 18 | 2 | 18 | 2 |
| Gaussian blur, radius 1.6 | 0 | 20 | 0 | 20 |
| Speckle noise | 20 | 0 | 20 | 0 |
| **Total** | **58** | **22** | **58** | **22** |

The rule checker flagged 28/40 conflicts in the first set and 30/40 in the replication. No match was flagged as a conflict and no conflict was cleared as a match. Manual review was required for 44/160 packets (27.5%). A flag means eligibility for a draft, before any model call. These are not email or loan decisions. The original and paired studies use different inputs, so the rates cannot establish a before/after gain.

**Implication:** Prioritize scan quality checks and recapture for blurry certificates. Validate on more layouts and genuine, appropriately authorized records before estimating workload in practice.

## 2. Synthetic price edits

A separate screen compares the extracted price on the agreement with a bill of sale. The generator pastes a replacement price of $39,999.00 over the original raster before scan distortion. Each trial also includes an untouched bill. A difference is a review signal, not proof of tampering. Identical edits to both forms could go unnoticed.

| Data | Rule | Edits flagged / 40 | False flags / 40 unchanged |
| --- | --- | ---: | ---: |
| First set | Exact strings | 40 | 2 |
| First set | Normalize decimal spacing | 40 | 0 |
| Replication | Exact strings | 40 | 0 |
| Replication | Normalize decimal spacing | 40 | 0 |

In two tilted controls OCR inserted a space before the decimal point. The revised screen accepts only a narrow dollar format, removes horizontal space before the decimal point and returns `unreadable` for malformed or missing values. No trial was unreadable. The rule was developed on set one. Set two did not reproduce the spacing error. The screen is experimental and separate from the original VIN workflow.

## 3. Vision model pilot

[Model trial](vision_trial.py) · [48-token outputs](evidence/vision.json) · [128-token outputs](evidence/vision_long.json)

Use the first two IDs from set one, four conditions and both VIN states. Each system receives the same 16 synthetic insurance pages. The OCR pipeline uses its existing filters and field parser. SmolVLM-500M-Instruct Q8_0 receives the full page and a request for the VIN alone. Results compare two pipelines with different preprocessing. No fine-tuning or cropping was used.

The OCR parser returned 12/16 exact VINs. The model never returned only the correct VIN at either output limit (0/16 after removing whitespace). Because short outputs could truncate a VIN, we repeated with 128 tokens. Searching the response for a single distinct 17-character uppercase alphanumeric candidate recovered 2/16 correct VINs at 128 tokens versus 0/16 at 48. The longer run is a diagnostic on the same pages. Retain OCR for this prototype. This small test cannot rank vision models in general.

## Reproduction

Use the [project setup](README.md#try-it-locally). Run `python summarize.py` to rescore saved results. Run `python paired.py` to regenerate the paired studies under `demo/` with Tesseract 5.5.0 and English data. Archived evidence stays unchanged.

For the optional local vision test, use llama.cpp b7600 and the Q8_0 model and matching Q8_0 projector from [ggml-org](https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF/tree/72e986006ef53e37cdd3f6d4241c90b0f01df376). Start the server in the directory containing those files. Then run the two trials from the project root in a second terminal.

```sh
llama-server -m SmolVLM-500M-Instruct-Q8_0.gguf --mmproj mmproj-SmolVLM-500M-Instruct-Q8_0.gguf --host 127.0.0.1 --port 18082 -t 3 -c 4096 -np 1
```

```sh
python vision_trial.py --limit 48
python vision_trial.py --limit 128
```

The shorter run used four CPU threads and the longer run three. Both used greedy generation with seed 42. Hardware and runtime changes can affect output. New vision files go under `demo/`.
