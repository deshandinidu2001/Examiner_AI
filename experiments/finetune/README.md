# Essay grading LoRA experiment

Use a separate Python environment for this experiment. Install the project and the
training dependencies. Put a local chat-capable causal language model under
ignored `models/`. Use the same checkpoint and tokenizer for training and evaluation.
[TRL supervised fine-tuning](https://huggingface.co/docs/trl/en/sft_trainer) · [PEFT LoRA](https://huggingface.co/docs/peft/en/package_reference/lora)

```powershell
python -m pip install -e .
python -m pip install -r experiments/finetune/requirements.txt
python -m experiments.finetune.data --reviewed data/finetune/reviewed.csv
python -m experiments.finetune.train --base models/your-chat-model
python -m experiments.finetune.compare --base models/your-chat-model
```

In `reviewed.csv`, use columns `session_id,question_id` to select locally graded
essays that you have permission to use. Review their text for personal
information and rights before exporting. The builder applies the app's
pattern-based redaction and checks each positive label against the answer.
It groups identical normalized question text into one partition.
Review duplicates with alternate wording before running the experiment.

The stored rubric judgments serve as labels. Held-out agreement measures
reproduction of those judgments. Human grading agreement uses the separate
evaluation command and a human-marked CSV. Train and held-out JSONL stay in
`data/finetune/`. The LoRA adapter and SQLite MLflow records stay in
`output/finetune/`. MLflow receives aggregate scores and run parameters.
[MLflow tracking API](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.html)

The comparison uses greedy decoding and the same prompt for the base model and
the adapter. It reports counts, invalid outputs, MAE and Cohen's kappa by answer
language. Invalid completions count as zero marks and are reported separately.
A language needs held-out cases for an MAE and varying grade labels for kappa.
Use `--device cuda` for comparison when the GPU and installed Torch support it.
Training and measured results are pending.
