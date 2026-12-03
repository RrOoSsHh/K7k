import telebot
from telebot import types
import requests
import time
import json
import os
import random
import re
from threading import Thread, Lock
from datetime import datetime, timedelta

# ======================== TOKENS & FILES ========================
TOKEN = "8432459896:AAFCg2jyOnrFISD5PVHHFxBMOuEGPZXCZvo"
bot = telebot.TeleBot(TOKEN)

INFO_TOKEN = "8421239140:AAG1Tv0lU0kBFEklTny-OSO354lVxTXMyLs"
info_bot = telebot.TeleBot(INFO_TOKEN)

OWNERS = [7716872374]  # استبدل بمعرفات المالكين
ALLOWED_USERS_FILE = "allowed_users.json"
ADMINS_FILE = "admins.json"
GIF_URL = "https://images.steamusercontent.com/ugc/931590112193258849/D48DD1A912B1DEB93F69AB81C2DE8563412421E9/?imw=5000&imh=5000&ima=fit&impolicy=Letterbox&imcolor=%23000000&letterbox=false"

active_attacks = {}
stats_lock = Lock()
session_data = {}  # {sessionid: {'csrftoken':..., 'ds_user_id':..., 'rur':...}}
user_states = {}   # لتخزين بيانات المستخدم أثناء إعداد الهجوم

# ======================== LOAD/SAVE USERS & ADMINS ========================
def load_users():
    if os.path.exists(ALLOWED_USERS_FILE):
        with open(ALLOWED_USERS_FILE, "r") as f:
            try:
                data = json.load(f)
                if isinstance(data, list):
                    new_data = {}
                    for uid in data:
                        new_data[str(uid)] = "alltime"
                    return new_data
                elif isinstance(data, dict):
                    return data
                else:
                    return {}
            except:
                return {}
    return {}

def save_users(users):
    with open(ALLOWED_USERS_FILE, "w") as f:
        json.dump(users, f)

def load_admins():
    if os.path.exists(ADMINS_FILE):
        with open(ADMINS_FILE, "r") as f:
            try:
                return json.load(f)
            except:
                return {}
    return {}

def save_admins(admins):
    with open(ADMINS_FILE, "w") as f:
        json.dump(admins, f)

allowed_data = load_users()
admins_data = load_admins()

def is_subscribed(user_id):
    if user_id in OWNERS:
        return True
    uid = str(user_id)
    if uid not in allowed_data:
        return False
    expiry = allowed_data[uid]
    if expiry == "alltime":
        return True
    try:
        return datetime.now() < datetime.strptime(expiry, "%Y-%m-%d %H:%M:%S")
    except:
        return False

def is_admin(user_id):
    if user_id in OWNERS:
        return True
    uid = str(user_id)
    if uid not in admins_data:
        return False
    expiry = admins_data[uid]
    if expiry == "alltime":
        return True
    try:
        return datetime.now() < datetime.strptime(expiry, "%Y-%m-%d %H:%M:%S")
    except:
        return False

def get_user_display_name(user):
    if user.username:
        return f"@{user.username} ({user.first_name})"
    else:
        return f"{user.first_name} (ID: {user.id})"

# ======================== SESSION VALIDATION ========================
def extract_session_metadata(sessionid):
    sess = requests.Session()
    sess.cookies.set('sessionid', sessionid.strip())
    headers = {
        'User-Agent': "Mozilla/5.0 (Linux; Android 9; SH-M24 Build/PQ3A.190705.09121607; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6367.82 Safari/537.36 InstagramLite 1.0.0.0.145 Android (28/9; 240dpi; 900x1600; AQUOS; SH-M24; gracelte; qcom; ar_EG; 115357035)",
        'Accept': "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        'Accept-Language': "en-US,en;q=0.5",
        'Connection': "keep-alive",
    }
    try:
        resp = sess.get("https://www.instagram.com/", headers=headers, timeout=15)
        cookies = sess.cookies.get_dict()
        csrf = cookies.get('csrftoken')
        ds_user_id = cookies.get('ds_user_id')
        rur = cookies.get('rur')
        if csrf:
            return {'csrftoken': csrf, 'ds_user_id': ds_user_id, 'rur': rur}
        api_headers = {
            'User-Agent': headers['User-Agent'],
            'x-ig-app-id': "936619743392459",
            'x-requested-with': 'XMLHttpRequest',
            'origin': 'https://www.instagram.com',
            'referer': 'https://www.instagram.com/',
        }
        resp2 = sess.get("https://www.instagram.com/api/v1/me/", headers=api_headers, timeout=10)
        csrf2 = sess.cookies.get('csrftoken')
        if csrf2:
            return {'csrftoken': csrf2, 'ds_user_id': sess.cookies.get('ds_user_id'), 'rur': sess.cookies.get('rur')}
        return None
    except Exception as e:
        print(f"extract_session_metadata error: {e}")
        return None

def validate_session(sessionid):
    sessionid = sessionid.strip()
    meta = extract_session_metadata(sessionid)
    if not meta or not meta.get('csrftoken'):
        return False
    csrf = meta['csrftoken']
    session_data[sessionid] = meta
    test_url = "https://www.instagram.com/api/v1/me/"
    headers = {
        'User-Agent': "Mozilla/5.0 (Linux; Android 9; SH-M24 Build/PQ3A.190705.09121607; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6367.82 Safari/537.36 InstagramLite 1.0.0.0.145 Android (28/9; 240dpi; 900x1600; AQUOS; SH-M24; gracelte; qcom; ar_EG; 115357035)",
        'x-ig-app-id': "936619743392459",
        'x-csrftoken': csrf,
        'x-requested-with': 'XMLHttpRequest',
        'origin': 'https://www.instagram.com',
        'referer': 'https://www.instagram.com/',
        'X-Session-ID': sessionid
    }
    cookies = {
        'sessionid': sessionid,
        'csrftoken': csrf,
        'ds_user_id': meta.get('ds_user_id', ''),
        'rur': meta.get('rur', '')
    }
    cookies = {k: v for k, v in cookies.items() if v}
    try:
        r = requests.get(test_url, headers=headers, cookies=cookies, timeout=15)
        if r.status_code == 200:
            data = r.json()
            if data.get('status') == 'ok' and data.get('user'):
                return True
        timeline_url = "https://www.instagram.com/api/v1/feed/timeline/"
        r2 = requests.get(timeline_url, headers=headers, cookies=cookies, timeout=15)
        if r2.status_code == 200 and 'feed' in r2.text:
            return True
        return False
    except Exception as e:
        print(f"validate_session error: {e}")
        return False

# ======================== هيكل الأسباب الموحد ========================
main_reasons = {
    "2": "Bullying or unwanted contact",
    "3": "Suicide or self harm",
    "4": "Violence hate or exploitation",
    "5": "Selling or promoting",
    "6": "Nudity or sexual activity",
    "7": "Scam fraud or spam"
}

sub_reasons = {
    "2": {
        "1": "Threatening to share nude images",
        "2": "Harassment or abuse",
        "3": "Misleading annoying or scam"
    },
    "3": {
        "1": "Suicide or self harm concern",
        "2": "Eating disorder"
    },
    "4": {
        "1": "Credible threat",
        "2": "Terrorism or organized crime",
        "3": "Exploitation",
        "4": "Violence",
        "5": "Hate speech",
        "6": "Death or severe injury",
        "7": "Animal abuse"
    },
    "5": {
        "1": "Drugs",
        "2": "Weapons",
        "3": "Animals"
    },
    "6": {
        "1": "Threat to share nude images",
        "2": "Prostitution",
        "3": "Sexual exploitation",
        "4": "Nudity or sexual activity"
    },
    "7": {
        "1": "Fraud or scam",
        "2": "Annoying or spam"
    }
}

sub_sub_reasons = {
    "5_1": {
        "1": "High-risk drugs",
        "2": "Prescription drugs",
        "3": "Other drugs"
    },
    "4_3": {
        "1": "Human trafficking",
        "2": "Sexual exploitation"
    }
}

obs_mapping = {
    "sub_2_1": "adult_content-threat_to_share_nude_images-u18-yes",
    "sub_2_2": "adult_content-threat_to_share_nude_images-u18-yes",
    "sub_2_3": "adult_content-threat_to_share_nude_images-u18-yes",
    "sub_3_1": "suicide_or_self_harm_concern-suicide_or_self_injury",
    "sub_3_2": "suicide_or_self_harm_concern-eating_disorder",
    "sub_4_1": "violent_hateful_or_disturbing-terrorism_or_organized_crime",
    "sub_4_2": "violent_hateful_or_disturbing-terrorism_or_organized_crime",
    "sub_4_4": "violent_hateful_or_disturbing-violence",
    "sub_4_5": "violent_hateful_or_disturbing-promotes_hate-hate_speech_or_symbols",
    "sub_4_6": "violent_hateful_or_disturbing-violence_death_or_severe_injury",
    "sub_4_7": "violent_hateful_or_disturbing-animal_abuse",
    "subsub_4_3_1": "human_trafficking",
    "subsub_4_3_2": "violence_hate_or_exploitation-sexual_exploitation-yes",
    "sub_5_2": "selling_or_promoting_restricted_items-weapons",
    "sub_5_3": "selling_or_promoting_restricted_items-animals",
    "subsub_5_1_1": "selling_or_promoting_restricted_items-drugs-high-risk",
    "subsub_5_1_2": "selling_or_promoting_restricted_items-drugs-prescription",
    "subsub_5_1_3": "selling_or_promoting_restricted_items-drugs-other",
    "sub_6_1": "adult_content-threat_to_share_nude_images-u18-yes",
    "sub_6_2": "adult_content-prostitution",
    "sub_6_3": "violence_hate_or_exploitation-sexual_exploitation-yes",
    "sub_6_4": "adult_content-nudity_or_sexual_activity",
    "sub_7_1": "misleading_annoying_or_scam-fraud_or_scam",
    "sub_7_2": "misleading_annoying_or_scam-annoying_or_spam"
}

final_names = {
    "sub_2_1": "Threatening to share nude images",
    "sub_2_2": "Harassment or abuse",
    "sub_2_3": "Misleading annoying or scam",
    "sub_3_1": "Suicide or self harm concern",
    "sub_3_2": "Eating disorder",
    "sub_4_1": "Credible threat",
    "sub_4_2": "Terrorism or organized crime",
    "sub_4_4": "Violence",
    "sub_4_5": "Hate speech",
    "sub_4_6": "Death or severe injury",
    "sub_4_7": "Animal abuse",
    "subsub_4_3_1": "Human trafficking",
    "subsub_4_3_2": "Sexual exploitation",
    "sub_5_2": "Weapons",
    "sub_5_3": "Animals",
    "subsub_5_1_1": "High-risk drugs",
    "subsub_5_1_2": "Prescription drugs",
    "subsub_5_1_3": "Other drugs",
    "sub_6_1": "Threat to share nude images",
    "sub_6_2": "Prostitution",
    "sub_6_3": "Sexual exploitation",
    "sub_6_4": "Nudity or sexual activity",
    "sub_7_1": "Fraud or scam",
    "sub_7_2": "Annoying or spam"
}

# ======================== دوال الإبلاغ للحساب (لا نهائي) ========================
def send_account_report(target_id, sessionid, reason_code):
    sessionid = sessionid.strip()
    meta = session_data.get(sessionid)
    if not meta:
        meta = extract_session_metadata(sessionid)
        if not meta:
            return False
        session_data[sessionid] = meta
    csrf = meta.get('csrftoken')
    if not csrf:
        return False
    url = "https://www.instagram.com/api/v1/web/reports/get_frx_prompt/"
    cookies = {
        'sessionid': sessionid,
        'csrftoken': csrf,
        'ds_user_id': meta.get('ds_user_id', ''),
        'rur': meta.get('rur', '')
    }
    cookies = {k: v for k, v in cookies.items() if v}
    headers = {
        'User-Agent': "Mozilla/5.0 (Linux; Android 9; SH-M24 Build/PQ3A.190705.09121607; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6367.82 Safari/537.36 InstagramLite 1.0.0.0.145 Android (28/9; 240dpi; 900x1600; AQUOS; SH-M24; gracelte; qcom; ar_EG; 115357035)",
        'x-ig-app-id': "936619743392459",
        'origin': "https://www.instagram.com",
        'referer': "https://www.instagram.com/",
        'x-requested-with': "XMLHttpRequest",
        'x-csrftoken': csrf,
        'X-Session-ID': sessionid
    }
    report_code_json = f'["{reason_code}"]'
    data = {'container_module': 'profilePage', 'entry_point': '1', 'location': '2',
            'object_id': target_id, 'object_type': '5', 'frx_prompt_request_type': '1'}
    try:
        res = requests.post(url, cookies=cookies, headers=headers, data=data, timeout=10)
        context = res.json().get('response', {}).get('context')
        if not context:
            return False
        report_data = {'container_module': "profilePage", 'entry_point': "1", 'location': "2",
                       'object_id': target_id, 'object_type': "5", 'context': context,
                       'selected_tag_types': report_code_json, 'frx_prompt_request_type': "2", 'jazoest': "22816"}
        r = requests.post(url, data=report_data, headers=headers, cookies=cookies, timeout=10)
        return '"status":"ok"' in r.text
    except Exception as e:
        print(f"send_account_report error: {e}")
        return False

def single_report_job_account(chat_id, target_id, session, reason_code, stats_dict):
    success = send_account_report(target_id, session, reason_code)
    with stats_lock:
        if success:
            stats_dict['success'] += 1
        else:
            stats_dict['errors'] += 1

def attack_loop_account(chat_id, target_id, sessions_info):
    flag_key = str(chat_id)
    # حلقة لا نهائية حتى يتم إيقافها
    while active_attacks.get(flag_key, {}).get('active', False):
        # تنفيذ جولة واحدة لجميع السيشنات
        round_threads = []
        for sinfo in sessions_info:
            t = Thread(target=single_report_job_account,
                       args=(chat_id, target_id, sinfo['session'], sinfo['reason_code'], sinfo['stats']))
            round_threads.append(t)
            t.start()
        for t in round_threads:
            t.join()
        # تحديث الإحصائيات الكلية
        if flag_key in active_attacks:
            with stats_lock:
                total_success = sum(s['stats']['success'] for s in sessions_info)
                total_errors = sum(s['stats']['errors'] for s in sessions_info)
                active_attacks[flag_key]['report_count'] = total_success
                active_attacks[flag_key]['error_count'] = total_errors
        # راحة بين الجولات
        if active_attacks.get(flag_key, {}).get('active', False):
            time.sleep(10)

def start_account_attack(target_id, sessions_with_types, chat_id, user_display_name):
    flag_key = str(chat_id)
    target_username = get_username_from_id(target_id)
    sessions_info = []
    for sess, reason_code, type_name in sessions_with_types:
        stats = {'success': 0, 'errors': 0}
        sessions_info.append({
            'session': sess,
            'reason_code': reason_code,
            'type_name': type_name,
            'stats': stats
        })
    active_attacks[flag_key] = {
        'active': True,
        'type': 'account',
        'target_id': target_id,
        'target_username': target_username,
        'start_time': datetime.now(),
        'total_sessions': len(sessions_with_types),
        'report_count': 0,
        'error_count': 0,
        'sessions_info': sessions_info,
        'current_cycle': 0
    }
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("Kill Attack", callback_data="kill_reports"))
    status_msg = bot.send_animation(chat_id, GIF_URL,
                                    caption=f"Target: {target_username}\nStarting account attack...",
                                    reply_markup=markup)
    updater = Thread(target=update_status_loop, args=(chat_id, status_msg.message_id, sessions_info, target_username))
    updater.daemon = True
    updater.start()
    attacker = Thread(target=attack_loop_account, args=(chat_id, target_id, sessions_info))
    attacker.daemon = True
    attacker.start()
    active_attacks[flag_key]['updater'] = updater
    active_attacks[flag_key]['attacker'] = attacker
    active_attacks[flag_key]['status_msg_id'] = status_msg.message_id
    try:
        info_bot.send_message(OWNERS[0], f"New Multi-Session Attack\nUser: {user_display_name}\nTarget: {target_username} (ID: {target_id})\nSessions: {len(sessions_with_types)}")
    except:
        pass

# ======================== دوال مساعدة مشتركة ========================
def get_username_from_id(target_id):
    url = f"https://www.instagram.com/api/v1/users/{target_id}/info/"
    headers = {
        'User-Agent': "Mozilla/5.0 (Linux; Android 9; SH-M24 Build/PQ3A.190705.09121607; wv) AppleWebKit/537.36",
        'x-ig-app-id': "936619743392459"
    }
    try:
        r = requests.get(url, headers=headers, timeout=10)
        data = r.json()
        if data.get('user', {}).get('username'):
            return data['user']['username']
    except:
        pass
    return str(target_id)

def update_status_loop(chat_id, message_id, sessions_info, target_username):
    flag_key = str(chat_id)
    while active_attacks.get(flag_key, {}).get('active', False):
        text_lines = [f"Target: {target_username}\n"]
        for idx, sinfo in enumerate(sessions_info, start=1):
            text_lines.append(f"\nSession {idx} -\nSuccess: {sinfo['stats']['success']}\nFailed: {sinfo['stats']['errors']}\nReport type: {sinfo['type_name']}")
            text_lines.append("\n----------------")
        full_text = "".join(text_lines).rstrip("\n")
        try:
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("Kill Attack", callback_data="kill_reports"))
            bot.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=full_text, reply_markup=markup)
        except Exception:
            pass
        time.sleep(5)

def send_attack_summary(chat_id, attack_info, end_time):
    start_str = attack_info['start_time'].strftime("%Y-%m-%d %H:%M:%S")
    end_str = end_time.strftime("%Y-%m-%d %H:%M:%S")
    summary_lines = [f"Attack Summary\nTarget: {attack_info['target_username']}\nStart: {start_str}\nEnd: {end_str}\n"]
    total_success = 0
    total_errors = 0
    for idx, sinfo in enumerate(attack_info['sessions_info'], start=1):
        s = sinfo['stats']['success']
        e = sinfo['stats']['errors']
        total_success += s
        total_errors += e
        summary_lines.append(f"Session {idx} - Type: {sinfo['type_name']}\n  Success: {s}\n  Errors: {e}")
    summary_lines.append(f"\nTotal Reports Sent: {total_success}\nTotal Errors: {total_errors}\nSessions Used: {attack_info['total_sessions']}")
    summary = "\n".join(summary_lines)
    bot.send_message(chat_id, summary)

# ======================== كلاس Instagram Scraper للستوريات والهايلايت ========================
class InstagramScraper:
    def __init__(self, sessionid, user_id):
        self.good = 0
        self.bad = 0
        self.session = requests.Session()
        self.csrftoken = self.get_csrftoken(sessionid)
        self.sessionid = sessionid
        self.cookies = {'sessionid': self.sessionid}
        self.session.cookies.update(self.cookies)
        self.user_id = user_id
        self.obs = None

    def get_csrftoken(self, sessionid):
        meta = session_data.get(sessionid)
        if meta:
            return meta.get('csrftoken', '')
        return ''

    def fetch_all_reel_stories(self):
        url = "https://i.instagram.com/api/v1/feed/reels_media/"
        headers = {
            "User-Agent": "Instagram 136.0.0.34.124 Android (23/6.0.1; 640dpi; 1440x2560; samsung; SM-G935; hero2lte; samsungexynos8890; en_US; 208061712)",
            "x-ig-app-id": "936619743392459",
            "Accept-Language": "en-US,en;q=0.9",
        }
        params = {"reel_ids": self.user_id}
        response = self.session.get(url, headers=headers, params=params)
        data = response.json()
        if self.user_id not in data.get("reels", {}):
            raise Exception("No active stories found for this user ID.")
        items = data["reels"][self.user_id].get("items", [])
        if not items:
            raise Exception("No stories in this reel.")
        story_pks = [str(item["pk"]) for item in items if "pk" in item]
        return story_pks

    def get_user_highlights(self):
        url = f"https://i.instagram.com/api/v1/highlights/{self.user_id}/highlights_tray/"
        headers = {
            "User-Agent": "Instagram 136.0.0.34.124 Android (23/6.0.1; 640dpi; 1440x2560; samsung; SM-G935; hero2lte; samsungexynos8890; en_US; 208061712)",
            "x-ig-app-id": "936619743392459"
        }
        response = self.session.get(url, headers=headers)
        data = response.json()
        if "tray" not in data or not data["tray"]:
            raise Exception("No highlights found for this user.")
        highlights = []
        for highlight in data["tray"]:
            title = highlight.get("title", "Untitled")
            highlights.append({"id": highlight["id"], "title": title})
        return highlights

    def fetch_highlight_stories(self, highlight_id):
        url = "https://i.instagram.com/api/v1/feed/reels_media/"
        headers = {
            "User-Agent": "Instagram 136.0.0.34.124 Android (23/6.0.1; 640dpi; 1440x2560; samsung; SM-G935; hero2lte; samsungexynos8890; en_US; 208061712)",
            "x-ig-app-id": "936619743392459",
            "Accept-Language": "en-US,en;q=0.9",
        }
        params = {"reel_ids": f"highlight:{highlight_id}"}
        response = self.session.get(url, headers=headers, params=params)
        data = response.json()
        reel_key = f"highlight:{highlight_id}"
        if reel_key not in data.get("reels", {}):
            params = {"reel_ids": highlight_id}
            response = self.session.get(url, headers=headers, params=params)
            data = response.json()
            reel_key = highlight_id
            if reel_key not in data.get("reels", {}):
                raise Exception("Highlight not found or empty")
        items = data["reels"][reel_key].get("items", [])
        if not items:
            raise Exception("No stories in this highlight")
        story_pks = [str(item["pk"]) for item in items if "pk" in item]
        return story_pks

    def select(self, object2_id):
        headers = {
            'accept-language': 'en-US,en;q=0.9',
            'User-Agent': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36',
            'x-asbd-id': str(random.randint(30000, 79999)),
            'x-csrftoken': self.csrftoken,
            'x-ig-app-id': str(random.randint(1000,3337)),
            'x-ig-www-claim': 'hmac.AR1qzeEVPBuPPsJxBMlPlU19lLRm0LG3bSnly_p3mz0aRW2P',
            'x-instagram-ajax': str(random.randint(100, 3939)),
            'x-requested-with': 'XMLHttpRequest'
        }
        data = {
            'container_module': 'StoriesPage',
            'entry_point': '1',
            'location': '4',
            'object_id': object2_id,
            'object_type': '1',
            'frx_prompt_request_type': '1'
        }
        response = self.session.post('https://www.instagram.com/api/v1/web/reports/get_frx_prompt/', headers=headers, data=data)
        try:
            response_json = response.json()
        except:
            return None, None
        if response_json.get('status') != 'ok' and 'report_info' not in response_json.get('response', {}):
            return None, None
        report_info = response_json.get('response', {}).get('report_info', {})
        context = response_json.get('response', {}).get('context', {})
        object_id = report_info.get("object_id", "").strip('"')
        if not object_id:
            return None, None
        return object_id, context

    def report_story(self, object_id, context):
        if object_id is None or context is None:
            self.bad += 1
            return False
        headers = {
            'accept-language': 'en-US,en;q=0.9',
            'User-Agent': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36',
            'x-asbd-id': str(random.randint(30000, 79999)),
            'x-csrftoken': self.csrftoken,
            'x-ig-app-id': str(random.randint(1000,3337)),
            'x-ig-www-claim': 'hmac.AR1qzeEVPBuPPsJxBMlPlU19lLRm0LG3bSnly_p3mz0aRW2P',
            'x-instagram-ajax': str(random.randint(100, 3939)),
            'x-requested-with': 'XMLHttpRequest'
        }
        data = {
            'container_module': 'StoriesPage',
            'entry_point': '1',
            'location': '4',
            'object_id': object_id,
            'object_type': '1',
            'context': context,
            'selected_tag_types': f'["{self.obs}"]',
            'frx_prompt_request_type': '2',
        }
        response = self.session.post('https://www.instagram.com/api/v1/web/reports/get_frx_prompt/', headers=headers, data=data)
        if '"text":"Done"' in response.text:
            self.good += 1
            return True
        else:
            self.bad += 1
            return False

# ======================== دوال الهجوم على الستوريات والهايلايت (لا نهائي) ========================
def attack_loop_story(chat_id, target_id, sessions_info, story_pks):
    flag_key = str(chat_id)
    # تحضير السكرابر لكل سيشن (مرة واحدة)
    sessions_prepared = []
    for sinfo in sessions_info:
        sessionid = sinfo['session']
        obs_code = sinfo['obs_code']
        scraper = InstagramScraper(sessionid, target_id)
        scraper.obs = obs_code
        stories_data = []
        for pk in story_pks:
            obj_id, ctx = scraper.select(pk)
            if obj_id:
                stories_data.append((obj_id, ctx))
            time.sleep(0.5)
        if not stories_data:
            continue
        sessions_prepared.append({
            'scraper': scraper,
            'stories_data': stories_data,
            'stats': sinfo['stats']
        })
    if not sessions_prepared:
        return
    # حلقة لا نهائية
    while active_attacks.get(flag_key, {}).get('active', False):
        # جولة واحدة: لكل سيشن، لكل ستوري، أرسل بلاغاً واحداً
        for sess_data in sessions_prepared:
            for idx, (obj_id, ctx) in enumerate(sess_data['stories_data']):
                # تحديث رقم الستوري الحالي في active_attacks (للعرض)
                with stats_lock:
                    if flag_key in active_attacks:
                        active_attacks[flag_key]['current_story'] = idx+1
                success = sess_data['scraper'].report_story(obj_id, ctx)
                with stats_lock:
                    if success:
                        sess_data['stats']['success'] += 1
                    else:
                        sess_data['stats']['errors'] += 1
                time.sleep(random.uniform(1, 3))
        # راحة بين الجولات
        if active_attacks.get(flag_key, {}).get('active', False):
            time.sleep(5)

def start_story_attack(target_id, sessions_with_types, attack_type, highlight_id, chat_id, user_display_name):
    flag_key = str(chat_id)
    target_username = get_username_from_id(target_id)
    temp_scraper = InstagramScraper(sessions_with_types[0][0], target_id)
    try:
        if attack_type == 'stories':
            story_pks = temp_scraper.fetch_all_reel_stories()
        else:
            story_pks = temp_scraper.fetch_highlight_stories(highlight_id)
    except Exception as e:
        bot.send_message(chat_id, f"Error fetching stories: {e}")
        return
    if not story_pks:
        bot.send_message(chat_id, "No active stories found.")
        return
    sessions_info = []
    for sess, obs_code, type_name in sessions_with_types:
        stats = {'success': 0, 'errors': 0}
        sessions_info.append({
            'session': sess,
            'obs_code': obs_code,
            'type_name': type_name,
            'stats': stats
        })
    active_attacks[flag_key] = {
        'active': True,
        'type': attack_type,
        'target_id': target_id,
        'target_username': target_username,
        'start_time': datetime.now(),
        'total_sessions': len(sessions_with_types),
        'report_count': 0,
        'error_count': 0,
        'sessions_info': sessions_info,
        'current_cycle': 0,
        'current_story': 0
    }
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("Kill Attack", callback_data="kill_reports"))
    status_msg = bot.send_animation(chat_id, GIF_URL,
                                    caption=f"Target: {target_username}\nStarting {attack_type} attack...",
                                    reply_markup=markup)
    updater = Thread(target=update_status_loop, args=(chat_id, status_msg.message_id, sessions_info, target_username))
    updater.daemon = True
    updater.start()
    attacker = Thread(target=attack_loop_story, args=(chat_id, target_id, sessions_info, story_pks))
    attacker.daemon = True
    attacker.start()
    active_attacks[flag_key]['updater'] = updater
    active_attacks[flag_key]['attacker'] = attacker
    active_attacks[flag_key]['status_msg_id'] = status_msg.message_id
    try:
        info_bot.send_message(OWNERS[0], f"New Multi-Session Attack\nUser: {user_display_name}\nTarget: {target_username} (ID: {target_id})\nSessions: {len(sessions_with_types)}")
    except:
        pass

# ======================== إدارة تدفق المستخدم لاختيار الأسباب ========================
def ask_next_session(chat_id):
    data = user_states.get(chat_id)
    if not data:
        return
    mode = data.get('mode')
    idx = data['current_idx']
    sessions = data['sessions']
    if idx >= len(sessions):
        target = data['target']
        try:
            chat_user = bot.get_chat(chat_id)
            user_display_name = get_user_display_name(chat_user)
        except:
            user_display_name = f"User ID: {chat_id}"
        if mode == 'account':
            sessions_with_types = []
            for i, sess in enumerate(sessions):
                reason_code = data['choices'][i]
                type_name = data['type_names'][i]
                sessions_with_types.append((sess, reason_code, type_name))
            start_account_attack(target, sessions_with_types, chat_id, user_display_name)
            del user_states[chat_id]
        elif mode in ['stories', 'highlight']:
            attack_type = mode
            highlight_id = data.get('highlight_id')
            sessions_with_types = []
            for i, sess in enumerate(sessions):
                obs_code = data['choices'][i]
                type_name = data['type_names'][i]
                sessions_with_types.append((sess, obs_code, type_name))
            start_story_attack(target, sessions_with_types, attack_type, highlight_id, chat_id, user_display_name)
            del user_states[chat_id]
        return

    session_preview = sessions[idx][:20] + "..." if len(sessions[idx]) > 20 else sessions[idx]
    markup = types.InlineKeyboardMarkup(row_width=2)
    for k, v in main_reasons.items():
        markup.add(types.InlineKeyboardButton(v, callback_data=f"main_{mode}_{idx}_{k}"))
    bot.send_message(chat_id, f"Choose main reason for session {idx+1}:\nSession: {session_preview}", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("main_"))
def handle_main_reason(call):
    chat_id = call.message.chat.id
    parts = call.data.split("_")
    mode = parts[1]
    session_idx = int(parts[2])
    main_num = parts[3]
    state = user_states.get(chat_id)
    if not state or state.get('mode') != mode:
        bot.answer_callback_query(call.id, "Session expired.")
        return
    state['temp_main'] = main_num
    state['temp_session'] = session_idx
    if main_num in sub_reasons:
        markup = types.InlineKeyboardMarkup(row_width=2)
        for k, v in sub_reasons[main_num].items():
            markup.add(types.InlineKeyboardButton(v, callback_data=f"sub_{mode}_{session_idx}_{main_num}_{k}"))
        markup.add(types.InlineKeyboardButton("Back", callback_data=f"back_main_{mode}_{session_idx}"))
        bot.edit_message_text("Choose sub-reason:", chat_id, call.message.message_id, reply_markup=markup)
    else:
        bot.answer_callback_query(call.id, "Invalid main reason.")

@bot.callback_query_handler(func=lambda call: call.data.startswith("sub_"))
def handle_sub_reason(call):
    chat_id = call.message.chat.id
    parts = call.data.split("_")
    mode = parts[1]
    session_idx = int(parts[2])
    main_num = parts[3]
    sub_num = parts[4]
    third_key = f"{main_num}_{sub_num}"
    state = user_states.get(chat_id)
    if not state:
        return
    if third_key in sub_sub_reasons:
        markup = types.InlineKeyboardMarkup(row_width=2)
        for k, v in sub_sub_reasons[third_key].items():
            markup.add(types.InlineKeyboardButton(v, callback_data=f"subsub_{mode}_{session_idx}_{main_num}_{sub_num}_{k}"))
        markup.add(types.InlineKeyboardButton("Back", callback_data=f"back_sub_{mode}_{session_idx}_{main_num}"))
        bot.edit_message_text("Choose more specific reason:", chat_id, call.message.message_id, reply_markup=markup)
    else:
        obs_key = f"sub_{main_num}_{sub_num}"
        if obs_key in obs_mapping:
            final_code = obs_mapping[obs_key]
            final_name = final_names[obs_key]
            state['choices'][session_idx] = final_code
            state['type_names'][session_idx] = final_name
            state['current_idx'] += 1
            bot.delete_message(chat_id, call.message.message_id)
            ask_next_session(chat_id)
        else:
            bot.answer_callback_query(call.id, "Invalid sub-reason.")

@bot.callback_query_handler(func=lambda call: call.data.startswith("subsub_"))
def handle_subsub_reason(call):
    chat_id = call.message.chat.id
    parts = call.data.split("_")
    mode = parts[1]
    session_idx = int(parts[2])
    main_num = parts[3]
    sub_num = parts[4]
    third_num = parts[5]
    obs_key = f"subsub_{main_num}_{sub_num}_{third_num}"
    state = user_states.get(chat_id)
    if obs_key in obs_mapping:
        final_code = obs_mapping[obs_key]
        final_name = final_names[obs_key]
        state['choices'][session_idx] = final_code
        state['type_names'][session_idx] = final_name
        state['current_idx'] += 1
        bot.delete_message(chat_id, call.message.message_id)
        ask_next_session(chat_id)
    else:
        bot.answer_callback_query(call.id, "Invalid reason.")

@bot.callback_query_handler(func=lambda call: call.data.startswith("back_main_"))
def back_to_main(call):
    chat_id = call.message.chat.id
    parts = call.data.split("_")
    mode = parts[2]
    session_idx = int(parts[3])
    markup = types.InlineKeyboardMarkup(row_width=2)
    for k, v in main_reasons.items():
        markup.add(types.InlineKeyboardButton(v, callback_data=f"main_{mode}_{session_idx}_{k}"))
    bot.edit_message_text(f"Choose main reason for session {session_idx+1}:", chat_id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("back_sub_"))
def back_to_sub(call):
    chat_id = call.message.chat.id
    parts = call.data.split("_")
    mode = parts[2]
    session_idx = int(parts[3])
    main_num = parts[4]
    markup = types.InlineKeyboardMarkup(row_width=2)
    for k, v in sub_reasons[main_num].items():
        markup.add(types.InlineKeyboardButton(v, callback_data=f"sub_{mode}_{session_idx}_{main_num}_{k}"))
    markup.add(types.InlineKeyboardButton("Back to main", callback_data=f"back_main_{mode}_{session_idx}"))
    bot.edit_message_text("Choose sub-reason:", chat_id, call.message.message_id, reply_markup=markup)

# ======================== أوامر البوت الرئيسية ========================
@bot.message_handler(commands=['start'])
def send_welcome(message):
    if not is_subscribed(message.from_user.id):
        bot.reply_to(message, "You do not have permission to use the bot. To gain access, contact: @hererosh")
        return
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("Attack Account", callback_data="mode_account"),
        types.InlineKeyboardButton("Attack Story", callback_data="mode_stories"),
        types.InlineKeyboardButton("Attack Highlight", callback_data="mode_highlight")
    )
    bot.send_message(message.chat.id, "Welcome to Multi-Purpose Report Bot\nSelect attack type:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("mode_"))
def mode_selection(call):
    chat_id = call.message.chat.id
    mode = call.data.split("_")[1]  # account, stories, highlight
    user_states[chat_id] = {
        "mode": mode,
        "stage": "waiting_target"
    }
    bot.edit_message_text("Send the target user ID (numeric):", chat_id, call.message.message_id)
    bot.register_next_step_handler(call.message, handle_target_id)

def handle_target_id(message):
    chat_id = message.chat.id
    state = user_states.get(chat_id)
    if not state or state.get("stage") != "waiting_target":
        return
    target_id = message.text.strip()
    if not target_id.isdigit():
        bot.send_message(chat_id, "Target ID must be a number. Send again:")
        bot.register_next_step_handler(message, handle_target_id)
        return
    state["target"] = target_id
    state["stage"] = "waiting_sessions"
    bot.send_message(chat_id, "Send session IDs (one per line):")
    bot.register_next_step_handler(message, handle_sessions)

def handle_sessions(message):
    chat_id = message.chat.id
    state = user_states.get(chat_id)
    if not state or state.get("stage") != "waiting_sessions":
        return
    sessions = [line.strip() for line in message.text.splitlines() if line.strip()]
    if not sessions:
        bot.send_message(chat_id, "No valid sessions. Send at least one session ID per line.")
        bot.register_next_step_handler(message, handle_sessions)
        return
    valid_sessions = []
    invalid_sessions = []
    for sess in sessions:
        if validate_session(sess):
            valid_sessions.append(sess)
        else:
            invalid_sessions.append(sess)
    if not valid_sessions:
        bot.send_message(chat_id, "All sessions are invalid. Attack aborted.")
        del user_states[chat_id]
        return
    if invalid_sessions:
        bot.send_message(chat_id, f"{len(invalid_sessions)} session(s) invalid and will be skipped.\nContinuing with {len(valid_sessions)} valid session(s).")
    state["sessions"] = valid_sessions
    state["choices"] = {}
    state["type_names"] = {}
    state["current_idx"] = 0
    if state["mode"] == "highlight":
        bot.send_message(chat_id, "Fetching highlights list...")
        temp_scraper = InstagramScraper(valid_sessions[0], state["target"])
        try:
            highlights = temp_scraper.get_user_highlights()
            if not highlights:
                bot.send_message(chat_id, "No highlights found for this user.")
                del user_states[chat_id]
                return
            markup = types.InlineKeyboardMarkup(row_width=1)
            for i, h in enumerate(highlights):
                markup.add(types.InlineKeyboardButton(h['title'], callback_data=f"hl_choice_{i}"))
            state["highlights_list"] = highlights
            state["stage"] = "waiting_highlight"
            bot.send_message(chat_id, "Choose a highlight:", reply_markup=markup)
        except Exception as e:
            bot.send_message(chat_id, f"Error fetching highlights: {e}")
            del user_states[chat_id]
    else:
        state.pop("stage", None)
        ask_next_session(chat_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("hl_choice_"))
def handle_highlight_choice(call):
    chat_id = call.message.chat.id
    state = user_states.get(chat_id)
    if not state or state.get("stage") != "waiting_highlight":
        bot.answer_callback_query(call.id, "Session expired.")
        return
    idx = int(call.data.split("_")[2])
    selected = state["highlights_list"][idx]
    state["highlight_id"] = selected["id"]
    state.pop("stage", None)
    bot.delete_message(chat_id, call.message.message_id)
    ask_next_session(chat_id)

@bot.callback_query_handler(func=lambda call: call.data == "kill_reports")
def kill_callback(call):
    chat_id = str(call.message.chat.id)
    if chat_id in active_attacks and active_attacks[chat_id].get('active', False):
        active_attacks[chat_id]['active'] = False
        time.sleep(2)
        if chat_id in active_attacks:
            end_time = datetime.now()
            attack = active_attacks[chat_id]
            send_attack_summary(call.message.chat.id, attack, end_time)
            del active_attacks[chat_id]
        try:
            bot.edit_message_caption("Attack stopped.", chat_id=call.message.chat.id, message_id=call.message.message_id)
        except:
            pass
    else:
        bot.answer_callback_query(call.id, "No active attack to kill.")

@bot.message_handler(commands=['kill'])
def kill_command(message):
    chat_id = str(message.chat.id)
    if chat_id in active_attacks and active_attacks[chat_id].get('active', False):
        active_attacks[chat_id]['active'] = False
        time.sleep(2)
        if chat_id in active_attacks:
            end_time = datetime.now()
            attack = active_attacks[chat_id]
            send_attack_summary(message.chat.id, attack, end_time)
            del active_attacks[chat_id]
        bot.reply_to(message, "Attack stopped. Summary sent above.")
    else:
        bot.reply_to(message, "No active attack to kill.")

# ======================== أوامر الإدارة ========================
@bot.message_handler(commands=['admin'])
def add_admin(message):
    if message.from_user.id not in OWNERS:
        bot.reply_to(message, "Only owners can use this command.")
        return
    try:
        parts = message.text.split()
        if len(parts) < 3:
            bot.reply_to(message, "Usage: /admin [ID] [days]  or /admin [ID] alltime")
            return
        tid = parts[1].strip('[]').strip()
        dur = parts[2].strip('[]').strip()
        if dur == "alltime":
            admins_data[tid] = "alltime"
            bot.reply_to(message, f"User {tid} is now admin permanently.")
        else:
            days = int(dur)
            exp = datetime.now() + timedelta(days=days)
            admins_data[tid] = exp.strftime("%Y-%m-%d %H:%M:%S")
            bot.reply_to(message, f"User {tid} is now admin for {days} days.\nExpires: {exp.strftime('%Y-%m-%d %H:%M:%S')}")
        save_admins(admins_data)
    except Exception as e:
        bot.reply_to(message, f"Error: {e}")

@bot.message_handler(commands=['unadmin'])
def remove_admin(message):
    if message.from_user.id not in OWNERS:
        return
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.reply_to(message, "Usage: /unadmin [ID]")
            return
        tid = parts[1].strip('[]').strip()
        if tid in admins_data:
            del admins_data[tid]
            save_admins(admins_data)
            bot.reply_to(message, f"User {tid} is no longer admin.")
        else:
            bot.reply_to(message, f"User {tid} not found in admins list.")
    except:
        bot.reply_to(message, "Invalid ID.")

@bot.message_handler(commands=['allowed', 'activate', 'add'])
def allow_user(message):
    if not (message.from_user.id in OWNERS or is_admin(message.from_user.id)):
        bot.reply_to(message, "Only owners and admins can use this command.")
        return
    try:
        parts = message.text.split()
        if len(parts) < 3:
            bot.reply_to(message, "Usage: /allowed [ID] [days]  or /allowed [ID] alltime")
            return
        tid = parts[1].strip('[]').strip()
        dur = parts[2].strip('[]').strip()
        if dur == "alltime":
            allowed_data[tid] = "alltime"
            bot.reply_to(message, f"User {tid} activated permanently.")
        else:
            days = int(dur)
            exp = datetime.now() + timedelta(days=days)
            allowed_data[tid] = exp.strftime("%Y-%m-%d %H:%M:%S")
            bot.reply_to(message, f"User {tid} activated for {days} days.\nExpires on: {exp.strftime('%Y-%m-%d %H:%M:%S')}")
        save_users(allowed_data)
    except Exception as e:
        bot.reply_to(message, f"Error: {e}")

@bot.message_handler(commands=['unallowed', 'deactivate', 'remove'])
def unallow_user(message):
    if not (message.from_user.id in OWNERS or is_admin(message.from_user.id)):
        return
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.reply_to(message, "Usage: /unallowed [ID]")
            return
        tid = parts[1].strip('[]').strip()
        if tid in allowed_data:
            del allowed_data[tid]
            save_users(allowed_data)
            bot.reply_to(message, f"User {tid} deactivated.")
        else:
            bot.reply_to(message, f"User {tid} not found.")
    except:
        bot.reply_to(message, "Invalid ID.")

@bot.message_handler(commands=['users', 'list'])
def list_users(message):
    if not (message.from_user.id in OWNERS or is_admin(message.from_user.id)):
        return
    if not allowed_data:
        bot.reply_to(message, "No activated users.")
        return
    msg = "Activated users:\n"
    for uid, exp in allowed_data.items():
        if uid in [str(o) for o in OWNERS]:
            continue
        if exp == "alltime":
            msg += f"ID: {uid} -> permanent\n"
        else:
            msg += f"ID: {uid} -> expires: {exp}\n"
    bot.reply_to(message, msg)

# ======================== تشغيل البوت ========================
def run_info():
    try:
        info_bot.infinity_polling()
    except:
        pass

if __name__ == "__main__":
    Thread(target=run_info).start()
    bot.infinity_polling()