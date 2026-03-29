"""Vercel serverless function — Telegram bot webhook.
Uses t.me/s/ (Telegram public preview) + Bot API for channel data.
Embedded channel database from tgstat categories.
"""

import asyncio
import json
import re
import os
import traceback
from http.server import BaseHTTPRequestHandler
from dataclasses import dataclass
from typing import Optional

import aiohttp
from bs4 import BeautifulSoup

# ─── Config ───────────────────────────────────────────────────────────────────

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8601878702:AAFMTxSfGRUokGeN3QwIKEk7djLLzd8l6aQ")
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

# ─── Channel Database (scraped from tgstat categories) ────────────────────────

CHANNEL_DB = {
    "психология": [
        "dianalysis", "PsyEducation", "psycanal", "evo_lutio", "etoznakmag",
        "psihzh", "av_kiryanova", "tinderbye", "babazoyka",
        "Jung_tsitaty_psyhoIogia", "satyadas_psychology", "samorazvition",
        "Evdokia_Live", "dateideasspp", "safin4", "veronikastepanova20011",
        "alinaguess", "females", "kristina_egiazarovaaa1407",
        "sexology_vasilenko", "Seda_Kasparova_news", "Psychologs",
        "satyadas_official", "labkovskiy", "jenskie_hitrocti",
        "lpetranovskaya", "muzhitskaya", "deparpower",
        "transerfing_realnosti_tyt", "Samopoznanie_Psiholoanaliz",
        "helga18plus", "neuropsychology", "happy_intelligence",
        "mikhailzlatkinblog", "spletni_psycho", "olga_prokopova_s",
        "milana_tarba", "Master_of_Habits", "Adaconde1", "tani_omm",
        "psyxo1", "SilaSlov", "larangsovetme", "drSit", "tvchernigovskya",
        "accto_freud", "psychologiy_tg", "yasno_live", "psyhoIogy",
        "perexodvtak", "markbarton_mb", "psy4love", "bestijaia",
        "InternailCompas", "ekaterina_sokalskaya", "girlss_say",
        "samokatwithlove", "womancan_mb", "yapsihologya", "nesovetchik",
        "vse_o_socionike", "belovainnapsy", "drevs108", "zelandbox",
        "structure_happy", "high_ver", "mamazonija", "natalkoz_fm",
        "ikyklovod", "kurpatov_tg", "Katerinalengold", "lariba_murad",
        "zinashamoyan", "sila_v_tvoei_golove", "verdiktt",
        "idemvmeste_dimagukhman", "psyhologinyalera",
    ],
    "здоровье": [
        "doctorannamama", "drberg_russian", "dietolog_sych",
        "zdorovbud_channel", "dr_zubareva", "mama_pediatr",
        "doctor_sychev", "doctorpavel", "ShilovMD", "doc_darya",
        "dr_myasnikov", "zubarev_official",
    ],
    "бизнес": [
        "startupoftheday", "bitkogan", "vcnews", "banksta",
        "businesssekrety", "noboring_finance", "mloem_official",
        "business_kursy", "bizguru", "dengi_v_delo",
        "podlodka_crew", "groks_channel", "biznesmodeli",
    ],
    "маркетинг": [
        "dnative", "pfrankly", "smmrus", "marketolog_tg",
        "smm_secrets", "marketing_s", "digital_bandito",
        "target_chat", "growthhacking_ru", "prodvizhenie_tg",
        "marketing_live", "content_plan_daily",
    ],
    "финансы": [
        "bitkogan", "investfuture", "fin_education",
        "stockmarket_quotes", "cbrstocks", "invest_faq",
        "money_smarts", "wealthwise_ru", "rich_habits",
    ],
    "красота": [
        "beautyinsider", "cosmopolitan_russia", "flacon_magazine",
        "beauty_science", "kosmetista", "skin_expert",
        "beautybox_daily", "makeup_guru_ru",
    ],
    "образование": [
        "science_and_future", "postnauka", "arzamas_academy",
        "mel_education", "repetitor_online", "edutech_ru",
        "english_free_lessons", "learn_languages_tg",
    ],
    "питание": [
        "zdorovo_est", "pp_recepty_daily", "nutritionist_pro",
        "food_blogger_ru", "dietolog_channel", "cooking_secrets",
    ],
    "крипто": [
        "CryptoLanka", "bitcoin_all", "crypto_mood",
        "cryptonews_ru", "defi_channel", "crypto_bulls",
    ],
    "технологии": [
        "tproger", "habr_official", "technocat", "technews_ru",
        "appintop", "gadgets_tg", "future_tech_ru",
    ],
    "эзотерика": [
        "astro_online", "tarot_daily", "vedicheskaya_astrologiya",
        "numerolog_online", "astrology_today",
    ],
    "спорт": [
        "sports_ru_channel", "match_tv", "sportexpress",
        "workout_daily", "fitness_tips_channel",
    ],
    "книги": [
        "knigsovet", "bookmate_ru", "chitalnya_tg",
        "books_reviews_daily", "bookcrossing_ru",
    ],
    "путешествия": [
        "travel_blogs", "aviasales_oficial", "cheaptrip",
        "trip_secrets", "travel_hacking",
    ],
    "дизайн": [
        "designchat", "ux_live", "design_daily",
        "figma_tips_ru", "webdesign_channel",
    ],
    "музыка": [
        "music_daily", "spotify_russia", "vinyl_daily",
        "musiclife_tg", "indie_music_ru",
    ],
    "медицина": [
        "medach", "doctor_faq", "medicine_daily",
        "med_channel_ru", "health_facts_daily",
    ],
}

NICHE_ALIASES = {
    "еда": "питание", "криптовалюта": "крипто", "экономика": "финансы",
    "it": "технологии", "фитнес": "спорт", "мода": "красота",
    "дети": "здоровье", "родители": "здоровье",
    "саморазвитие": "психология", "отношения": "психология",
}

PREMIUM_NICHES = {
    "бизнес", "финансы", "крипто", "маркетинг", "технологии",
    "психология", "здоровье", "медицина", "красота", "образование",
}


@dataclass
class ChannelData:
    name: str = ""
    username: str = ""
    subscribers: int = 0
    er: float = 0.0
    avg_views: int = 0
    posts_per_week: float = 0.0
    description: str = ""
    has_contact: bool = False
    has_ads: bool = False
    niche: str = ""


def _pnum(text: str) -> int:
    text = text.strip().replace("\xa0", "").replace(" ", "").upper()
    mul = 1
    if text.endswith(("K", "К")):
        mul, text = 1000, text[:-1]
    elif text.endswith(("M", "М")):
        mul, text = 1_000_000, text[:-1]
    try:
        return int(float(text.replace(",", ".")) * mul)
    except (ValueError, TypeError):
        return 0


# ─── Telegram API helpers ────────────────────────────────────────────────────

async def tg_send(s, cid, text, pm="Markdown"):
    async with s.post(f"{TG_API}/sendMessage", json={
        "chat_id": cid, "text": text, "parse_mode": pm,
        "disable_web_page_preview": True}) as r:
        return await r.json()

async def tg_edit(s, cid, mid, text):
    async with s.post(f"{TG_API}/editMessageText", json={
        "chat_id": cid, "message_id": mid, "text": text,
        "parse_mode": "Markdown", "disable_web_page_preview": True}) as r:
        return await r.json()

async def tg_get_subs(s, username: str) -> int:
    """Get subscriber count via Bot API."""
    try:
        async with s.get(
            f"{TG_API}/getChatMemberCount",
            params={"chat_id": f"@{username}"},
            timeout=aiohttp.ClientTimeout(total=5)
        ) as r:
            data = await r.json()
            if data.get("ok"):
                return data["result"]
    except Exception:
        pass
    return 0


# ─── Channel Parser via t.me/s/ ──────────────────────────────────────────────

async def parse_channel(s: aiohttp.ClientSession, username: str,
                        niche: str = "") -> Optional[ChannelData]:
    """Parse channel data from Telegram's public web preview."""
    url = f"https://t.me/s/{username}"
    try:
        async with s.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200:
                return None
            html = await r.text()
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return None

    if len(html) < 1000:
        return None

    soup = BeautifulSoup(html, "html.parser")
    ch = ChannelData(username=username, niche=niche)

    # Name
    name_el = soup.select_one(".tgme_channel_info_header_title")
    ch.name = name_el.get_text(strip=True) if name_el else username

    # Subscribers from page
    subs_el = soup.select_one(".tgme_channel_info_counter .counter_value")
    if subs_el:
        ch.subscribers = _pnum(subs_el.get_text(strip=True))

    # Fallback: Bot API
    if ch.subscribers == 0:
        ch.subscribers = await tg_get_subs(s, username)

    # Description
    desc_el = soup.select_one(".tgme_channel_info_description")
    if desc_el:
        ch.description = desc_el.get_text(separator=" ", strip=True)[:200]

    # Views from posts
    views = []
    for view_el in soup.select(".tgme_widget_message_views"):
        v_text = view_el.get_text(strip=True)
        v = _pnum(v_text)
        if v > 0:
            views.append(v)

    if views:
        ch.avg_views = int(sum(views) / len(views))
        if ch.subscribers > 0:
            ch.er = round((ch.avg_views / ch.subscribers) * 100, 1)

    # Posts per week from dates
    dates = []
    for time_el in soup.select(".tgme_widget_message_date time[datetime]"):
        dates.append(time_el.get("datetime", ""))
    if len(dates) >= 2:
        # Count posts shown, assume page shows ~2 weeks
        ch.posts_per_week = round(len(dates) / 2.0, 1)

    # Contact
    desc_lower = ch.description.lower()
    ch.has_contact = bool(re.search(
        r"(связь|контакт|написать|лс|записат|консультац|dm|@\w{3,})",
        desc_lower))

    # Ads
    ch.has_ads = bool(re.search(
        r"(реклам|размещение|прайс|сотрудничеств|по вопросам)",
        desc_lower))

    return ch


# ─── Discovery ────────────────────────────────────────────────────────────────

async def discover_channels(s, niche: str) -> list[ChannelData]:
    """Find and parse channels from embedded database."""
    niche_lower = niche.lower().strip()
    niche_key = NICHE_ALIASES.get(niche_lower, niche_lower)

    usernames = CHANNEL_DB.get(niche_key, [])
    if not usernames:
        return []

    # Parse channels in parallel (limit to 12 for Vercel timeout)
    tasks = [parse_channel(s, u, niche_key) for u in usernames[:12]]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    channels = []
    for r in results:
        if isinstance(r, ChannelData) and r.subscribers > 0:
            if 1000 <= r.subscribers <= 10000 and r.er > 20:
                channels.append(r)

    return channels


# ─── Scoring ──────────────────────────────────────────────────────────────────

SCORE_META = {
    "expertise":       ("Экспертность",      "🎓"),
    "loyalty":         ("Лояльность",         "❤️"),
    "solvency":        ("Платёжеспособность", "💰"),
    "regularity":      ("Регулярность",       "📅"),
    "size":            ("Размер",             "👥"),
    "no_monetization": ("Нет монетизации",    "🔓"),
    "contact":         ("Контакт",            "📩"),
}

def score_channel(ch: ChannelData) -> dict:
    desc = (ch.description + " " + ch.name).lower()

    expert_words = ["эксперт", "специалист", "врач", "психолог", "нутрициолог",
                    "коуч", "терапевт", "тренер", "автор", "практик", "кейс",
                    "консультант", "диплом", "сертифик", "методик"]
    exp = 5 + min(sum(1 for w in expert_words if w in desc), 5)
    if any(w in desc for w in ["новости", "подборк", "мемы", "юмор"]):
        exp = max(exp - 4, 1)

    loy = (10 if ch.er >= 50 else 9 if ch.er >= 40 else 8 if ch.er >= 30 else
           7 if ch.er >= 25 else 6 if ch.er >= 20 else 4)

    sol = 9 if ch.niche in PREMIUM_NICHES or any(
        n in desc for n in PREMIUM_NICHES) else 5

    ppw = ch.posts_per_week
    reg = (10 if ppw >= 5 else 8 if ppw >= 3 else 7 if ppw >= 2 else
           5 if ppw >= 1 else 3 if ppw > 0 else 2)

    s = ch.subscribers
    siz = (10 if 2000 <= s <= 5000 else 9 if 5000 < s <= 7000 else
           7 if 1500 <= s < 2000 or 7000 < s <= 10000 else 6)

    nmo = 10 if not ch.has_ads else 4
    con = 10 if ch.has_contact else (6 if ch.username else 3)

    scores = dict(expertise=exp, loyalty=loy, solvency=sol, regularity=reg,
                  size=siz, no_monetization=nmo, contact=con)
    scores["total"] = sum(scores.values())
    return scores


def format_card(ch: ChannelData, scores: dict, rank: int = 0) -> str:
    safe = ch.name.replace("*","").replace("_","").replace("`","").replace("[","").replace("]","")
    hdr = f"{'#' + str(rank) + ' ' if rank else ''}*{safe}*"
    if ch.username:
        hdr += f" (@{ch.username})"

    lines = [
        hdr,
        f"👥 Подписчики: *{ch.subscribers:,}*".replace(",", " "),
        f"📊 ER: *{ch.er:.1f}%*",
        f"👁 Ср. охват: *{ch.avg_views:,}*".replace(",", " "),
        f"📝 Постов/нед: *~{ch.posts_per_week:.0f}*",
        "", "📋 *Скоринг:*",
    ]
    for key in ["expertise","loyalty","solvency","regularity",
                "size","no_monetization","contact"]:
        label, emoji = SCORE_META[key]
        v = scores[key]
        lines.append(f"{emoji} {label}: {'█'*v}{'░'*(10-v)} {v}/10")

    total = scores["total"]
    grade = ("🔥 A+" if total >= 60 else "✅ A" if total >= 50 else
             "👍 B" if total >= 40 else "⚡ C")
    lines.append(f"\n🏆 *Итого: {total}/70* {grade}")

    if ch.description:
        safe_d = ch.description[:100].replace("*","").replace("_","").replace("`","")
        lines.append(f"\n📝 _{safe_d}_")
    lines.append(f"\n🔗 [Telegram](https://t.me/{ch.username})")
    return "\n".join(lines)


# ─── Handlers ─────────────────────────────────────────────────────────────────

async def handle_start(s, cid):
    niches = ", ".join(sorted(CHANNEL_DB.keys()))
    await tg_send(s, cid,
        "🔍 *SEINMARK Channel Scanner*\n\n"
        "Команды:\n"
        "• `/scan [ниша]` — топ каналов\n"
        "• `/audit [username]` — аудит канала\n"
        "• `/niches` — ниши\n\n"
        f"Ниши: _{niches}_")


async def handle_niches(s, cid):
    lines = []
    for n in sorted(CHANNEL_DB.keys()):
        lines.append(f"• `{n}` ({len(CHANNEL_DB[n])} каналов)")
    await tg_send(s, cid, "📂 *Доступные ниши:*\n\n" + "\n".join(lines))


async def handle_scan(s, cid, niche):
    niche_lower = niche.lower().strip()
    niche_key = NICHE_ALIASES.get(niche_lower, niche_lower)
    if niche_key not in CHANNEL_DB:
        await tg_send(s, cid, f"❌ Ниша *{niche}* не найдена. /niches")
        return

    res = await tg_send(s, cid,
        f"🔍 Сканирую *{niche}*...\n"
        f"Проверяю {min(12, len(CHANNEL_DB[niche_key]))} каналов через Telegram (20-40 сек)")
    mid = res.get("result", {}).get("message_id")

    try:
        channels = await discover_channels(s, niche)
    except Exception as e:
        if mid:
            await tg_edit(s, cid, mid, f"❌ Ошибка: `{type(e).__name__}: {str(e)[:80]}`")
        return

    if not channels:
        if mid:
            await tg_edit(s, cid, mid,
                f"😔 По нише *{niche}*: не нашёл каналов с 1-10К и ER>20%.\n"
                "Попробуй `/audit username` для конкретного канала.")
        return

    scored = sorted(
        [(ch, score_channel(ch)) for ch in channels],
        key=lambda x: x[1]["total"], reverse=True)[:5]

    if mid:
        await tg_edit(s, cid, mid,
            f"✅ *{len(channels)}* каналов подходят в *{niche}*. Топ-{len(scored)}:")

    for i, (ch, sc) in enumerate(scored, 1):
        await tg_send(s, cid, format_card(ch, sc, rank=i))


async def handle_audit(s, cid, inp):
    res = await tg_send(s, cid, f"🔍 Аудит *{inp}*...")
    mid = res.get("result", {}).get("message_id")

    inp = inp.strip().lstrip("@")
    if "t.me/" in inp:
        inp = inp.split("t.me/")[-1].strip("/")

    try:
        ch = await parse_channel(s, inp)
    except Exception as e:
        if mid:
            await tg_edit(s, cid, mid, f"❌ Ошибка: `{type(e).__name__}`")
        return

    if not ch or ch.subscribers == 0:
        if mid:
            await tg_edit(s, cid, mid,
                f"😔 Нет данных по *{inp}*. Проверь username.")
        return

    sc = score_channel(ch)
    total = sc["total"]
    rec = ("🔥 *ТОПЧИК.* Писать питч." if total >= 55 else
           "✅ *Хороший кандидат.*" if total >= 45 else
           "👍 *Средний.*" if total >= 35 else
           "⚠️ *Слабый.*")

    if mid:
        await tg_edit(s, cid, mid, "✅ Аудит завершён:")
    await tg_send(s, cid, format_card(ch, sc) + f"\n\n{rec}")


# ─── Router ──────────────────────────────────────────────────────────────────

async def process_update(update: dict):
    msg = update.get("message")
    if not msg:
        return
    cid = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    if not text.startswith("/"):
        return

    async with aiohttp.ClientSession() as s:
        try:
            if text.startswith("/start"):
                await handle_start(s, cid)
            elif text.startswith("/niches"):
                await handle_niches(s, cid)
            elif text.startswith("/scan"):
                parts = text.split(maxsplit=1)
                if len(parts) < 2:
                    await tg_send(s, cid, "Укажи нишу: `/scan психология`")
                else:
                    await handle_scan(s, cid, parts[1].strip())
            elif text.startswith("/audit"):
                parts = text.split(maxsplit=1)
                if len(parts) < 2:
                    await tg_send(s, cid, "Укажи канал: `/audit username`")
                else:
                    await handle_audit(s, cid, parts[1].strip())
            else:
                await tg_send(s, cid, "Неизвестная команда. /start")
        except Exception as e:
            try:
                await tg_send(s, cid, f"❌ `{type(e).__name__}: {str(e)[:80]}`")
            except Exception:
                pass


# ─── Vercel Handler ───────────────────────────────────────────────────────────

def run_async(coro):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()

class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            run_async(process_update(json.loads(body)))
        except Exception:
            traceback.print_exc()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def do_GET(self):
        host = self.headers.get("X-Forwarded-Host", self.headers.get("Host",""))
        proto = self.headers.get("X-Forwarded-Proto", "https")
        wh = f"{proto}://{host}/api/webhook"
        async def _set():
            async with aiohttp.ClientSession() as s:
                async with s.post(f"{TG_API}/setWebhook",
                    json={"url": wh, "drop_pending_updates": True}) as r:
                    return await r.json()
        try:
            res = run_async(_set())
            out = {"ok": True, "webhook": wh, "tg": res}
        except Exception as e:
            out = {"ok": False, "error": str(e)}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(out).encode())
