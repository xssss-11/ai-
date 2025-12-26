import os
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_DATASETS_OFFLINE"] = "1"

import torch
from datasets import load_dataset
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    BitsAndBytesConfig,
    TrainingArguments,
    Trainer,
    DataCollatorForLanguageModeling,
)
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

import torch
# 检查PyTorch CUDA版本是否匹配
print("PyTorch版本:", torch.__version__)
print("CUDA是否可用:", torch.cuda.is_available())
print("CUDA版本:", torch.version.cuda)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print("device:", device)
# ======================
# 路径
# ======================
MODEL_DIR = r"D:\enve\qwen2.5\model"
TRAIN_JSONL = r"D:/enve/qwen2.5/data/Muice-Dataset/train.jsonl"
OUTPUT_DIR = r"D:\enve\qwen2.5\lora_out_1encp_new"


# MAX_SEQ_LEN = 512            # 保持最大序列长度为 512
# NUM_EPOCHS = 1              # 增加训练周期数为 5
# LR = 5e-5                   # 调整学习率为 5e-5，适中的学习率，避免过快收敛
# PER_DEVICE_BATCH = 8        # 增加每个设备的批次大小为 8，适当提高训练效率
# GRAD_ACCUM = 4              # 梯度累积步数设置为 4，确保内存能够承载较大的批次
# WARMUP_RATIO = 0.05         # 适度增加 warmup 比例为 5%
# LOGGING_STEPS = 50          # 调整日志记录间隔为每 50 步，减少日志输出频率
# SAVE_STEPS = 500            # 每 500 步保存一次模型，减少保存频率

# # LoRA
# LORA_R = 16                 # LoRA的r值调整为16，增加模型的表达能力
# LORA_ALPHA = 32             # LoRA的alpha值调整为32，进一步提高学习的稳定性
# LORA_DROPOUT = 0.1          # 增加 LoRA 的 dropout 值到 0.1，帮助模型的正则化

# MAX_SEQ_LEN = 256            # 减小序列长度，节省内存
# NUM_EPOCHS = 1              # 减少训练周期数
# LR = 2e-5                   # 降低学习率，更稳定的训练
# PER_DEVICE_BATCH = 4        # 减小批次大小，降低显存需求
# GRAD_ACCUM = 8              # 增加梯度累积步数，保持有效批次大小
# WARMUP_RATIO = 0.03         # 减小 warmup 比例
# LOGGING_STEPS = 10          # 增加日志频率，更好监控训练
# SAVE_STEPS = 100            # 增加保存频率，避免丢失进度

# # LoRA
# LORA_R = 8                  # 减小LoRA的r值，降低参数量
# LORA_ALPHA = 16             # 减小LoRA的alpha值
# LORA_DROPOUT = 0.05         # 减小 dropout 值

MAX_SEQ_LEN = 512
NUM_EPOCHS = 1
LR = 2e-4
PER_DEVICE_BATCH = 1
GRAD_ACCUM = 8
WARMUP_RATIO = 0.03
SAVE_STEPS = 200
LOGGING_STEPS = 10

# LoRA 最小配置
LORA_R = 8
LORA_ALPHA = 16
LORA_DROPOUT = 0.05
# ======================
# 数据集加载（按你给的方式）
# ======================
dataset = load_dataset(
    "json",
    data_files={"train": TRAIN_JSONL},
    split="train",
    num_proc=1
)

# ======================
# Tokenizer（本地加载）
# ======================
tokenizer = AutoTokenizer.from_pretrained(
    MODEL_DIR,
    trust_remote_code=True,
    local_files_only=True,
    use_fast=True
)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token

# ======================
# QLoRA：4bit 模型加载（本地）
# ======================
bf16_ok = torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 8

bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_use_double_quant=True,
    bnb_4bit_compute_dtype=torch.bfloat16 if bf16_ok else torch.float16,
)

model = AutoModelForCausalLM.from_pretrained(
    MODEL_DIR,
    trust_remote_code=True,
    local_files_only=True,
    device_map="auto",
    quantization_config=bnb_config,
)

model.config.use_cache = False
model.gradient_checkpointing_enable()

# QLoRA 稳定性准备（非常建议）
model = prepare_model_for_kbit_training(model)

# ======================
# 注入 LoRA
# ======================
lora_config = LoraConfig(
    r=LORA_R,
    lora_alpha=LORA_ALPHA,
    lora_dropout=LORA_DROPOUT,
    bias="none",
    task_type="CAUSAL_LM",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "up_proj", "down_proj", "gate_proj"],
)
model = get_peft_model(model, lora_config)

# ======================
# 数据格式：你的 jsonl -> messages -> chat_template -> tokenize
# ======================
def to_messages(example):
    system = example.get("system", "")
    conv = example.get("conversation", [])

    messages = []
    if system:
        messages.append({"role": "system", "content": system})

    for turn in conv:
        messages.append({"role": "user", "content": turn.get("human", "")})
        messages.append({"role": "assistant", "content": turn.get("assistant", "")})

    return {"messages": messages}

def tokenize_fn(example):
    text = tokenizer.apply_chat_template(
        example["messages"],
        tokenize=False,
        add_generation_prompt=False
    )
    enc = tokenizer(
        text,
        max_length=MAX_SEQ_LEN,
        truncation=True,
        padding="max_length",
    )
    enc["labels"] = enc["input_ids"].copy()
    return enc

mapped = dataset.map(to_messages, remove_columns=dataset.column_names)
tokenized = mapped.map(
    tokenize_fn,
    remove_columns=mapped.column_names,
    load_from_cache_file=False
)

# ======================
# TrainingArguments
# ======================
training_args = TrainingArguments(
    output_dir=OUTPUT_DIR,
    num_train_epochs=NUM_EPOCHS,
    learning_rate=LR,
    per_device_train_batch_size=PER_DEVICE_BATCH,
    gradient_accumulation_steps=GRAD_ACCUM,
    warmup_ratio=WARMUP_RATIO,
    lr_scheduler_type="cosine",
    logging_steps=LOGGING_STEPS,
    save_steps=SAVE_STEPS,
    save_total_limit=2,
    report_to="none",
    bf16=bf16_ok,
    fp16=(not bf16_ok),
    optim="paged_adamw_8bit",
    max_grad_norm=1.0,
)

data_collator = DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False)

trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=tokenized,
    data_collator=data_collator,
)

trainer.train()

# 保存 LoRA adapter
model.save_pretrained(OUTPUT_DIR)
tokenizer.save_pretrained(OUTPUT_DIR)

print(f"\n✅ Done. LoRA adapter saved to: {OUTPUT_DIR}")


# import os
# import torch
# from datasets import load_dataset
# from transformers import (
#     AutoTokenizer,
#     AutoModelForCausalLM,
#     BitsAndBytesConfig,
#     TrainingArguments,
#     Trainer,
#     DataCollatorForLanguageModeling,
# )
# from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
# from transformers import TrainerCallback

# # ======================
# # 路径
# # ======================
# MODEL_DIR = r"D:\enve\qwen2.5\model"
# TRAIN_JSONL = r"D:/enve/qwen2.5/data/Muice-Dataset/train.jsonl"
# OUTPUT_DIR = r"D:\enve\qwen2.5\new_model"  # 用于保存最新轮次的模型
# BEST_MODEL_DIR = r"D:\enve\qwen2.5\best_model"  # 用于保存最好效果的模型

# # 确保保存目录存在
# if not os.path.exists(OUTPUT_DIR):
#     os.makedirs(OUTPUT_DIR)
# if not os.path.exists(BEST_MODEL_DIR):
#     os.makedirs(BEST_MODEL_DIR)

# MAX_SEQ_LEN = 512  # 保持最大序列长度为 512
# NUM_EPOCHS = 1  # 增加训练周期数为 5
# LR = 5e-5  # 调整学习率为 5e-5，适中的学习率，避免过快收敛
# PER_DEVICE_BATCH = 8  # 增加每个设备的批次大小为 8，适当提高训练效率
# GRAD_ACCUM = 4  # 梯度累积步数设置为 4，确保内存能够承载较大的批次
# WARMUP_RATIO = 0.05  # 适度增加 warmup 比例为 5%
# LOGGING_STEPS = 50  # 调整日志记录间隔为每 50 步，减少日志输出频率
# SAVE_STEPS = 500  # 每 500 步保存一次模型，减少保存频率

# # LoRA
# LORA_R = 16  # LoRA的r值调整为16，增加模型的表达能力
# LORA_ALPHA = 32  # LoRA的alpha值调整为32，进一步提高学习的稳定性
# LORA_DROPOUT = 0.1  # 增加 LoRA 的 dropout 值到 0.1，帮助模型的正则化

# # ======================
# # 数据集加载（按你给的方式）
# # ======================
# dataset = load_dataset(
#     "json",
#     data_files={"train": TRAIN_JSONL},
#     split="train",
#     num_proc=1
# )

# # ======================
# # Tokenizer（本地加载）
# # ======================
# tokenizer = AutoTokenizer.from_pretrained(
#     MODEL_DIR,
#     trust_remote_code=True,
#     local_files_only=True,
#     use_fast=True
# )
# if tokenizer.pad_token is None:
#     tokenizer.pad_token = tokenizer.eos_token

# # ======================
# # QLoRA：4bit 模型加载（本地）
# # ======================
# bf16_ok = torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 8

# bnb_config = BitsAndBytesConfig(
#     load_in_4bit=True,
#     bnb_4bit_quant_type="nf4",
#     bnb_4bit_use_double_quant=True,
#     bnb_4bit_compute_dtype=torch.bfloat16 if bf16_ok else torch.float16,
# )

# model = AutoModelForCausalLM.from_pretrained(
#     MODEL_DIR,
#     trust_remote_code=True,
#     local_files_only=True,
#     device_map="auto",
#     quantization_config=bnb_config,
# )

# model.config.use_cache = False
# model.gradient_checkpointing_enable()

# # QLoRA 稳定性准备（非常建议）
# model = prepare_model_for_kbit_training(model)

# # ======================
# # 注入 LoRA
# # ======================
# lora_config = LoraConfig(
#     r=LORA_R,
#     lora_alpha=LORA_ALPHA,
#     lora_dropout=LORA_DROPOUT,
#     bias="none",
#     task_type="CAUSAL_LM",
#     target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "up_proj", "down_proj", "gate_proj"],
# )
# model = get_peft_model(model, lora_config)

# # ======================
# # 数据格式：你的 jsonl -> messages -> chat_template -> tokenize
# # ======================
# def to_messages(example):
#     system = example.get("system", "")
#     conv = example.get("conversation", [])

#     messages = []
#     if system:
#         messages.append({"role": "system", "content": system})

#     for turn in conv:
#         messages.append({"role": "user", "content": turn.get("human", "")})
#         messages.append({"role": "assistant", "content": turn.get("assistant", "")})

#     return {"messages": messages}

# def tokenize_fn(example):
#     text = tokenizer.apply_chat_template(
#         example["messages"],
#         tokenize=False,
#         add_generation_prompt=False
#     )
#     enc = tokenizer(
#         text,
#         max_length=MAX_SEQ_LEN,
#         truncation=True,
#         padding="max_length",
#     )
#     enc["labels"] = enc["input_ids"].copy()
#     return enc

# mapped = dataset.map(to_messages, remove_columns=dataset.column_names)
# tokenized = mapped.map(
#     tokenize_fn,
#     remove_columns=mapped.column_names,
#     load_from_cache_file=False
# )

# # ======================
# # Callback：保存最佳模型
# # ======================
# class SaveBestModelCallback(TrainerCallback):
#     def __init__(self, best_model_dir):
#         self.best_model_dir = best_model_dir
#         self.best_metric = float('inf')  # 初始为正无穷，确保第一次都能保存

#     def on_evaluate(self, args, state, control, metrics=None, **kwargs):
#         # 假设我们根据 eval_loss 来评估最好的模型
#         eval_loss = metrics.get("eval_loss")
#         if eval_loss is not None and eval_loss < self.best_metric:
#             self.best_metric = eval_loss
#             print(f"保存最佳模型，eval_loss: {eval_loss}")
#             model.save_pretrained(self.best_model_dir)
#             tokenizer.save_pretrained(self.best_model_dir)

# # ======================
# # TrainingArguments
# # ======================
# training_args = TrainingArguments(
#     output_dir=OUTPUT_DIR,
#     num_train_epochs=NUM_EPOCHS,
#     learning_rate=LR,
#     per_device_train_batch_size=PER_DEVICE_BATCH,
#     gradient_accumulation_steps=GRAD_ACCUM,
#     warmup_ratio=WARMUP_RATIO,
#     lr_scheduler_type="cosine",
#     logging_steps=LOGGING_STEPS,
#     save_steps=SAVE_STEPS,
#     save_total_limit=2,
#     report_to="none",
#     bf16=bf16_ok,
#     fp16=(not bf16_ok),
#     optim="paged_adamw_8bit",
#     max_grad_norm=1.0,
# )

# data_collator = DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False)

# # 定义保存模型的回调，每个 epoch 结束后保存
# class SaveModelAtEpochEndCallback(TrainerCallback):
#     def on_epoch_end(self, args, state, control, **kwargs):
#         print(f"Epoch {state.epoch} 完成，保存模型到: {OUTPUT_DIR}")
#         model.save_pretrained(OUTPUT_DIR)
#         tokenizer.save_pretrained(OUTPUT_DIR)

# trainer = Trainer(
#     model=model,
#     args=training_args,
#     train_dataset=tokenized,
#     eval_dataset=tokenized,  # 使用同一个数据集作为评估集
#     data_collator=data_collator,
#     callbacks=[SaveBestModelCallback(BEST_MODEL_DIR), SaveModelAtEpochEndCallback()],  # 每个epoch结束后保存模型
# )

# trainer.train()

# # 保存 LoRA adapter（最新模型）
# model.save_pretrained(OUTPUT_DIR)
# tokenizer.save_pretrained(OUTPUT_DIR)

# print(f"\n✅ Done. Latest LoRA adapter saved to: {OUTPUT_DIR}")
# print(f"\n✅ Best model saved to: {BEST_MODEL_DIR}")
