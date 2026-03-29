"""Bot command handlers."""

from aiogram import Router, Bot
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.enums import ParseMode

from bot.parser import search_channels_by_niche, audit_single_channel, NICHE_MAP
from bot.scoring import score_channel, format_score_card

router = Router()

# Your Telegram user ID — set via /myid command on first use
OWNER_ID = None


@router.message(Command("start"))
async def cmd_start(message: Message):
    niches = ", ".join(sorted(set(NICHE_MAP.keys())))
    await message.answer(
        "🔍 *SEINMARK Channel Scanner*\n\n"
        "Команды:\n"
        "• `/scan [ниша]` — найти топ-5 каналов в нише\n"
        "• `/audit [ссылка/username]` — аудит одного канала\n"
        "• `/niches` — список доступных ниш\n\n"
        f"Доступные ниши: _{niches}_",
        parse_mode=ParseMode.MARKDOWN,
    )


@router.message(Command("niches"))
async def cmd_niches(message: Message):
    niches = sorted(set(NICHE_MAP.keys()))
    text = "📂 *Доступные ниши:*\n\n" + "\n".join(f"• `{n}`" for n in niches)
    await message.answer(text, parse_mode=ParseMode.MARKDOWN)


@router.message(Command("scan"))
async def cmd_scan(message: Message):
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer(
            "Укажи нишу: `/scan психология`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    niche = parts[1].strip()
    status = await message.answer(f"🔍 Сканирую нишу *{niche}*...\nЭто займёт 30-60 секунд.", parse_mode=ParseMode.MARKDOWN)

    try:
        channels = await search_channels_by_niche(niche)
    except Exception as e:
        await status.edit_text(f"❌ Ошибка парсинга: `{e}`", parse_mode=ParseMode.MARKDOWN)
        return

    if not channels:
        await status.edit_text(
            f"😔 По нише *{niche}* не найдено каналов с 1-10К подписчиков и ER > 20%.\n\n"
            "Попробуй другую нишу или проверь написание (`/niches`).",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    # Score and rank
    scored = []
    for ch in channels:
        scores = score_channel(ch)
        scored.append((ch, scores))
    scored.sort(key=lambda x: x[1]["total"], reverse=True)
    top5 = scored[:5]

    # Send header
    await status.edit_text(
        f"✅ Нашёл *{len(channels)}* каналов в нише *{niche}*.\n"
        f"Топ-{len(top5)} по скорингу:",
        parse_mode=ParseMode.MARKDOWN,
    )

    # Send each channel card
    for i, (ch, scores) in enumerate(top5, 1):
        card = format_score_card(ch, scores, rank=i)
        await message.answer(card, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)


@router.message(Command("audit"))
async def cmd_audit(message: Message):
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer(
            "Укажи канал: `/audit @username` или `/audit https://t.me/channel`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    channel_input = parts[1].strip()
    status = await message.answer(f"🔍 Аудит канала *{channel_input}*...", parse_mode=ParseMode.MARKDOWN)

    try:
        ch = await audit_single_channel(channel_input)
    except Exception as e:
        await status.edit_text(f"❌ Ошибка: `{e}`", parse_mode=ParseMode.MARKDOWN)
        return

    if not ch or ch.subscribers == 0:
        await status.edit_text(
            f"😔 Не удалось получить данные по *{channel_input}*.\n"
            "Проверь ссылку или username.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    scores = score_channel(ch)
    card = format_score_card(ch, scores)

    # Add recommendation
    total = scores["total"]
    if total >= 55:
        rec = "🔥 *Рекомендация: ТОПЧИК.* Писать питч немедленно."
    elif total >= 45:
        rec = "✅ *Рекомендация: Хороший кандидат.* Стоит написать."
    elif total >= 35:
        rec = "👍 *Рекомендация: Средний.* Можно попробовать, но есть риски."
    else:
        rec = "⚠️ *Рекомендация: Слабый.* Лучше поискать другой канал."

    await status.edit_text("✅ Аудит завершён:", parse_mode=ParseMode.MARKDOWN)
    await message.answer(card + f"\n\n{rec}", parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)
