import time
import pyautogui
import pyperclip
import uiautomation as auto
import subprocess
import threading
from datetime import datetime
import os
import re
import cv2
import numpy as np
import pytesseract
from PIL import ImageGrab
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
from accelerate import Accelerator

# ====================== 基础配置 ======================
# OCR配置
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
# AI模型配置
MODEL_DIR = r"D:\enve\qwen2.5\lora_out_1encp"  # 模型路径（可替换为new_model）
OFFLOAD_DIR = r"D:\enve\qwen2.5\offload"  # 模型卸载路径
# 全局AI模型和Tokenizer（只加载一次）
AI_MODEL = None
AI_TOKENIZER = None
AI_GENERATOR = None


# ====================== AI模型工具类 ======================
class AIModelHandler:
    """AI模型加载和推理工具类"""

    @staticmethod
    def load_model():
        """加载AI模型和Tokenizer（全局只加载一次）"""
        global AI_MODEL, AI_TOKENIZER, AI_GENERATOR

        if AI_MODEL is not None and AI_TOKENIZER is not None:
            print("AI模型已加载，无需重复初始化")
            return True

        try:
            # 确保offload目录存在
            if not os.path.exists(OFFLOAD_DIR):
                os.makedirs(OFFLOAD_DIR)

            # 初始化Accelerator
            accelerator = Accelerator()

            print(f"正在加载AI模型（路径：{MODEL_DIR}）...")
            # 加载Tokenizer
            AI_TOKENIZER = AutoTokenizer.from_pretrained(
                MODEL_DIR,
                trust_remote_code=True,
                local_files_only=True,
                use_fast=True
            )
            if AI_TOKENIZER.pad_token is None:
                AI_TOKENIZER.pad_token = AI_TOKENIZER.eos_token

            # 加载模型（float16精度节省显存）
            AI_MODEL = AutoModelForCausalLM.from_pretrained(
                MODEL_DIR,
                trust_remote_code=True,
                local_files_only=True,
                device_map="auto",
                torch_dtype=torch.float16
            )

            # 创建推理管道
            AI_GENERATOR = pipeline("text-generation", model=AI_MODEL, tokenizer=AI_TOKENIZER)

            # 模型移到加速器（可选，优化推理）
            AI_MODEL, AI_GENERATOR = accelerator.prepare(AI_MODEL, AI_GENERATOR)

            print("✅ AI模型加载成功！")
            return True
        except Exception as e:
            print(f"❌ AI模型加载失败：{str(e)}")
            return False

    @staticmethod
    def generate_response(user_input, system_prompt="你是一个名为沐雪的可爱AI女孩子"):
        """生成AI回复"""
        if AI_GENERATOR is None:
            print("❌ AI模型未初始化，请先加载模型")
            return "模型加载失败，无法回复"

        try:
            # 构建对话格式（保持与deploy.txt一致）
            conversation = f"System: {system_prompt}\nUser: {user_input}\nAssistant: "

            # 模型推理（优化生成参数）
            output = AI_GENERATOR(
                conversation,
                max_new_tokens=256,  # 最大生成长度
                truncation=True,  # 截断超长输入
                num_return_sequences=1,
                temperature=0.24,  # 随机性控制
                top_p=0.6,  # 累积概率采样
                top_k=8,  # 限制采样候选集
                repetition_penalty=1.15,
                do_sample=True  # 启用采样生成更自然的回复
            )
            

            # 提取并清理回复
            response = output[0]['generated_text'].split("Assistant: ")[-1].strip()
            # 过滤空回复或过短回复
            if len(response) < 3:
                response = "我收到你的消息啦～ 但是暂时没想到怎么回复呢😊"
            return response
        except Exception as e:
            print(f"❌ AI生成回复失败：{str(e)}")
            return "不好意思呀，我现在有点忙，稍后回复你～"


# ====================== 微信监控核心类 ======================
class WeChatAIMonitor:
    def __init__(self, contact_name):
        """
        微信AI监控器（整合消息监控+AI回复+自动发送）
        Args:
            contact_name: 要监控的联系人名称
        """
        self.contact_name = contact_name
        self.running = False
        self.last_ocr_text = ""  # 上一次OCR识别文本
        self.min_message_length = 2  # 最小消息长度（过滤无效消息）
        self.message_history_file = f"wechat_ai_messages_{contact_name}.txt"

        # 微信坐标配置（需校准）
        self.search_box_pos = (100, 40)  # 搜索框位置
        self.chat_input_pos = (500, 750)  # 聊天输入框位置
        self.message_area = (300, 150, 900, 650)  # 消息显示区域

        # OCR配置
        self.ocr_config = r'--oem 3 --psm 6 -l chi_sim'  # 中文识别优化

    def calibrate_positions(self):
        """校准微信窗口坐标（首次使用必须执行）"""
        print("\n=== 微信坐标校准 ===")
        print("请按照提示将鼠标移动到指定位置，按Enter记录坐标（按Ctrl+C跳过）")

        try:
            input("1. 鼠标移到微信搜索框（放大镜图标），按Enter...")
            self.search_box_pos = pyautogui.position()
            print(f"✅ 搜索框坐标：{self.search_box_pos}")
        except KeyboardInterrupt:
            print("跳过搜索框校准")

        try:
            input("2. 鼠标移到聊天输入框，按Enter...")
            self.chat_input_pos = pyautogui.position()
            print(f"✅ 输入框坐标：{self.chat_input_pos}")
        except KeyboardInterrupt:
            print("跳过输入框校准")

        try:
            input("3. 鼠标移到消息区域左上角，按Enter...")
            top_left = pyautogui.position()
            input("4. 鼠标移到消息区域右下角，按Enter...")
            bottom_right = pyautogui.position()
            self.message_area = (top_left.x, top_left.y, bottom_right.x, bottom_right.y)
            print(f"✅ 消息区域坐标：{self.message_area}")
        except KeyboardInterrupt:
            print("跳过消息区域校准")

        print("=== 校准完成 ===")

    def open_wechat_and_chat(self):
        """打开微信并进入指定联系人聊天窗口"""
        print("\n=== 启动微信 ===")
        # 检查微信是否运行
        try:
            import psutil
            wechat_running = any(
                "wechat" in p.info['name'].lower() or "weixin" in p.info['name'].lower()
                for p in psutil.process_iter(['name'])
            )
            if not wechat_running:
                print("⚠️  微信未运行，请手动打开微信并登录")
                input("登录后按Enter继续...")
        except:
            input("⚠️  请确保微信已打开并登录，按Enter继续...")

        # 打开目标聊天窗口
        if not self._open_chat_window():
            raise Exception("❌ 无法打开指定联系人的聊天窗口，请检查联系人名称或坐标配置")

    def _open_chat_window(self):
        """打开指定联系人的聊天窗口"""
        print(f"正在打开与「{self.contact_name}」的聊天窗口...")
        # 坐标点击搜索（备用方案）
        try:
            pyautogui.click(self.search_box_pos)
            time.sleep(0.5)
            pyperclip.copy(self.contact_name)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(1)
            pyautogui.press('enter')
            time.sleep(2)
            print("✅ 聊天窗口打开成功")
            return True
        except Exception as e:
            print(f"❌ 打开聊天窗口失败：{str(e)}")
            return False

    def _activate_wechat_window(self):
        """激活微信窗口"""
        try:
            import win32gui
            import win32con
            def callback(hwnd, extra):
                if "微信" in win32gui.GetWindowText(hwnd) or "WeChat" in win32gui.GetWindowText(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    win32gui.SetForegroundWindow(hwnd)

            win32gui.EnumWindows(callback, None)
            time.sleep(0.5)
        except:
            input("⚠️  请手动点击微信窗口使其激活，按Enter继续...")

    def _capture_message_area(self):
        """截取消息区域截图"""
        try:
            left, top, right, bottom = self.message_area
            screenshot = ImageGrab.grab(bbox=(left, top, right, bottom))
            # 图像预处理（提高OCR识别率）
            frame = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            _, thresh = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY_INV)
            return thresh
        except Exception as e:
            print(f"❌ 截图失败：{str(e)}")
            return None

    def _extract_new_messages(self):
        """提取新消息（OCR识别+对比历史）"""
        new_messages = []
        try:
            # 截图并识别文本
            image = self._capture_message_area()
            if image is None:
                return new_messages

            # OCR识别并清理文本
            current_text = pytesseract.image_to_string(image, config=self.ocr_config)
            #current_text = self._clean_ocr_text(current_text)

            # 对比历史文本，找出新消息
            if current_text and current_text != self.last_ocr_text:
                last_lines = set(self.last_ocr_text.split('\n')) if self.last_ocr_text else set()
                current_lines = set(current_text.split('\n'))
                new_lines = current_lines - last_lines
                new_messages = [line.strip() for line in new_lines if len(line.strip()) >= self.min_message_length]

                # 更新历史文本
                self.last_ocr_text = current_text
        except Exception as e:
            print(f"❌ 提取新消息失败：{str(e)}")
        return new_messages

    def _clean_ocr_text(self, text):
        """清理OCR识别结果"""
        if not text:
            return ""
        # 过滤微信界面无关文字
        filter_words = ['微信', '文件', '图片', '视频', '语音', '表情', '撤回', '输入', '发送']
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        cleaned_lines = []
        for line in lines:
            if len(line) >= self.min_message_length and not any(word in line for word in filter_words):
                line = re.sub(r'[^\u4e00-\u9fff0-9a-zA-Z\s]', '', line)  # 保留中英文数字和空格
                cleaned_lines.append(line)
        return '\n'.join(cleaned_lines)

    def send_wechat_message(self, message):
        """发送消息到微信"""
        try:
            #self._activate_wechat_window()
            time.sleep(0.5)

            # 点击输入框并粘贴消息
            if self.chat_input_pos:
                pyautogui.click(self.chat_input_pos)
            time.sleep(0.3)

            pyperclip.copy(message)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(0.5)
            pyautogui.press('enter')

            # 记录发送历史
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._save_message_to_history(f"AI回复: {message}", timestamp)
            print(f"[{timestamp}] ✅ AI回复已发送：{message}")
            return True
        except Exception as e:
            print(f"❌ 发送消息失败：{str(e)}")
            return False

    def _save_message_to_history(self, message, timestamp):
        """保存消息历史到文件"""
        try:
            with open(self.message_history_file, 'a', encoding='utf-8') as f:
                f.write(f"[{timestamp}] {message}\n")
        except:
            print(f"⚠️  保存消息历史失败")

    def show_message_history(self):
        """显示消息历史"""
        print("\n=== 消息历史 ===")
        if os.path.exists(self.message_history_file):
            with open(self.message_history_file, 'r', encoding='utf-8') as f:
                content = f.read()
                print(content if content else "暂无消息历史")
        else:
            print("暂无消息历史")

    def start_monitoring(self, check_interval=3):
        """启动监控（核心方法）"""
        print("\n" + "=" * 60)
        print(f"微信AI监控已启动 | 监控联系人：{self.contact_name} | 检查间隔：{check_interval}秒")
        print("=" * 60)
        print("可用命令：")
        print("  quit      - 退出监控")
        print("  calibrate - 校准坐标")
        print("  history   - 查看消息历史")
        print("  test_ocr  - 测试OCR识别")
        print("  help      - 显示帮助")
        print("=" * 60)

        # 初始化微信和AI模型
        self.open_wechat_and_chat()
        if not AIModelHandler.load_model():
            print("❌ AI模型加载失败，监控无法正常运行")
            return

        # 首次识别初始化历史文本
        self._extract_new_messages()
        self.running = True

        # 启动监控线程
        monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(check_interval,),
            daemon=True
        )
        monitor_thread.start()

        # 启动用户输入处理线程
        self._handle_user_input()

    def _monitor_loop(self, check_interval):
        """监控循环（后台线程）"""
        print(f"\n🔍 消息监控已启动，每{check_interval}秒检查一次新消息...")
        while self.running:
            try:
                new_messages = self._extract_new_messages()
                if new_messages:
                    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    print(f"\n[{timestamp}] 🚨 检测到{self.contact_name}的新消息：")
                    print("-" * 40)
                    for msg in new_messages:
                        print(f"> {msg}")
                        self._save_message_to_history(f"{self.contact_name}: {msg}", timestamp)
                    print("-" * 40)

                    # 对每条新消息生成AI回复并发送
                    for msg in new_messages:
                        print(f"\n🤖 正在生成AI回复...")
                        ai_response = AIModelHandler.generate_response(msg)
                        print(f"🤖 AI回复：{ai_response}")
                        self.send_wechat_message(ai_response)
                        print("-" * 40)

                time.sleep(check_interval)
            except Exception as e:
                print(f"❌ 监控循环出错：{str(e)}")
                time.sleep(check_interval)

    def _handle_user_input(self):
        """处理用户手动输入命令"""
        while self.running:
            try:
                user_input = input("\n请输入命令（输入help查看帮助）：").strip()
                if not user_input:
                    continue

                if user_input.lower() == 'quit':
                    self.running = False
                    print("\n🛑 监控已停止")
                    break
                elif user_input.lower() == 'calibrate':
                    self.calibrate_positions()
                elif user_input.lower() == 'history':
                    self.show_message_history()
                elif user_input.lower() == 'test_ocr':
                    self._test_ocr()
                elif user_input.lower() == 'help':
                    self._show_help()
                else:
                    # 手动发送消息（可选功能）
                    confirm = input(f"是否手动发送消息给{self.contact_name}？(y/n)：").strip().lower()
                    if confirm == 'y':
                        self.send_wechat_message(user_input)
            except KeyboardInterrupt:
                self.running = False
                print("\n🛑 监控已停止")
                break
            except Exception as e:
                print(f"❌ 处理命令失败：{str(e)}")

    def _test_ocr(self):
        """测试OCR识别功能"""
        print("\n=== OCR识别测试 ===")
        image = self._capture_message_area()
        if image is not None:
            text = pytesseract.image_to_string(image, config=self.ocr_config)
            cleaned_text = self._clean_ocr_text(text)
            print("原始识别结果：")
            print(text if text else "未识别到文本")
            print("\n清理后结果：")
            print(cleaned_text if cleaned_text else "未识别到有效文本")
        else:
            print("❌ 截图失败，无法测试OCR")

    def _show_help(self):
        """显示帮助信息"""
        print("\n=== 帮助信息 ===")
        print("quit      - 退出监控程序")
        print("calibrate - 校准微信窗口坐标（首次使用必须执行）")
        print("history   - 查看消息交互历史")
        print("test_ocr  - 测试OCR识别功能是否正常")
        print("help      - 显示此帮助信息")
        print("其他输入  - 手动发送消息给监控对象（需确认）")


# ====================== 主程序入口 ======================
if __name__ == "__main__":
    print("=" * 60)
    print("          微信AI自动回复监控器 v1.0")
    print("=" * 60)
    print("功能说明：")
    print("1. 监控指定微信联系人的新消息")
    print("2. 自动将新消息发送给AI模型生成回复")
    print("3. 自动将AI回复发送回微信联系人")
    print("4. 支持坐标校准、消息历史查看等功能")
    print("=" * 60)

    # 输入监控联系人名称
    contact_name = input("请输入要监控的微信联系人名称：").strip()
    if not contact_name:
        contact_name = "吴彬"  # 默认联系人（可修改）
        print(f"未输入联系人名称，使用默认值：{contact_name}")

    # 创建监控实例
    monitor = WeChatAIMonitor(contact_name)

    # 首次使用建议校准坐标
    if input("是否需要校准微信坐标？(y/n，首次使用建议y)：").strip().lower() == 'y':
        monitor.calibrate_positions()

    # 启动监控
    try:
        monitor.start_monitoring(check_interval=3)  # 3秒检查一次新消息（可调整）
    except Exception as e:
        print(f"\n❌ 程序启动失败：{str(e)}")