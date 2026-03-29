"""TGStat.ru parser — scrapes channel listings by category."""

import aiohttp
from bs4 import BeautifulSoup
from dataclasses import dataclass
from typing import Optional
import re
import asyncio

BASE = "https://tgstat.ru"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Map of Russian niche names to tgstat category slugs
NICHE_MAP = {
    "психология": "psychology",
    "здоровье": "health",
    "медицина": "medicine",
    "питание": "food",
    "еда": "food",
    "фитнес": "sport",
    "спорт": "sport",
    "бизнес": "business",
    "маркетинг": "marketing",
    "финансы": "economics",
    "экономика": "economics",
    "крипто": "crypto",
    "криптовалюта": "crypto",
    "образование": "education",
    "технологии": "technology",
    "it": "technology",
    "дизайн": "design",
    "красота": "beauty",
    "мода": "fashion",
    "путешествия": "travel",
    "отношения": "relationships",
    "саморазвитие": "self_development",
    "эзотерика": "esoterics",
    "юмор": "humor",
    "музыка": "music",
    "кино": "movies",
    "книги": "books",
    "родители": "parents",
    "дети": "parents",
    "детско-родительские": "parents",
}


@dataclass
class ChannelData:
    name: str
    username: str
    url: str
    subscribers: int
    er: float  # engagement rate %
    avg_views: int
    avg_reactions: int
    posts_per_week: float
    description: str
    has_contact: bool
    has_ads: bool
    category: str


def _parse_number(text: str) -> int:
    """Parse '2.5K', '10K', '1.2M' etc. into int."""
    text = text.strip().replace(" ", "").replace("\xa0", "")
    text = text.upper()
    multiplier = 1
    if text.endswith("K") or text.endswith("К"):
        multiplier = 1000
        text = text[:-1]
    elif text.endswith("M") or text.endswith("М"):
        multiplier = 1_000_000
        text = text[:-1]
    try:
        return int(float(text.replace(",", ".")) * multiplier)
    except (ValueError, TypeError):
        return 0


def _parse_float(text: str) -> float:
    """Parse percentage string like '24.5%' into float."""
    text = text.strip().replace("%", "").replace(",", ".").replace(" ", "")
    try:
        return float(text)
    except (ValueError, TypeError):
        return 0.0


async def fetch_page(session: aiohttp.ClientSession, url: str) -> Optional[str]:
    """Fetch a page with retries."""
    for attempt in range(3):
        try:
            async with session.get(url, headers=HEADERS, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    return await resp.text()
                if resp.status == 429:
                    await asyncio.sleep(2 * (attempt + 1))
                    continue
        except (aiohttp.ClientError, asyncio.TimeoutError):
            await asyncio.sleep(1)
    return None


async def parse_channel_page(session: aiohttp.ClientSession, channel_url: str) -> Optional[ChannelData]:
    """Parse individual channel page for detailed metrics."""
    html = await fetch_page(session, channel_url)
    if not html:
        return None

    soup = BeautifulSoup(html, "lxml")

    # Channel name
    name_el = soup.select_one("h1.channel-header-title, h1")
    name = name_el.get_text(strip=True) if name_el else "Unknown"

    # Username
    username = ""
    username_el = soup.select_one("a.channel-header-link, .username")
    if username_el:
        username = username_el.get_text(strip=True).lstrip("@")
    if not username:
        match = re.search(r"t\.me/(\w+)", channel_url)
        if match:
            username = match.group(1)

    # Subscribers
    subs = 0
    subs_el = soup.select_one("[data-value][data-type='subscribers'], .channel-info-item .counter")
    if subs_el:
        subs = _parse_number(subs_el.get_text())
    if subs == 0:
        for item in soup.select(".channel-info-item, .stat-item"):
            text = item.get_text()
            if "подписчик" in text.lower():
                nums = re.findall(r"[\d\s.,]+[KkКкMmМм]?", text)
                if nums:
                    subs = _parse_number(nums[0])
                    break

    # ER
    er = 0.0
    er_el = soup.select_one("[data-type='er'], .er-value")
    if er_el:
        er = _parse_float(er_el.get_text())
    if er == 0:
        for item in soup.select(".channel-info-item, .stat-item"):
            text = item.get_text()
            if "er" in text.lower() or "вовлечён" in text.lower():
                match = re.search(r"([\d.,]+)\s*%", text)
                if match:
                    er = _parse_float(match.group(1))
                    break

    # Average views
    avg_views = 0
    for item in soup.select(".channel-info-item, .stat-item"):
        text = item.get_text()
        if "охват" in text.lower() or "просмотр" in text.lower():
            nums = re.findall(r"[\d\s.,]+[KkКкMmМм]?", text)
            if nums:
                avg_views = _parse_number(nums[0])
                break

    # Average reactions
    avg_reactions = 0
    for item in soup.select(".channel-info-item, .stat-item"):
        text = item.get_text()
        if "реакци" in text.lower():
            nums = re.findall(r"[\d\s.,]+[KkКкMmМм]?", text)
            if nums:
                avg_reactions = _parse_number(nums[0])
                break

    # Posts per week (estimate from posting frequency)
    posts_per_week = 0.0
    for item in soup.select(".channel-info-item, .stat-item"):
        text = item.get_text().lower()
        if "публикац" in text or "пост" in text:
            match = re.search(r"([\d.,]+)", text)
            if match:
                val = float(match.group(1).replace(",", "."))
                if "день" in text or "day" in text:
                    posts_per_week = val * 7
                elif "недел" in text or "week" in text:
                    posts_per_week = val
                elif "месяц" in text or "month" in text:
                    posts_per_week = val / 4.3
                else:
                    posts_per_week = val
                break

    # Description
    desc_el = soup.select_one(".channel-description, .channel-info-description")
    description = desc_el.get_text(strip=True)[:200] if desc_el else ""

    # Contact info
    page_text = soup.get_text().lower()
    has_contact = any(
        marker in page_text
        for marker in ["@", "связь", "контакт", "написать", "обратная связь", "dm", "лс"]
    )

    # Ads presence
    has_ads = any(
        marker in page_text
        for marker in ["реклам", "размещение", "прайс", "сотрудничеств", "партнёр"]
    )

    # Category
    cat_el = soup.select_one(".channel-info-category a, .breadcrumb a:last-child")
    category = cat_el.get_text(strip=True) if cat_el else ""

    return ChannelData(
        name=name,
        username=username,
        url=channel_url,
        subscribers=subs,
        er=er,
        avg_views=avg_views,
        avg_reactions=avg_reactions,
        posts_per_week=posts_per_week,
        description=description,
        has_contact=has_contact,
        has_ads=has_ads,
        category=category,
    )


async def search_channels_by_niche(niche: str) -> list[ChannelData]:
    """Search tgstat for channels in a given niche, filter by subs and ER."""
    slug = NICHE_MAP.get(niche.lower().strip(), niche.lower().strip())
    catalog_url = f"{BASE}/ratings/channels/category/{slug}"

    channels: list[ChannelData] = []

    async with aiohttp.ClientSession() as session:
        # Fetch catalog page
        html = await fetch_page(session, catalog_url)
        if not html:
            # Try search as fallback
            search_url = f"{BASE}/channels/search?q={niche}"
            html = await fetch_page(session, search_url)
        if not html:
            return []

        soup = BeautifulSoup(html, "lxml")

        # Extract channel links from the listing
        channel_links = []
        for link in soup.select("a[href*='/channel/']"):
            href = link.get("href", "")
            if "/channel/@" in href or "/channel/" in href:
                full_url = href if href.startswith("http") else BASE + href
                if full_url not in channel_links:
                    channel_links.append(full_url)
            if len(channel_links) >= 30:  # limit to avoid timeout
                break

        # Parse each channel
        tasks = [parse_channel_page(session, url) for url in channel_links]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, ChannelData):
                # Filter: 1000-10000 subs, ER > 20%
                if 1000 <= result.subscribers <= 10000 and result.er > 20:
                    channels.append(result)

    return channels


async def audit_single_channel(channel_input: str) -> Optional[ChannelData]:
    """Audit a single channel by username or URL."""
    # Normalize input to tgstat URL
    channel_input = channel_input.strip().lstrip("@")

    if "tgstat.ru" in channel_input:
        tgstat_url = channel_input
    elif "t.me/" in channel_input:
        username = channel_input.split("t.me/")[-1].strip("/")
        tgstat_url = f"{BASE}/channel/@{username}"
    else:
        tgstat_url = f"{BASE}/channel/@{channel_input}"

    async with aiohttp.ClientSession() as session:
        return await parse_channel_page(session, tgstat_url)
