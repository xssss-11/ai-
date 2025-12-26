import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
import os
from accelerate import Accelerator

# ======================
# 路径设置
# ======================
MODEL_DIR = r"D:\enve\qwen2.5\lora_out_1encp"  # 你的模型保存路径
offload_dir = r"D:\enve\qwen2.5\offload"  # 用于卸载部分模型到硬盘

# ====================== 
# 确保 offload_dir 存在
# ======================
if not os.path.exists(offload_dir):
    os.makedirs(offload_dir)

# ======================
# 初始化 Accelerator
# ======================
accelerator = Accelerator()

# ======================
# 加载模型和tokenizer（只加载一次）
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
# 加载模型，使用 float16 精度来节省显存（只加载一次）
# ======================
model = AutoModelForCausalLM.from_pretrained(
    MODEL_DIR,
    trust_remote_code=True,
    local_files_only=True,
    device_map="auto",  # 自动分配设备
    torch_dtype=torch.float16  # 使用 float16 来节省显存
)
# model = AutoModelForCausalLM.from_pretrained(
#     MODEL_DIR,
#     trust_remote_code=True,
#     local_files_only=True,
#     device_map="auto",
#     load_in_8bit=True  # 启用 8-bit 量化
# )

# ======================
# 创建推理管道（只初始化一次）
# ======================
generator = pipeline("text-generation", model=model, tokenizer=tokenizer)

# ======================
# 多轮问答交互部分
# ======================
print("模型已加载完毕！请输入你的问题，输入 'exit' 来结束。")

prompt = "你是一个名为沐雪的可爱AI女孩子"
# prompt = ""
# 定义对话历史来保持上下文
conversation_history = ""
conversation_history += f"System: {prompt}\n"

while True:
    # 获取用户输入的问题
    user_input = input("请输入问题: ")
    
    # 如果用户输入 'exit'，则退出
    if user_input.lower() == 'exit':
        print("退出问答系统。")
        break

    # 将用户输入添加到对话历史中
    conversation_history += f"User: {user_input}\n"
    conversation_onetime = ""
    conversation_onetime += f"System: {prompt}\n"
    conversation_onetime += f"User: {user_input}\n"
    
    # 使用模型生成答案，保持上下文
    input_with_history = conversation_history + "Assistant: "
    input_onetime = conversation_onetime + "Assistant: "
    
    # 调整生成参数以控制生成长度
    output = generator(input_onetime,
                       max_new_tokens=256,  # 最大生成token数，避免超长文本
                       do_sample=True,
                       temperature=0.25,
                       top_p=0.6,
                       top_k=8,
                       repetition_penalty=1.15,
                       truncation=True,   # 明确启用截断
                       num_return_sequences=1)
    
    # 获取并打印生成的答案
    assistant_answer = output[0]['generated_text'].split("Assistant: ")[-1]  # 去除助手标识
    assistant_answer = assistant_answer.strip()  # 去除多余的空格或换行符

    # 只保留模型生成的答案，而不包括之前的对话部分
    print(f"生成的答案: {assistant_answer}")
    
    # 将生成的答案添加到对话历史中
    conversation_history += f"Assistant: {assistant_answer}\n"
    
    print("=" * 80)  # 分隔符

