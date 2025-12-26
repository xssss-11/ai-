# import os
# import time
# import numpy as np
# import pandas as pd
# import uiautomation as auto
# from uiautomation import WindowControl


# # ================== 配置区（按需修改） ==================
# TARGET_CONTACT = '水果巨亨'  # 改成你要自动回复的联系人/群名
# CSV_PATH = os.path.join('qwen2.5', '回复数据.csv')  # 你的关键词回复表
# FALLBACK_REPLY = '不知道你在说什么'
# POLL_INTERVAL = 0.6         # 轮询间隔
# GLOBAL_TIMEOUT = 30         # 全局查找超时（秒）
# # =======================================================


# def load_reply_table(path: str) -> pd.DataFrame:
#     """读取关键词-回复内容表，容错：不存在/空文件/编码/缺列。"""
#     if not os.path.exists(path):
#         print(f'[错误] 找不到CSV：{os.path.abspath(path)}')
#         return pd.DataFrame(columns=['关键词', '回复内容'])

#     if os.path.getsize(path) == 0:
#         print(f'[错误] CSV是空文件：{os.path.abspath(path)}')
#         return pd.DataFrame(columns=['关键词', '回复内容'])

#     try:
#         df = pd.read_csv(path, encoding='utf-8')
#     except pd.errors.EmptyDataError:
#         print(f'[错误] CSV没有可解析的列：{os.path.abspath(path)}')
#         return pd.DataFrame(columns=['关键词', '回复内容'])
#     except UnicodeDecodeError:
#         # 有些人用 Excel 保存成 GBK/ANSI
#         try:
#             df = pd.read_csv(path, encoding='gbk')
#             print('[提示] CSV 使用 gbk 编码读取成功（utf-8 失败）')
#         except Exception as e:
#             print(f'[错误] CSV读取失败：{e}')
#             return pd.DataFrame(columns=['关键词', '回复内容'])
#     except Exception as e:
#         print(f'[错误] CSV读取失败：{e}')
#         return pd.DataFrame(columns=['关键词', '回复内容'])

#     df.columns = [str(c).strip() for c in df.columns]
#     need = {'关键词', '回复内容'}
#     if not need.issubset(set(df.columns)):
#         print(f'[错误] CSV缺少列：需要 {need}，实际 {set(df.columns)}')
#         return pd.DataFrame(columns=['关键词', '回复内容'])

#     df['关键词'] = df['关键词'].astype(str).fillna('').str.strip()
#     df['回复内容'] = df['回复内容'].astype(str).fillna('').str.strip()
#     df = df[(df['关键词'] != '') & (df['回复内容'] != '')].copy()

#     print(f'[OK] 回复规则加载成功：{len(df)} 条')
#     return df


# def pick_reply(df: pd.DataFrame, incoming: str) -> str | None:
#     """匹配关键词，返回第一条匹配的回复。"""
#     if df.empty:
#         return None
#     incoming = incoming or ''
#     matches = df[df['关键词'].apply(lambda k: k in incoming)]
#     if matches.empty:
#         return None
#     return matches.iloc[0]['回复内容']


# def find_wechat_main_window() -> auto.Control:
#     """兼容旧版：不用 Wait()；用 Exists 轮询。"""
#     wx = WindowControl(Name='微信', searchDepth=1)

#     for _ in range(GLOBAL_TIMEOUT):
#         try:
#             if wx.Exists(0, 0):
#                 break
#         except Exception:
#             pass
#         time.sleep(1)
#     else:
#         raise RuntimeError('未找到微信主窗口：请先打开微信并保持在前台')

#     # 有些版本有 SwitchToThisWindow，有些没有——都不强依赖
#     try:
#         wx.SwitchToThisWindow()
#     except Exception:
#         pass
#     try:
#         wx.SetFocus()
#     except Exception:
#         pass

#     return wx


# def _collect_candidates(root: auto.Control) -> list[auto.Control]:
#     """收集候选控件：List/Pane/Custom，多找一层。"""
#     candidates = []
#     try:
#         for c in root.GetChildren():
#             if c.ControlTypeName in ('ListControl', 'PaneControl', 'CustomControl'):
#                 candidates.append(c)
#     except Exception:
#         pass

#     try:
#         for p in root.GetChildren():
#             try:
#                 for c in p.GetChildren():
#                     if c.ControlTypeName in ('ListControl', 'PaneControl', 'CustomControl'):
#                         candidates.append(c)
#             except Exception:
#                 pass
#     except Exception:
#         pass

#     return candidates


# def find_conversation_container(wx):
#     candidates = _collect_candidates(wx)

#     def score(c):
#         name = (c.Name or '')
#         s = 0
#         if c.ControlTypeName == 'ListControl':
#             s += 5
#         if any(k in name for k in ['会话', '聊天', 'Chats', 'Chat']):
#             s += 10
#         if name.strip() == '':
#             s -= 1
#         return s

#     candidates.sort(key=score, reverse=True)

#     for c in candidates:
#         try:
#             items = c.GetChildren()
#             if len(items) >= 3:
#                 named = sum(
#                     1 for x in items[:10]
#                     if (x.Name or '').strip() != ''
#                 )
#                 if named >= 1:
#                     print(
#                         f'[OK] 会话容器：Type={c.ControlTypeName}, '
#                         f'Name="{c.Name}", 子项={len(items)}'
#                     )
#                     return c
#         except Exception:
#             # ⚠️ 这一行就是你缺的
#             continue

#     # 兜底方案
#     try:
#         c = wx.ListControl(Name='会话')
#         _ = c.GetChildren()
#         print('[OK] 会话容器：使用 wx.ListControl(Name="会话") 兜底成功')
#         return c
#     except Exception:
#         pass

#     raise LookupError('未能定位会话列表容器')

# def open_chat_by_name(conv_container: auto.Control, name: str) -> bool:
#     """在会话列表中点击打开指定会话。"""
#     try:
#         conversations = conv_container.GetChildren()
#     except Exception:
#         return False

#     for item in conversations:
#         if (item.Name or '').strip() == name:
#             try:
#                 item.Click(simulateMove=False)
#             except Exception:
#                 try:
#                     item.Click()
#                 except Exception:
#                     return False
#             return True
#     return False


# def get_message_list(wx: auto.Control) -> list[auto.Control]:
#     """尽量获取消息列表（先按 Name='消息'，失败再兜底找最大的 ListControl）。"""
#     try:
#         return wx.ListControl(Name='消息').GetChildren()
#     except Exception:
#         pass

#     # 兜底：找子项最多的 ListControl 当消息列表
#     lists = []
#     try:
#         for c in _collect_candidates(wx):
#             if c.ControlTypeName == 'ListControl':
#                 lists.append(c)
#     except Exception:
#         pass

#     best = None
#     best_n = -1
#     for lc in lists:
#         try:
#             n = len(lc.GetChildren())
#             if n > best_n:
#                 best_n = n
#                 best = lc
#         except Exception:
#             continue

#     if best is None:
#         return []
#     try:
#         return best.GetChildren()
#     except Exception:
#         return []


# def send_text(wx: auto.Control, text: str):
#     """发送文本（支持 {br} 换行标记）。"""
#     text = (text or '').replace('{br}', '{Shift}{Enter}')
#     wx.SendKeys(text, waitTime=0)
#     wx.SendKeys('{Enter}', waitTime=0.2)

# def dump_tree(root: auto.Control, max_depth=6, depth=0):
#     if depth > max_depth:
#         return
#     try:
#         r = root.BoundingRectangle
#         rect = f'({r.left},{r.top},{r.right},{r.bottom})'
#     except Exception:
#         rect = '(?)'
#     try:
#         print('  ' * depth + f'- {root.ControlTypeName}  Name="{root.Name}"  AutoId="{root.AutomationId}"  Rect={rect}')
#     except Exception:
#         print('  ' * depth + f'- {root.ControlTypeName}  Rect={rect}')

#     try:
#         for ch in root.GetChildren():
#             dump_tree(ch, max_depth=max_depth, depth=depth+1)
#     except Exception:
#         pass


# def main():
#     auto.SetGlobalSearchTimeout(GLOBAL_TIMEOUT)

#     df = load_reply_table(CSV_PATH)
#     wx = find_wechat_main_window()
#     dump_tree(wx, max_depth=6)
#     conv_container = find_conversation_container(wx)

#     if not open_chat_by_name(conv_container, TARGET_CONTACT):
#         print(f'[错误] 会话列表里找不到：{TARGET_CONTACT}（可能不在可见区域/名称不一致）')
#         return

#     time.sleep(0.3)
#     msg_list = get_message_list(wx)
#     jilu_num = len(msg_list)
#     print(f'[OK] 已打开会话【{TARGET_CONTACT}】，原本有 {jilu_num} 条消息')

#     while True:
#         try:
#             # 每轮都刷新会话列表/消息列表，避免拿到旧控件
#             open_chat_by_name(conv_container, TARGET_CONTACT)

#             message_list = get_message_list(wx)
#             cur_num = len(message_list)
#             new_msg_num = cur_num - jilu_num

#             if new_msg_num > 0:
#                 print(f'有 {new_msg_num} 条新消息：')

#                 for i in range(jilu_num, cur_num):
#                     every_msg = message_list[i].Name
#                     print(f'新消息[{i + 1}]：{every_msg}')

#                     reply = pick_reply(df, every_msg)
#                     if not reply:
#                         reply = FALLBACK_REPLY

#                     print(f'回复：{reply}')
#                     send_text(wx, reply)

#                 # 更新记录数（用当前消息数即可，不要 +1）
#                 jilu_num = cur_num
#                 print(f'现在一共有 {jilu_num} 条消息')
#             else:
#                 print('没有新消息')

#             time.sleep(POLL_INTERVAL)

#         except KeyboardInterrupt:
#             print('已退出（KeyboardInterrupt）')
#             break
#         except Exception as e:
#             print(f'[WARN] 循环异常：{e}')
#             time.sleep(1.0)
#             # 尝试重绑窗口和容器
#             try:
#                 wx = find_wechat_main_window()
#                 conv_container = find_conversation_container(wx)
#             except Exception as e2:
#                 print(f'[WARN] 重绑定失败：{e2}')
#                 time.sleep(2.0)


# if __name__ == '__main__':
#     main()

# -*- coding: utf-8 -*-
import os
import re
import time
import pandas as pd
import uiautomation as auto
from uiautomation import WindowControl

# ============== 配置区 ==============
CSV_PATH = os.path.join('qwen2.5', '回复数据.csv')  # 关键词回复表
FALLBACK_REPLY = '不知道你在说什么'
POLL_INTERVAL = 1.0         # 轮询间隔（秒）
GLOBAL_TIMEOUT = 30         # 等待微信窗口出现（秒）
# ===================================


def get_clipboard_text() -> str:
    """用 tkinter 读取剪贴板（避免额外依赖）。"""
    try:
        import tkinter as tk
        r = tk.Tk()
        r.withdraw()
        text = r.clipboard_get()
        r.destroy()
        return text
    except Exception:
        return ""


def load_reply_table(path: str) -> pd.DataFrame:
    """读取关键词-回复内容表，容错：不存在/空文件/编码/缺列。"""
    if not os.path.exists(path):
        print(f'[错误] 找不到CSV：{os.path.abspath(path)}')
        return pd.DataFrame(columns=['关键词', '回复内容'])

    if os.path.getsize(path) == 0:
        print(f'[错误] CSV是空文件：{os.path.abspath(path)}')
        return pd.DataFrame(columns=['关键词', '回复内容'])

    try:
        df = pd.read_csv(path, encoding='utf-8')
    except UnicodeDecodeError:
        df = pd.read_csv(path, encoding='gbk')
        print('[提示] CSV 使用 gbk 编码读取成功（utf-8 失败）')
    except Exception as e:
        print(f'[错误] 读取CSV失败：{e}')
        return pd.DataFrame(columns=['关键词', '回复内容'])

    df.columns = [str(c).strip() for c in df.columns]
    need = {'关键词', '回复内容'}
    if not need.issubset(set(df.columns)):
        print(f'[错误] CSV缺少列：需要 {need}，实际 {set(df.columns)}')
        return pd.DataFrame(columns=['关键词', '回复内容'])

    df['关键词'] = df['关键词'].astype(str).fillna('').str.strip()
    df['回复内容'] = df['回复内容'].astype(str).fillna('').str.strip()
    df = df[(df['关键词'] != '') & (df['回复内容'] != '')].copy()

    print(f'[OK] 回复规则加载成功：{len(df)} 条')
    return df


def pick_reply(df: pd.DataFrame, incoming: str):
    """匹配关键词，返回第一条匹配回复；否则 None。"""
    if df.empty:
        return None
    incoming = incoming or ''
    m = df[df['关键词'].apply(lambda k: k in incoming)]
    if m.empty:
        return None
    return m.iloc[0]['回复内容']


def find_wechat_main_window():
    """兼容旧版：不用 Wait()；使用 Exists 轮询等待。"""
    wx = WindowControl(Name='微信', searchDepth=1)
    for _ in range(GLOBAL_TIMEOUT):
        try:
            if wx.Exists(0, 0):
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        raise RuntimeError('未找到微信主窗口：请先打开微信并保持在前台')

    try:
        wx.SwitchToThisWindow()
    except Exception:
        pass
    try:
        wx.SetFocus()
    except Exception:
        pass

    return wx


def click_message_area(wx):
    """
    点击右侧消息区，让 Ctrl+A/Ctrl+C 作用在消息区而不是输入框。
    用窗口矩形算一个“消息区中间偏上”的坐标点击。
    """
    r = wx.BoundingRectangle
    # 右侧区域大概在窗口右半边；y 取 30% 高度
    x = int(r.left + (r.width() * 0.70))
    y = int(r.top + (r.height() * 0.30))
    auto.Click(x, y)


def click_input_area(wx):
    """
    点击右侧输入框区域，用窗口矩形算一个“底部偏右”的坐标点击。
    """
    r = wx.BoundingRectangle
    x = int(r.left + (r.width() * 0.70))
    y = int(r.top + (r.height() * 0.90))
    auto.Click(x, y)


def copy_chat_to_clipboard(wx) -> str:
    """
    复制当前聊天区内容到剪贴板：
    1) 点消息区
    2) Ctrl+A
    3) Ctrl+C
    """
    try:
        wx.SetFocus()
    except Exception:
        pass

    click_message_area(wx)
    time.sleep(0.05)

    # 全选 + 复制
    wx.SendKeys('{Ctrl}a', waitTime=0)
    time.sleep(0.05)
    wx.SendKeys('{Ctrl}c', waitTime=0)

    # 给剪贴板一点时间
    time.sleep(0.15)
    return get_clipboard_text()


_time_line_re = re.compile(r'^\d{1,2}:\d{2}$|^\d{4}-\d{1,2}-\d{1,2}$|^昨天|^星期|^刚刚|^\d+\s*分钟前')


def extract_last_message(chat_text: str) -> str:
    """
    从复制出来的大段文本里，尽量抽取“最后一条消息内容”。
    这是启发式：不同微信版本复制格式略有差异。
    """
    if not chat_text:
        return ""

    lines = [l.strip() for l in chat_text.splitlines()]
    lines = [l for l in lines if l]  # 去空行

    if not lines:
        return ""

    # 过滤掉像时间戳的行
    cleaned = []
    for l in lines:
        if _time_line_re.search(l):
            continue
        cleaned.append(l)

    if not cleaned:
        cleaned = lines

    # 从末尾往前找一个“更像消息”的行
    # 过滤一些常见非消息行（你可按自己的复制格式继续加）
    for i in range(len(cleaned) - 1, -1, -1):
        l = cleaned[i]

        # 很多情况下“我:”或“你:”会出现在复制内容里，尽量避免把自己发的当成新消息
        if l.startswith(('我:', '我：', '你:', '你：')):
            # 如果是我发的，继续往前找
            if l.startswith(('我:', '我：')):
                continue
            # “你:”通常是对方消息，取冒号后面
            return l.split(':', 1)[-1].split('：', 1)[-1].strip()

        # 过滤“已读/撤回/图片/文件”等系统词（可按需扩展）
        if any(k in l for k in ['撤回了一条消息', '[图片]', '[文件]', '文件传输助手', '公众号']):
            continue

        return l

    return cleaned[-1]


def send_reply(wx, text: str):
    """点击输入框并发送。"""
    click_input_area(wx)
    time.sleep(0.05)

    # 支持 {br} 换行
    text = (text or '').replace('{br}', '{Shift}{Enter}')
    wx.SendKeys(text, waitTime=0)
    wx.SendKeys('{Enter}', waitTime=0.2)


def main():
    auto.SetGlobalSearchTimeout(GLOBAL_TIMEOUT)

    df = load_reply_table(CSV_PATH)
    wx = find_wechat_main_window()

    print('[提示] 请确保你已经手动打开目标聊天窗口，并保持不切换。')
    print('[提示] 现在开始监听当前聊天的新消息……')

    last_seen = ""  # 记录上一次看到的“最后一条消息”

    while True:
        try:
            chat_text = copy_chat_to_clipboard(wx)
            last_msg = extract_last_message(chat_text)

            if not last_msg:
                time.sleep(POLL_INTERVAL)
                continue

            # 第一次初始化，不回复
            if last_seen == "":
                last_seen = last_msg
                print(f'[INIT] 当前最后一条消息：{last_seen}')
                time.sleep(POLL_INTERVAL)
                continue

            # 有变化：认为出现了新消息（注意：如果你自己发消息也会变化，所以做了简单过滤）
            if last_msg != last_seen:
                print(f'[NEW] {last_msg}')
                reply = pick_reply(df, last_msg) or FALLBACK_REPLY
                print(f'[REPLY] {reply}')
                send_reply(wx, reply)
                last_seen = last_msg

            time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            print('已退出（KeyboardInterrupt）')
            break
        except Exception as e:
            print(f'[WARN] 运行异常：{e}')
            time.sleep(1.0)
            # 尝试重绑窗口
            try:
                wx = find_wechat_main_window()
            except Exception:
                pass


if __name__ == '__main__':
    main()
