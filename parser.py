import re
from datetime import datetime, timedelta

from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Jakarta")


def now_jakarta():
    return datetime.now(TIMEZONE)

DAY_NAMES = {
    "senin": 0,
    "selasa": 1,
    "rabu": 2,
    "kamis": 3,
    "jumat": 4,
    "sabtu": 5,
    "minggu": 6,
}

MONTH_NAMES = {
    "januari": 1,
    "februari": 2,
    "maret": 3,
    "april": 4,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "agustus": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "desember": 12,
}

# Pola "jam 8 malam" / "jam 19:30".
# (?<!\d) dan (?<!\d\s) artinya: jangan cocok kalau "jam" didahului angka,
# supaya "1 jam 30 menit" tidak kebaca sebagai "jam 30".
JAM_BIASA_RE = (
    r"(?<!\d)(?<!\d\s)jam\s+"
    r"(\d{1,2})"
    r"(?:[:.](\d{2}))?"
    r"(?:-an)?"
    r"\s*(pagi|siang|sore|malam)?"
)

# ==================================================
# DATE PARSER
# ==================================================

def parse_date_reference(text: str):
    text = text.lower().strip()

    now = now_jakarta()
    today = now.date()

    # =========================
    # RELATIVE DATE
    # =========================
    if "hari ini" in text:
        return today

    if "lusa" in text:
        return (
            now + timedelta(days=2)
        ).date()

    if "besok" in text:
        return (
            now + timedelta(days=1)
        ).date()

    if "minggu depan" in text:
        return today + timedelta(days=7)

    # =========================
    # DAY NAME
    # contoh:
    # senin
    # senin depan
    # =========================
    for day_name, target_weekday in DAY_NAMES.items():

        if re.search(
            rf"\b{day_name}\s+depan\b",
            text
        ):
            days_ahead = (
                target_weekday
                - today.weekday()
            ) % 7

            if days_ahead == 0:
                days_ahead = 7

            return (
                today
                + timedelta(days=days_ahead)
            )

        if re.search(
            rf"\b{day_name}\b",
            text
        ):
            days_ahead = (
                target_weekday
                - today.weekday()
            ) % 7

            return (
                today
                + timedelta(days=days_ahead)
            )

    # =========================
    # "20 september"
    # "20 september 2026"
    # =========================
    month_pattern = (
        r"\b(\d{1,2})\s+"
        r"(januari|februari|maret|april|mei|juni|"
        r"juli|agustus|september|oktober|november|desember)"
        r"(?:\s+(\d{4}))?\b"
    )

    match = re.search(
        month_pattern,
        text
    )

    if match:
        day = int(
            match.group(1)
        )

        month = MONTH_NAMES[
            match.group(2)
        ]

        year = (
            int(match.group(3))
            if match.group(3)
            else today.year
        )

        try:
            target_date = datetime(
                year,
                month,
                day
            ).date()

            # Kalau tahun tidak disebut
            # dan tanggalnya sudah lewat,
            # anggap tahun depan
            if (
                not match.group(3)
                and target_date < today
            ):
                target_date = datetime(
                    year + 1,
                    month,
                    day
                ).date()

            return target_date

        except ValueError:
            return None

    # =========================
    # "tanggal 20"
    # =========================
    match = re.search(
        r"\btanggal\s+(\d{1,2})\b",
        text
    )

    if match:
        day = int(
            match.group(1)
        )

        year = today.year
        month = today.month

        try:
            target_date = datetime(
                year,
                month,
                day
            ).date()

            # Kalau tanggal bulan ini sudah lewat,
            # pindah ke bulan depan
            if target_date < today:

                if month == 12:
                    year += 1
                    month = 1
                else:
                    month += 1

                target_date = datetime(
                    year,
                    month,
                    day
                ).date()

            return target_date

        except ValueError:
            return None

    return None


# ==================================================
# TIME PARSER
# ==================================================

def convert_hour_period(hour, period):
    if period == "pagi":
        return 0 if hour == 12 else hour

    if period == "siang":
        return hour if hour >= 10 else hour + 12

    if period == "sore":
        return hour + 12 if hour < 12 else hour

    if period == "malam":
        if hour == 12:
            return 0
        return hour + 12 if hour >= 6 else hour

    return hour

def resolve_ambiguous_time(
    hour,
    minute,
    period,
    is_half=False
):
    """
    Mengubah jam ambigu berdasarkan jawaban user.

    Contoh:
    jam 8 + malam -> 20:00
    jam 8 + pagi  -> 08:00
    setengah 8 + malam -> 19:30
    jam 12 + malam -> 00:00
    """

    hour = convert_hour_period(hour, period)

    if is_half:
        hour = (hour - 1) % 24

    return f"{hour:02d}:{minute:02d}"


def parse_time_reference(text: str):
    text = text.lower().strip()

    # =========================
    # "setengah 8 malam"
    # =========================
    half_pattern = (
        r"(?:jam\s+)?setengah\s+"
        r"(\d{1,2})"
        r"\s*(pagi|siang|sore|malam)?"
    )

    match = re.search(
        half_pattern,
        text
    )

    if match:
        target_hour = int(
            match.group(1)
        )

        period = match.group(2)

        # Kalau "setengah 8" tanpa pagi/malam,
        # kita anggap ambigu
        if not period and 1 <= target_hour <= 12:
            return {
                "time": None,
                "ambiguous": True,
                "hour": target_hour,
                "minute": 30,
            }

        hour = convert_hour_period(
            target_hour,
            period
        ) - 1

        if hour < 0:
            hour = 23

        return {
            "time": f"{hour:02d}:30",
            "ambiguous": False,
            "hour": hour,
            "minute": 30,
        }

    # =========================
    # "jam 19:30"
    # "jam 8 malam"
    # "jam 8"
    # =========================
    match = re.search(JAM_BIASA_RE, text)

    if match:
        hour = int(
            match.group(1)
        )

        minute = int(
            match.group(2) or 0
        )

        period = match.group(3)

        if (
            hour > 23
            or minute > 59
        ):
            return {
                "time": None,
                "ambiguous": False,
                "hour": None,
                "minute": None,
            }

        # 13–23 udah jelas 24-hour format
        if hour > 12:
            return {
                "time": f"{hour:02d}:{minute:02d}",
                "ambiguous": False,
                "hour": hour,
                "minute": minute,
            }

        # 1–12 TANPA pagi/siang/sore/malam
        if not period:
            return {
                "time": None,
                "ambiguous": True,
                "hour": hour,
                "minute": minute,
            }

        hour = convert_hour_period(
            hour,
            period
        )

        return {
            "time": f"{hour:02d}:{minute:02d}",
            "ambiguous": False,
            "hour": hour,
            "minute": minute,
        }

    return {
        "time": None,
        "ambiguous": False,
        "hour": None,
        "minute": None,
    }


# ==================================================
# DURATION PARSER
# ==================================================

def parse_duration(text: str):
    text = text.lower().strip()

    # =========================
    # HAPUS INFORMASI TANGGAL
    # =========================
    text = remove_date_text(text)

    # =========================
    # HAPUS INFORMASI JAM MULAI
    # contoh:
    # setengah 8 malam
    # jam 7 malam
    # jam 19:30
    # =========================

    # "setengah 8 malam"
    text = re.sub(
        (
            r"(?:jam\s+)?setengah\s+"
            r"\d{1,2}"
            r"\s*(?:pagi|siang|sore|malam)?"
        ),
        "",
        text
    )

    # "jam 7 malam", "jam 19:30", dll
    text = re.sub(JAM_BIASA_RE, "", text)

    # =========================
    # BARU CARI DURASI
    # =========================
    hours = 0
    minutes = 0

    hour_match = re.search(
        r"\b(\d+)\s*jam\b",
        text
    )

    minute_match = re.search(
        r"\b(\d+)\s*menit\b",
        text
    )

    if hour_match:
        hours = int(
            hour_match.group(1)
        )

    if minute_match:
        minutes = int(
            minute_match.group(1)
        )

    total_minutes = (
        hours * 60
        + minutes
    )

    if total_minutes > 0:
        return total_minutes

    return None


# ==================================================
# REMOVE DATE FROM TITLE
# ==================================================

def remove_date_text(text: str):
    # Relative
    text = re.sub(
        r"\bhari ini\b",
        "",
        text
    )

    text = re.sub(
        r"\bbesok\b",
        "",
        text
    )

    text = re.sub(
        r"\blusa\b",
        "",
        text
    )

    # Day names
    for day_name in DAY_NAMES:

        text = re.sub(
            rf"\b{day_name}\s+depan\b",
            "",
            text
        )

        text = re.sub(
            rf"\b{day_name}\b",
            "",
            text
        )

    # tanggal 20
    text = re.sub(
        r"\btanggal\s+\d{1,2}\b",
        "",
        text
    )

    # 20 september / 20 september 2026
    text = re.sub(
        (
            r"\b\d{1,2}\s+"
            r"(?:januari|februari|maret|april|mei|juni|"
            r"juli|agustus|september|oktober|november|desember)"
            r"(?:\s+\d{4})?\b"
        ),
        "",
        text
    )

    return text


# ==================================================
# MAIN SCHEDULE PARSER
# ==================================================

def parse_schedule(message: str):
    text = message.lower().strip()

    result = {
    "title": None,
    "date": None,
    "start_time": None,
    "duration_minutes": None,
    "time_ambiguous": False,
    "ambiguous_hour": None,
    "ambiguous_minute": None,
    }

    # =========================
    # DATE
    # =========================
    target_date = parse_date_reference(
        text
    )

    if target_date:
        result["date"] = (
            target_date.isoformat()
        )

    # =========================
    # TIME
    # =========================
    time_result = parse_time_reference(
    text
    )

    result["start_time"] = time_result[
        "time"
    ]

    result["time_ambiguous"] = time_result[
        "ambiguous"
    ]

    result["ambiguous_hour"] = time_result[
        "hour"
    ]

    result["ambiguous_minute"] = time_result[
        "minute"
    ]

    # =========================
    # DURATION
    # =========================
    result["duration_minutes"] = (
        parse_duration(
            text
        )
    )

    # =========================
    # TITLE
    # =========================
    title = text

    title = remove_date_text(
        title
    )

    # setengah 8 malam
    title = re.sub(
        (
            r"(?:jam\s+)?setengah\s+"
            r"\d{1,2}"
            r"\s*(?:pagi|siang|sore|malam)?"
        ),
        "",
        title
    )

    # jam biasa
    title = re.sub(JAM_BIASA_RE, "", title)

    # duration
    title = re.sub(
        r"\d+\s*jam",
        "",
        title
    )

    title = re.sub(
        r"\d+\s*menit",
        "",
        title
    )

    # Bersihin kata filler sederhana
    title = re.sub(
        r"\b(?:mau|pengen)\b",
        "",
        title
    )

    title = re.sub(
        r"\s+",
        " ",
        title
    ).strip()

    if title:
        result["title"] = title

    return result