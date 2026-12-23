# Evaluation records

All records are synthetic. These files preserve the inputs, outputs and errors from the recorded runs.

- `development.json` and `holdout.json` compare two extraction paths across disjoint layouts.
- `saved_results.json` and `fresh_results.json` track VIN mismatches and simulated reviewer decisions.
- `prompt_trial.json` and `followup.json` show how the model handled outstanding dealer requests before and after a prompt revision.

The follow-up cases were used for prompt development. Only the held-out OCR layouts were reserved for a separate test.
