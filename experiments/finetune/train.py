import argparse
from pathlib import Path

from experiments.finetune.data import private_path, read


def tracking(output: Path) -> None:
    import mlflow

    output.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri("sqlite:///" + (output / "runs.db").as_posix())
    experiment = "examiner-ai-grading"
    if mlflow.get_experiment_by_name(experiment) is None:
        mlflow.create_experiment(experiment, artifact_location=(output / "artifacts").as_uri())
    mlflow.set_experiment(experiment)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train an Examiner AI grading LoRA locally.")
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--train", type=Path, default=Path("data/finetune/train.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("output/finetune"))
    parser.add_argument("--epochs", type=int, default=2)
    args = parser.parse_args()
    output = private_path(args.output, "output")
    rows = read(args.train)
    if not rows or not args.base.is_dir() or args.epochs <= 0:
        parser.error("Provide a local base model, training cases, and a positive epoch count.")

    import mlflow
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    tracking(output)
    tokenizer = AutoTokenizer.from_pretrained(str(args.base), local_files_only=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(str(args.base), local_files_only=True)
    data = Dataset.from_list([{"prompt": row.prompt, "completion": row.completion} for row in rows])
    with mlflow.start_run(run_name="train"):
        mlflow.log_params({
            "base": args.base.name, "epochs": args.epochs, "rows": len(rows), "r": 8,
        })
        trainer = SFTTrainer(
            model=model, processing_class=tokenizer, train_dataset=data,
            peft_config=LoraConfig(
                task_type="CAUSAL_LM", r=8, lora_alpha=16, lora_dropout=0.05,
                target_modules="all-linear",
            ),
            args=SFTConfig(
                output_dir=str(output / "checkpoints"), num_train_epochs=args.epochs,
                per_device_train_batch_size=1, gradient_accumulation_steps=8,
                learning_rate=1e-4, max_length=2048, completion_only_loss=True,
                seed=42, save_strategy="no", report_to="none",
            ),
        )
        result = trainer.train()
        mlflow.log_metrics(result.metrics)
        trainer.save_model(str(output / "adapter"))
        tokenizer.save_pretrained(output / "adapter")


if __name__ == "__main__":
    main()
