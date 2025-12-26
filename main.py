# # main.py
# from fastapi import FastAPI, Request
# from fastapi.responses import PlainTextResponse
# import hashlib
# import base64
# import struct
# import time
# import xml.etree.ElementTree as ET
# import requests

# from Cryptodome.Cipher import AES
# from Cryptodome.Util.Padding import unpad

# app = FastAPI()

# # ====== 你后台配置的三项（已验证能校验通过）======
# TOKEN = "mytoken1"
# ENCODING_AES_KEY = "3BYVsph5dYs1n7ritLRdkhNVmAyLWL2XNGJalzvuAUA"
# CORP_ID = "ww08fa82652dc0df6a"

# # ====== 自建应用参数（需要你补上）======
# AGENT_ID = 1000002              # 管理后台-应用-AgentId
# SECRET = "BnSaTo7Mz4udYzb1nvWcWsQ7M4bXiCSRr-NnCV4SX_Q"        # 管理后台-应用-Secret

# AES_KEY = base64.b64decode(ENCODING_AES_KEY + "=")

# # access_token 缓存
# _access_token = None
# _access_token_expire_at = 0


# def sha1_signature(token: str, timestamp: str, nonce: str, encrypt: str) -> str:
#     s = "".join(sorted([token, timestamp, nonce, encrypt]))
#     return hashlib.sha1(s.encode()).hexdigest()


# def _b64decode_with_padding(s: str) -> bytes:
#     # 极少数情况下 querystring 会把 '+' 变空格，先兜底修正
#     s = s.replace(" ", "+")
#     s += "=" * ((4 - len(s) % 4) % 4)
#     return base64.b64decode(s)


# def aes_decrypt(encrypt: str) -> str:
#     cipher_data = _b64decode_with_padding(encrypt)
#     cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_KEY[:16])
#     plain = cipher.decrypt(cipher_data)
#     # 企业微信 PKCS7 padding：block_size=32
#     plain = unpad(plain, 32, style="pkcs7")

#     if len(plain) < 16 + 4:
#         raise ValueError(f"plain too short: {len(plain)}")

#     content = plain[16:]
#     msg_len = struct.unpack("!I", content[:4])[0]

#     if len(content) < 4 + msg_len:
#         raise ValueError(f"content too short: content={len(content)} msg_len={msg_len}")

#     msg = content[4:4 + msg_len]
#     corp = content[4 + msg_len:].decode("utf-8", errors="ignore")

#     if corp != CORP_ID:
#         raise ValueError(f"CorpID mismatch: got={corp} expect={CORP_ID}")

#     return msg.decode("utf-8", errors="ignore")

# import os
# from fastapi.responses import Response
# from Cryptodome.Util.Padding import pad  # 你已有 unpad，再加 pad

# def aes_encrypt(plain_text: str) -> str:
#     """
#     企业微信加密结构：
#     random(16) + msg_len(4) + msg + corpId
#     然后 PKCS7(32) padding，再 AES-CBC 加密，最后 base64 输出
#     """
#     msg = plain_text.encode("utf-8")
#     random_16 = os.urandom(16)
#     msg_len = struct.pack("!I", len(msg))
#     corp = CORP_ID.encode("utf-8")

#     raw = random_16 + msg_len + msg + corp
#     raw = pad(raw, 32, style="pkcs7")

#     cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_KEY[:16])
#     encrypted = cipher.encrypt(raw)
#     return base64.b64encode(encrypted).decode("utf-8")


# def build_plain_text_reply(to_user: str, from_user: str, content: str) -> str:
#     """
#     明文回复 XML（注意：ToUserName=对方；FromUserName=本应用）
#     """
#     now = int(time.time())
#     # 用 CDATA 防止特殊字符破坏 XML
#     return f"""<xml>
# <ToUserName><![CDATA[{to_user}]]></ToUserName>
# <FromUserName><![CDATA[{from_user}]]></FromUserName>
# <CreateTime>{now}</CreateTime>
# <MsgType><![CDATA[text]]></MsgType>
# <Content><![CDATA[{content}]]></Content>
# </xml>"""


# def build_encrypted_reply_xml(encrypt: str, timestamp: str, nonce: str) -> str:
#     """
#     被动回复的外层加密 XML
#     """
#     signature = sha1_signature(TOKEN, timestamp, nonce, encrypt)
#     return f"""<xml>
# <Encrypt><![CDATA[{encrypt}]]></Encrypt>
# <MsgSignature><![CDATA[{signature}]]></MsgSignature>
# <TimeStamp>{timestamp}</TimeStamp>
# <Nonce><![CDATA[{nonce}]]></Nonce>
# </xml>"""



# def get_access_token() -> str:
#     global _access_token, _access_token_expire_at

#     now = int(time.time())
#     if _access_token and now < _access_token_expire_at - 60:
#         return _access_token

#     url = "https://qyapi.weixin.qq.com/cgi-bin/gettoken"
#     resp = requests.get(url, params={"corpid": CORP_ID, "corpsecret": SECRET}, timeout=10).json()
#     if resp.get("errcode") != 0:
#         raise RuntimeError(f"gettoken failed: {resp}")

#     _access_token = resp["access_token"]
#     expires_in = int(resp.get("expires_in", 7200))
#     _access_token_expire_at = now + expires_in
#     return _access_token


# def send_text(to_user: str, text: str):
#     token = get_access_token()
#     url = f"https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={token}"
#     payload = {
#         "touser": to_user,
#         "msgtype": "text",
#         "agentid": AGENT_ID,
#         "text": {"content": text},
#         "safe": 0
#     }
#     resp = requests.post(url, json=payload, timeout=10).json()
#     if resp.get("errcode") != 0:
#         raise RuntimeError(f"send_text failed: {resp}")


# def invoke_model(user_text: str) -> str:
#     # TODO：把这里替换成你 LLaMA-Factory/Qwen LoRA 的推理调用
#     return f"收到：{user_text}"


# def parse_plain_xml(plain_xml: str) -> dict:
#     """
#     解密后的 plain_xml 是一段标准 XML，常用字段：
#     ToUserName / FromUserName / CreateTime / MsgType / Content / MsgId
#     """
#     root = ET.fromstring(plain_xml)
#     def get(tag: str):
#         node = root.find(tag)
#         return node.text if node is not None else None

#     return {
#         "to_user": get("ToUserName"),
#         "from_user": get("FromUserName"),
#         "create_time": get("CreateTime"),
#         "msg_type": get("MsgType"),
#         "content": get("Content"),
#         "msg_id": get("MsgId"),
#         "event": get("Event"),
#     }


# @app.post("/wecom/callback")
# async def recv_msg(req: Request):
#     qp = req.query_params
#     msg_signature = qp.get("msg_signature", "")
#     timestamp = qp.get("timestamp", "")
#     nonce = qp.get("nonce", "")

#     body = await req.body()

#     # 1) 取 Encrypt
#     try:
#         outer = ET.fromstring(body)
#         enc_node = outer.find("Encrypt")
#         if enc_node is None or not enc_node.text:
#             return PlainTextResponse("no Encrypt", status_code=400)
#         encrypt = enc_node.text.strip()
#     except Exception as e:
#         return PlainTextResponse(f"bad xml: {e}", status_code=400)

#     # 2) 校验签名
#     signature = sha1_signature(TOKEN, timestamp, nonce, encrypt)
#     if signature != msg_signature:
#         return PlainTextResponse("invalid signature", status_code=403)

#     # 3) 解密明文 XML
#     try:
#         plain_xml = aes_decrypt(encrypt)
#         msg = parse_plain_xml(plain_xml)
#     except Exception as e:
#         import traceback
#         traceback.print_exc()
#         return PlainTextResponse(f"decrypt/parse error: {e}", status_code=500)

#     # 4) 只处理文本消息；其他直接 success
#     if msg.get("msg_type") != "text" or not msg.get("content"):
#         return PlainTextResponse("success")

#     user_text = msg["content"].strip()

#     # 5) 调用你的 LoRA
#     try:
#         reply_text = invoke_model(user_text)
#         if not reply_text:
#             return PlainTextResponse("success")
#     except Exception as e:
#         import traceback
#         traceback.print_exc()
#         return PlainTextResponse(f"model error: {e}", status_code=500)

#     # 6) 构造“明文回复XML”并加密回包
#     try:
#         # 明文里：To=对方(FromUserName)，From=我方(ToUserName)
#         plain_reply = build_plain_text_reply(
#             to_user=msg["from_user"],
#             from_user=msg["to_user"],
#             content=reply_text
#         )
#         encrypt_reply = aes_encrypt(plain_reply)

#         # 被动回复用请求的 timestamp/nonce 也可以；也可以自己生成
#         ts = str(int(time.time()))
#         reply_nonce = nonce or str(int(time.time() * 1000))

#         encrypted_xml = build_encrypted_reply_xml(encrypt_reply, ts, reply_nonce)

#         return Response(content=encrypted_xml, media_type="application/xml")
#     except Exception as e:
#         import traceback
#         traceback.print_exc()
#         return PlainTextResponse(f"reply encrypt error: {e}", status_code=500)



# @app.post("/wecom/callback")
# async def recv_msg(req: Request):
#     """
#     企业微信会 POST 一个 XML，结构大致为：
#     <xml>
#       <ToUserName><![CDATA[...]]></ToUserName>
#       <Encrypt><![CDATA[...]]></Encrypt>
#       ...
#     </xml>

#     签名校验：用 Encrypt 字段参与 sha1
#     解密：aes_decrypt(Encrypt) 得到明文 XML，再解析
#     """
#     # 1) 取 query 参数（用于签名校验）
#     qp = req.query_params
#     msg_signature = qp.get("msg_signature", "")
#     timestamp = qp.get("timestamp", "")
#     nonce = qp.get("nonce", "")

#     # 2) 读取 POST body（XML）
#     body = await req.body()
#     try:
#         outer = ET.fromstring(body)
#         enc_node = outer.find("Encrypt")
#         if enc_node is None or not enc_node.text:
#             return PlainTextResponse("no Encrypt", status_code=400)
#         encrypt = enc_node.text.strip()
#     except Exception as e:
#         return PlainTextResponse(f"bad xml: {e}", status_code=400)

#     # 3) 校验签名（注意这里用 encrypt）
#     signature = sha1_signature(TOKEN, timestamp, nonce, encrypt)
#     if signature != msg_signature:
#         return PlainTextResponse("invalid signature", status_code=403)

#     # 4) 解密得到明文 XML
#     try:
#         plain_xml = aes_decrypt(encrypt)
#     except Exception as e:
#         import traceback
#         traceback.print_exc()
#         return PlainTextResponse(f"decrypt error: {e}", status_code=500)

#     # 5) 解析明文消息
#     try:
#         msg = parse_plain_xml(plain_xml)
#     except Exception as e:
#         return PlainTextResponse(f"parse plain xml error: {e}", status_code=500)

#     # 6) 处理消息：这里只演示 text，其他类型先忽略
#     try:
#         if msg["msg_type"] == "text" and msg["content"]:
#             user_text = msg["content"].strip()
#             reply = invoke_model(user_text)
#             # from_user 是“发送者userid/成员id”，回给他
#             send_text(msg["from_user"], reply)

#         # 重要：企业微信要求你快速返回 success，否则会重试
#         return PlainTextResponse("success")
#     except Exception as e:
#         import traceback
#         traceback.print_exc()
#         return PlainTextResponse(f"handler error: {e}", status_code=500)


# main.py
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, Response

import os
import time
import hashlib
import base64
import struct
import xml.etree.ElementTree as ET
from typing import Optional, Dict

import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
from accelerate import Accelerator

from Cryptodome.Cipher import AES
from Cryptodome.Util.Padding import unpad, pad


app = FastAPI()

# =========================
# 企业微信回调配置（你已跑通）
# =========================
TOKEN = "mytoken1"  # 与企业微信后台一致
ENCODING_AES_KEY = "3BYVsph5dYs1n7ritLRdkhNVmAyLWL2XNGJalzvuAUA"
CORP_ID = "ww08fa82652dc0df6a"

AES_KEY = base64.b64decode(ENCODING_AES_KEY + "=")  # 必须 32 bytes

# =========================
# LoRA 模型配置（复用你原来的）
# =========================
MODEL_DIR = os.getenv("MODEL_DIR", r"D:\enve\qwen2.5\lora_out_1encp")
OFFLOAD_DIR = os.getenv("OFFLOAD_DIR", r"D:\enve\qwen2.5\offload")
SYSTEM_PROMPT = os.getenv("SYSTEM_PROMPT", "你是一个名为沐雪的可爱AI女孩子")

# 生成参数（可以用环境变量覆盖）
MAX_NEW_TOKENS = int(os.getenv("MAX_NEW_TOKENS", "128"))  # 建议先小一点，保证回调不超时
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.24"))
TOP_P = float(os.getenv("TOP_P", "0.6"))
TOP_K = int(os.getenv("TOP_K", "8"))
REPETITION_PENALTY = float(os.getenv("REPETITION_PENALTY", "1.15"))

# =========================
# 简单去重（防重试重复回复）
# =========================
_seen_msg: Dict[str, float] = {}
SEEN_TTL_SEC = 120  # 2分钟足够覆盖企业微信重试窗口


def _seen_cleanup(now: float):
    dead = [k for k, t in _seen_msg.items() if now - t > SEEN_TTL_SEC]
    for k in dead:
        _seen_msg.pop(k, None)


# =========================
# 你原来的 AIModelHandler（精简并保留核心）
# =========================
AI_MODEL = None
AI_TOKENIZER = None
AI_GENERATOR = None


class AIModelHandler:
    """AI 模型加载和推理（全局只加载一次）"""

    @staticmethod
    def load_model() -> bool:
        global AI_MODEL, AI_TOKENIZER, AI_GENERATOR

        if AI_MODEL is not None and AI_TOKENIZER is not None and AI_GENERATOR is not None:
            print("AI模型已加载，无需重复初始化")
            return True

        try:
            if not os.path.exists(OFFLOAD_DIR):
                os.makedirs(OFFLOAD_DIR, exist_ok=True)

            accelerator = Accelerator()

            print(f"正在加载AI模型（路径：{MODEL_DIR}）...")
            AI_TOKENIZER = AutoTokenizer.from_pretrained(
                MODEL_DIR,
                trust_remote_code=True,
                local_files_only=True,
                use_fast=True
            )
            if AI_TOKENIZER.pad_token is None:
                AI_TOKENIZER.pad_token = AI_TOKENIZER.eos_token

            AI_MODEL = AutoModelForCausalLM.from_pretrained(
                MODEL_DIR,
                trust_remote_code=True,
                local_files_only=True,
                device_map="auto",
                torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            )

            AI_GENERATOR = pipeline("text-generation", model=AI_MODEL, tokenizer=AI_TOKENIZER)

            # accelerator.prepare 在某些 pipeline 场景不总是必要，但你原逻辑有，就保留
            AI_MODEL, AI_GENERATOR = accelerator.prepare(AI_MODEL, AI_GENERATOR)

            print("✅ AI模型加载成功！")
            return True
        except Exception as e:
            print(f"❌ AI模型加载失败：{str(e)}")
            return False

    @staticmethod
    def generate_response(user_input: str, system_prompt: str = SYSTEM_PROMPT) -> str:
        if AI_GENERATOR is None:
            return "模型未初始化，暂时无法回复～"

        try:
            conversation = f"System: {system_prompt}\nUser: {user_input}\nAssistant: "
            output = AI_GENERATOR(
                conversation,
                max_new_tokens=MAX_NEW_TOKENS,
                truncation=True,
                num_return_sequences=1,
                temperature=TEMPERATURE,
                top_p=TOP_P,
                top_k=TOP_K,
                repetition_penalty=REPETITION_PENALTY,
                do_sample=True
            )
            resp = output[0]["generated_text"].split("Assistant:")[-1].strip()
            if len(resp) < 3:
                resp = "我收到你的消息啦～ 但我需要再想想怎么回😊"
            return resp
        except Exception as e:
            print(f"❌ AI生成回复失败：{str(e)}")
            return "不好意思呀，我现在有点忙，稍后回复你～"


@app.on_event("startup")
def _startup():
    ok = AIModelHandler.load_model()
    if not ok:
        # 不中断服务也行，但你要模型就让它直接失败更直观
        raise RuntimeError("AI model load failed")


# =========================
# 企业微信：签名 / 解密 / 加密
# =========================
def sha1_signature(token: str, timestamp: str, nonce: str, encrypt: str) -> str:
    s = "".join(sorted([token, timestamp, nonce, encrypt]))
    return hashlib.sha1(s.encode()).hexdigest()


def _b64decode_with_padding(s: str) -> bytes:
    # 极少数情况下 querystring 会把 '+' 变空格，先兜底修正
    s = s.replace(" ", "+")
    s += "=" * ((4 - len(s) % 4) % 4)
    return base64.b64decode(s)


def aes_decrypt(encrypt: str) -> str:
    cipher_data = _b64decode_with_padding(encrypt)
    cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_KEY[:16])
    plain = cipher.decrypt(cipher_data)
    plain = unpad(plain, 32, style="pkcs7")

    if len(plain) < 16 + 4:
        raise ValueError(f"plain too short: {len(plain)}")

    content = plain[16:]
    msg_len = struct.unpack("!I", content[:4])[0]
    if len(content) < 4 + msg_len:
        raise ValueError(f"content too short: content={len(content)} msg_len={msg_len}")

    msg = content[4:4 + msg_len]
    corp = content[4 + msg_len:].decode("utf-8", errors="ignore")
    if corp != CORP_ID:
        raise ValueError(f"CorpID mismatch: got={corp} expect={CORP_ID}")

    return msg.decode("utf-8", errors="ignore")


def aes_encrypt(plain_text: str) -> str:
    msg = plain_text.encode("utf-8")
    random_16 = os.urandom(16)
    msg_len = struct.pack("!I", len(msg))
    corp = CORP_ID.encode("utf-8")

    raw = random_16 + msg_len + msg + corp
    raw = pad(raw, 32, style="pkcs7")

    cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_KEY[:16])
    encrypted = cipher.encrypt(raw)
    return base64.b64encode(encrypted).decode("utf-8")


def build_plain_text_reply(to_user: str, from_user: str, content: str) -> str:
    now = int(time.time())
    return f"""<xml>
<ToUserName><![CDATA[{to_user}]]></ToUserName>
<FromUserName><![CDATA[{from_user}]]></FromUserName>
<CreateTime>{now}</CreateTime>
<MsgType><![CDATA[text]]></MsgType>
<Content><![CDATA[{content}]]></Content>
</xml>"""


def build_encrypted_reply_xml(encrypt: str, timestamp: str, nonce: str) -> str:
    signature = sha1_signature(TOKEN, timestamp, nonce, encrypt)
    return f"""<xml>
<Encrypt><![CDATA[{encrypt}]]></Encrypt>
<MsgSignature><![CDATA[{signature}]]></MsgSignature>
<TimeStamp>{timestamp}</TimeStamp>
<Nonce><![CDATA[{nonce}]]></Nonce>
</xml>"""


def parse_plain_xml(plain_xml: str) -> dict:
    root = ET.fromstring(plain_xml)

    def get(tag: str) -> Optional[str]:
        node = root.find(tag)
        return node.text if node is not None else None

    return {
        "to_user": get("ToUserName"),
        "from_user": get("FromUserName"),
        "create_time": get("CreateTime"),
        "msg_type": get("MsgType"),
        "content": get("Content"),
        "msg_id": get("MsgId"),
        "event": get("Event"),
    }


# =========================
# 回调接口
# =========================
@app.get("/wecom/callback")
def verify(msg_signature: str, timestamp: str, nonce: str, echostr: str):
    signature = sha1_signature(TOKEN, timestamp, nonce, echostr)
    if signature != msg_signature:
        return PlainTextResponse("invalid signature", status_code=403)

    try:
        echo = aes_decrypt(echostr)
        return PlainTextResponse(echo)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return PlainTextResponse(f"decrypt error: {e}", status_code=500)


@app.post("/wecom/callback")
async def recv_msg(req: Request):
    qp = req.query_params
    msg_signature = qp.get("msg_signature", "")
    timestamp = qp.get("timestamp", "")
    nonce = qp.get("nonce", "")

    body = await req.body()

    # 1) 取 Encrypt
    try:
        outer = ET.fromstring(body)
        enc_node = outer.find("Encrypt")
        if enc_node is None or not enc_node.text:
            return PlainTextResponse("no Encrypt", status_code=400)
        encrypt = enc_node.text.strip()
    except Exception as e:
        return PlainTextResponse(f"bad xml: {e}", status_code=400)

    # 2) 校验签名
    signature = sha1_signature(TOKEN, timestamp, nonce, encrypt)
    if signature != msg_signature:
        return PlainTextResponse("invalid signature", status_code=403)

    # 3) 解密 + 解析
    try:
        plain_xml = aes_decrypt(encrypt)
        msg = parse_plain_xml(plain_xml)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return PlainTextResponse(f"decrypt/parse error: {e}", status_code=500)

    # 4) 去重（企业微信会重试）
    now = time.time()
    _seen_cleanup(now)
    msg_id = msg.get("msg_id") or f'{msg.get("from_user")}:{msg.get("create_time")}:{msg.get("content")}'
    if msg_id in _seen_msg:
        return PlainTextResponse("success")
    _seen_msg[msg_id] = now

    # 5) 只处理文本
    if msg.get("msg_type") != "text" or not msg.get("content"):
        return PlainTextResponse("success")

    user_text = msg["content"].strip()

    # 6) 调用模型生成回复（被动回复要求尽快返回）
    try:
        reply_text = AIModelHandler.generate_response(user_text)
        if not reply_text:
            return PlainTextResponse("success")
    except Exception as e:
        import traceback
        traceback.print_exc()
        return PlainTextResponse(f"model error: {e}", status_code=500)

    # 7) 构造明文回复并加密回包
    try:
        plain_reply = build_plain_text_reply(
            to_user=msg["from_user"],  # 对方
            from_user=msg["to_user"],  # 我方应用
            content=reply_text
        )
        encrypt_reply = aes_encrypt(plain_reply)

        ts = str(int(time.time()))
        reply_nonce = nonce or str(int(time.time() * 1000))
        encrypted_xml = build_encrypted_reply_xml(encrypt_reply, ts, reply_nonce)

        return Response(content=encrypted_xml, media_type="application/xml")
    except Exception as e:
        import traceback
        traceback.print_exc()
        return PlainTextResponse(f"reply encrypt error: {e}", status_code=500)
