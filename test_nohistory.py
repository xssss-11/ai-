# import torch
# from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
# import os
# from accelerate import Accelerator

# # ======================
# # 路径设置
# # ======================
# MODEL_DIR = r"D:\enve\qwen2.5\lora_out"  # 你的模型保存路径
# offload_dir = r"D:\enve\qwen2.5\offload"  # 用于卸载部分模型到硬盘

# # ======================
# # 确保 offload_dir 存在
# # ======================
# if not os.path.exists(offload_dir):
#     os.makedirs(offload_dir)

# # ======================
# # 初始化 Accelerator
# # ======================
# accelerator = Accelerator()

# # ======================
# # 加载模型和tokenizer（只加载一次）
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
# # 加载模型，使用 float16 精度来节省显存（只加载一次）
# # ======================
# model = AutoModelForCausalLM.from_pretrained(
#     MODEL_DIR,
#     trust_remote_code=True,
#     local_files_only=True,
#     device_map="auto",  # 自动分配设备
#     torch_dtype=torch.float16  # 使用 float16 来节省显存
# )

# # ======================
# # 创建推理管道（只初始化一次）
# # ======================
# generator = pipeline("text-generation", model=model, tokenizer=tokenizer)

# # ======================
# # 多轮问答交互部分
# # ======================
# print("模型已加载完毕！请输入你的问题，输入 'exit' 来结束。")

# while True:
#     # 获取用户输入的问题
#     user_input = input("请输入问题: ")
    
#     # 如果用户输入 'exit'，则退出
#     if user_input.lower() == 'exit':
#         print("退出问答系统。")
#         break
    
#     # 直接使用用户输入进行生成，不记录历史
#     output = generator(user_input, 
#                        max_length=512,   # 最大长度限制
#                        max_new_tokens=256,  # 最大生成token数，避免超长文本
#                        truncation=True,   # 明确启用截断
#                        num_return_sequences=1)
    
#     # 获取并打印生成的答案
#     assistant_answer = output[0]['generated_text'].split(user_input)[-1]  # 去除用户输入
#     assistant_answer = assistant_answer.strip()  # 去除多余的空格或换行符

#     # 输出模型生成的答案
#     print(f"生成的答案: {assistant_answer}")
    
#     print("=" * 80)  # 分隔符


import torch
import os
import sys
from pathlib import Path
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel, PeftConfig

def find_model_directory():
    """查找可用的模型目录"""
    possible_paths = [
        r"D:\enve\qwen2.5\best_model",    # 最佳模型
        r"D:\enve\qwen2.5\new_model",     # 最新模型
        r"D:\enve\qwen2.5\lora_out",      # 之前的输出
        r"./best_model",
        r"./new_model",
        r"./lora_out",
    ]
    
    for path in possible_paths:
        if os.path.exists(path):
            print(f"找到LoRA模型目录: {path}")
            return path
    
    print("错误: 找不到LoRA模型目录!")
    print("请先运行 train.py 训练模型")
    return None

def check_model_files(model_dir):
    """检查模型文件"""
    print(f"\n检查模型文件...")
    
    # LoRA相关文件
    lora_files = ["adapter_config.json", "adapter_model.bin", "adapter_model.safetensors"]
    
    for file in lora_files:
        file_path = os.path.join(model_dir, file)
        if os.path.exists(file_path):
            size = os.path.getsize(file_path)
            print(f"  ✓ {file} ({size/1024/1024:.2f} MB)")
        else:
            print(f"  ✗ {file} (不存在)")
    
    # 基础模型文件
    base_files = ["config.json", "tokenizer_config.json", "special_tokens_map.json"]
    for file in base_files:
        file_path = os.path.join(model_dir, file)
        if os.path.exists(file_path):
            print(f"  ✓ {file} (基础配置文件)")
        else:
            print(f"  ✗ {file} (基础配置文件不存在)")

def load_lora_model_for_inference(base_model_path, lora_model_path):
    """加载基础模型和LoRA适配器用于推理"""
    print(f"\n1. 加载基础模型: {base_model_path}")
    
    if not os.path.exists(base_model_path):
        print(f"错误: 基础模型目录不存在: {base_model_path}")
        return None, None
    
    # 加载tokenizer
    print("   加载tokenizer...")
    try:
        tokenizer = AutoTokenizer.from_pretrained(
            base_model_path,
            trust_remote_code=True,
            use_fast=True
        )
        
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
            print(f"   设置pad_token为: {tokenizer.pad_token}")
            
        print(f"   Tokenizer加载成功，词汇表大小: {len(tokenizer)}")
        
    except Exception as e:
        print(f"   加载tokenizer失败: {e}")
        return None, None
    
    # 加载基础模型（使用与训练相同的量化配置）
    print("   加载基础模型...")
    try:
        # 检查是否支持bfloat16
        bf16_ok = torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 8
        
        # 使用BitsAndBytesConfig进行4bit量化
        from transformers import BitsAndBytesConfig
        
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16 if bf16_ok else torch.float16,
        )
        
        model = AutoModelForCausalLM.from_pretrained(
            base_model_path,
            trust_remote_code=True,
            device_map="auto",
            quantization_config=bnb_config,
            use_cache=False,  # 禁用缓存以节省内存
        )
        
        print(f"   基础模型加载成功 (4bit量化)")
        print(f"   模型设备: {model.device}")
        
    except Exception as e:
        print(f"   4bit量化加载失败: {e}")
        print("   尝试普通加载...")
        try:
            model = AutoModelForCausalLM.from_pretrained(
                base_model_path,
                trust_remote_code=True,
                device_map="auto",
                torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            )
            print(f"   基础模型普通加载成功")
        except Exception as e2:
            print(f"   普通加载也失败: {e2}")
            return None, None
    
    # 加载LoRA适配器
    print(f"\n2. 加载LoRA适配器: {lora_model_path}")
    
    if not os.path.exists(lora_model_path):
        print(f"   错误: LoRA目录不存在: {lora_model_path}")
        return model, tokenizer  # 返回基础模型
    
    try:
        # 检查LoRA文件
        check_model_files(lora_model_path)
        
        # 加载LoRA配置
        config = PeftConfig.from_pretrained(lora_model_path)
        print(f"   LoRA配置: r={config.r}, alpha={config.lora_alpha}")
        print(f"   Target modules: {config.target_modules}")
        
        # 将LoRA适配器应用到模型（不合并）
        model = PeftModel.from_pretrained(model, lora_model_path)
        print("   ✅ LoRA适配器加载成功")
        print("   ⚠️ LoRA权重未合并，推理时将动态应用")
        
        # 启用梯度检查点（节省内存）
        if hasattr(model, 'gradient_checkpointing_enable'):
            model.gradient_checkpointing_enable()
            print("   梯度检查点已启用")
        
    except Exception as e:
        print(f"   加载LoRA适配器失败: {e}")
        print("   将使用基础模型继续...")
    
    return model, tokenizer

def test_generation(model, tokenizer, prompt, max_new_tokens=200):
    """测试生成功能"""
    print(f"\n测试提示词: {prompt[:50]}...")
    
    try:
        # 准备输入
        inputs = tokenizer(prompt, return_tensors="pt")
        
        # 移动输入到模型所在的设备
        device = model.device
        inputs = {k: v.to(device) for k, v in inputs.items()}
        
        # 生成（禁用梯度计算）
        with torch.no_grad():
            outputs = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                temperature=0.7,
                top_p=0.95,
                do_sample=True,
                pad_token_id=tokenizer.pad_token_id,
                eos_token_id=tokenizer.eos_token_id,
                repetition_penalty=1.1,
            )
        
        # 解码输出
        response = tokenizer.decode(outputs[0], skip_special_tokens=True)
        
        # 如果提示词在响应中，去除提示词部分
        if response.startswith(prompt):
            response = response[len(prompt):].strip()
        
        return response
        
    except Exception as e:
        print(f"生成失败: {e}")
        import traceback
        traceback.print_exc()
        return None

def chat_with_model(model, tokenizer):
    """与模型聊天"""
    print("\n" + "="*60)
    print("🤖 Qwen2.5 + LoRA 对话系统")
    print("="*60)
    print("指令:")
    print("  - 输入问题开始对话")
    print("  - 输入 'clear' 清空历史")
    print("  - 输入 'exit' 退出")
    print("  - 输入 'test' 运行测试")
    print("="*60)
    
    conversation_history = []
    
    while True:
        try:
            user_input = input("\n👤 你: ").strip()
            
            if user_input.lower() == 'exit':
                print("再见！👋")
                break
                
            if user_input.lower() == 'clear':
                conversation_history = []
                print("对话历史已清空")
                continue
                
            if user_input.lower() == 'test':
                run_quick_tests(model, tokenizer)
                continue
                
            if not user_input:
                print("请输入内容")
                continue
            
            # 将用户输入添加到历史
            conversation_history.append({"role": "user", "content": user_input})
            
            # 准备消息（使用与训练相同的格式）
            messages = conversation_history.copy()
            
            # 生成回答
            print("思考中...", end="", flush=True)
            
            # 使用chat template（与训练时相同）
            text = tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True
            )
            
            # 生成
            response = test_generation(
                model, 
                tokenizer, 
                text, 
                max_new_tokens=256
            )
            
            if response:
                print(f"\r🤖 助手: {response}")
                # 将助手回复添加到历史
                conversation_history.append({"role": "assistant", "content": response})
            else:
                print("\r生成失败，请重试")
                
        except KeyboardInterrupt:
            print("\n\n对话结束")
            break
        except Exception as e:
            print(f"\n发生错误: {e}")
            import traceback
            traceback.print_exc()
            continue

def run_quick_tests(model, tokenizer):
    """运行快速测试"""
    print("\n" + "="*60)
    print("🧪 运行快速测试")
    print("="*60)
    
    test_cases = [
        "你好，请介绍一下你自己。",
        "今天天气怎么样？",
        "给我讲个笑话吧。",
        "Python是什么？",
        "1+1等于几？",
    ]
    
    for i, prompt in enumerate(test_cases, 1):
        print(f"\n测试 {i}: {prompt}")
        response = test_generation(model, tokenizer, prompt)
        if response:
            print(f"响应: {response[:100]}...")
        else:
            print("生成失败")
        print("-" * 40)

def main():
    """主函数"""
    print("="*60)
    print("🤖 Qwen2.5 LoRA 模型测试脚本 (不合并权重)")
    print("="*60)
    
    # 系统信息
    print(f"Python版本: {sys.version.split()[0]}")
    print(f"PyTorch版本: {torch.__version__}")
    print(f"CUDA可用: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")
    
    # 查找LoRA模型目录
    lora_model_dir = find_model_directory()
    if lora_model_dir is None:
        return
    
    # 基础模型目录
    base_model_dir = r"D:\enve\qwen2.5\model"
    
    print(f"\n基础模型: {base_model_dir}")
    print(f"LoRA模型: {lora_model_dir}")
    
    # 检查基础模型目录
    if not os.path.exists(base_model_dir):
        print(f"错误: 基础模型目录不存在: {base_model_dir}")
        print("请确保已下载基础模型")
        return
    
    # 加载模型
    model, tokenizer = load_lora_model_for_inference(base_model_dir, lora_model_dir)
    
    if model is None or tokenizer is None:
        print("加载模型失败，请检查以上错误信息")
        return
    
    print(f"\n✅ 模型加载成功!")
    print(f"   模型类型: {type(model)}")
    print(f"   是否包含LoRA: {'PeftModel' in str(type(model))}")
    
    # 运行快速测试
    run_quick_tests(model, tokenizer)
    
    # 交互式聊天
    chat_with_model(model, tokenizer)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"程序运行出错: {e}")
        import traceback
        traceback.print_exc()