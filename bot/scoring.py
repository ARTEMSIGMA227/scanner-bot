"""Channel scoring system — 7 criteria, 0-10 each, total 0-70."""

from bot.parser import ChannelData

# Premium niches where audience has high purchasing power
PREMIUM_NICHES = {
    "бизнес", "business", "финансы", "economics", "крипто", "crypto",
    "инвестиции", "investments", "маркетинг", "marketing", "it", "technology",
    "недвижимость", "real_estate", "консалтинг", "психология", "psychology",
    "коучинг", "coaching", "саморазвитие", "self_development",
    "здоровье", "health", "питание", "food", "красота", "beauty",
}


def score_expertise(ch: ChannelData) -> int:
    """1. Экспертность — есть ли признаки авторского экспертного контента."""
    score = 5  # baseline
    desc = (ch.description + " " + ch.name).lower()

    expert_markers = [
        "эксперт", "специалист", "врач", "психолог", "нутрициолог",
        "коуч", "терапевт", "консультант", "тренер", "автор", "практик",
        "опыт", "стаж", "образование", "сертифик", "диплом",
        "мастер", "профессионал", "методик", "разбор", "кейс",
    ]
    hits = sum(1 for m in expert_markers if m in desc)
    score += min(hits, 5)

    # Penalize aggregator / news channels
    agg_markers = ["новости", "подборк", "мемы", "юмор", "анекдот", "сборник"]
    if any(m in desc for m in agg_markers):
        score = max(score - 4, 1)

    return min(score, 10)


def score_loyalty(ch: ChannelData) -> int:
    """2. Лояльность — ER, реакции, вовлечённость."""
    if ch.er >= 50:
        return 10
    if ch.er >= 40:
        return 9
    if ch.er >= 30:
        return 8
    if ch.er >= 25:
        return 7
    if ch.er >= 20:
        return 6
    if ch.er >= 15:
        return 5
    if ch.er >= 10:
        return 4
    if ch.er >= 5:
        return 3
    return 2


def score_solvency(ch: ChannelData) -> int:
    """3. Платёжеспособность — ниша с деньгами."""
    cat = ch.category.lower()
    desc = (ch.description + " " + ch.name).lower()

    if any(n in cat or n in desc for n in PREMIUM_NICHES):
        return 9

    mid_niches = {"образование", "education", "родители", "parents", "отношения", "relationships"}
    if any(n in cat or n in desc for n in mid_niches):
        return 7

    return 5


def score_regularity(ch: ChannelData) -> int:
    """4. Регулярность — частота постов."""
    ppw = ch.posts_per_week
    if ppw >= 5:
        return 10
    if ppw >= 3:
        return 8
    if ppw >= 2:
        return 7
    if ppw >= 1:
        return 5
    if ppw > 0:
        return 3
    return 2  # unknown or no data


def score_size(ch: ChannelData) -> int:
    """5. Размер — sweet spot для первого запуска."""
    s = ch.subscribers
    # Ideal: 2000-5000
    if 2000 <= s <= 5000:
        return 10
    if 5000 < s <= 7000:
        return 9
    if 1500 <= s < 2000 or 7000 < s <= 10000:
        return 7
    if 1000 <= s < 1500:
        return 6
    return 4


def score_no_monetization(ch: ChannelData) -> int:
    """6. Отсутствие монетизации — канал ещё не зарабатывает."""
    if not ch.has_ads:
        return 10
    return 4


def score_contact(ch: ChannelData) -> int:
    """7. Контакт — можно ли связаться с автором."""
    if ch.has_contact:
        return 10
    if ch.username:
        return 6
    return 3


def score_channel(ch: ChannelData) -> dict:
    """Full scoring: returns dict with individual scores and total."""
    scores = {
        "expertise": score_expertise(ch),
        "loyalty": score_loyalty(ch),
        "solvency": score_solvency(ch),
        "regularity": score_regularity(ch),
        "size": score_size(ch),
        "no_monetization": score_no_monetization(ch),
        "contact": score_contact(ch),
    }
    scores["total"] = sum(scores.values())
    return scores


SCORE_LABELS = {
    "expertise": "Экспертность",
    "loyalty": "Лояльность",
    "solvency": "Платёжеспособность",
    "regularity": "Регулярность",
    "size": "Размер",
    "no_monetization": "Нет монетизации",
    "contact": "Контакт",
}

SCORE_EMOJI = {
    "expertise": "🎓",
    "loyalty": "❤️",
    "solvency": "💰",
    "regularity": "📅",
    "size": "👥",
    "no_monetization": "🔓",
    "contact": "📩",
}


def format_score_card(ch: ChannelData, scores: dict, rank: int = 0) -> str:
    """Format a nice text card for Telegram."""
    header = f"{'#' + str(rank) + ' ' if rank else ''}*{ch.name}*"
    if ch.username:
        header += f" (@{ch.username})"

    lines = [
        header,
        f"👥 Подписчики: *{ch.subscribers:,}*".replace(",", " "),
        f"📊 ER: *{ch.er:.1f}%*",
        f"👁 Ср. охват: *{ch.avg_views:,}*".replace(",", " "),
        f"📝 Постов/нед: *{ch.posts_per_week:.1f}*",
        "",
        "📋 *Скоринг:*",
    ]

    for key in ["expertise", "loyalty", "solvency", "regularity", "size", "no_monetization", "contact"]:
        emoji = SCORE_EMOJI[key]
        label = SCORE_LABELS[key]
        val = scores[key]
        bar = "█" * val + "░" * (10 - val)
        lines.append(f"{emoji} {label}: {bar} {val}/10")

    total = scores["total"]
    grade = "🔥 A+" if total >= 60 else "✅ A" if total >= 50 else "👍 B" if total >= 40 else "⚡ C"
    lines.append(f"\n🏆 *Итого: {total}/70* {grade}")

    if ch.description:
        lines.append(f"\n📝 _{ch.description[:100]}_")

    lines.append(f"\n🔗 [TGStat]({ch.url})")

    return "\n".join(lines)
