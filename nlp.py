import re

from parser import parse_schedule


def normalize_text(message: str):
    text = message.lower().strip()

    replacements = {
        # =========================
        # PRONOUN / GAYA BICARA
        # =========================
        "gue": "gua",
        "gw": "gua",
        "gwe": "gua",

        # =========================
        # WAKTU
        # =========================
        "malem": "malam",
        "mlm": "malam",

        "siang": "siang",

        # =========================
        # NEGATION
        # =========================
        "gak": "ga",
        "nggak": "ga",
        "enggak": "ga",
        "ngga": "ga",
        "gk": "ga",

        # =========================
        # DELETE
        # =========================
        "batalin": "hapus jadwal",
        "batalkan": "hapus jadwal",
        "cancel": "hapus jadwal",
        "cancelin": "hapus jadwal",

        # =========================
        # UPDATE
        # =========================
        "majuin": "pindahin",
        "mundurin": "pindahin",
        "geser": "pindahin",
        "pindahkan": "pindahin",
        "pindahin jadwal": "pindahin",

        # =========================
        # SCHEDULE WORDS
        # =========================
        "schedule": "jadwal",
        "agenda": "jadwal",
    }

    for old, new in replacements.items():
        text = re.sub(
            rf"\b{re.escape(old)}\b",
            new,
            text
        )

    # Rapihin spasi
    text = re.sub(
        r"\s+",
        " ",
        text
    ).strip()

    return text


def detect_intent(text: str):

    # ==================================================
    # UPDATE EVENT
    # ==================================================

    update_patterns = [
        r"\bpindahin\b",
        r"\bubah jadwal\b",
        r"\bubah\b.*\bjadwal\b",
        r"\breschedule\b",
        r"\bgeser\b",
        r"\bmaju\b.*\bjadwal\b",
        r"\bmundur\b.*\bjadwal\b",
    ]

    for pattern in update_patterns:
        if re.search(pattern, text):
            return "UPDATE_EVENT"

    # ==================================================
    # DELETE EVENT
    # ==================================================

    delete_patterns = [
        r"\bhapus jadwal\b",
        r"\bhapus event\b",
        r"\bhapus\b.*\bjadwal\b",
        r"\bcancel jadwal\b",
        r"\bbatal\b.*\bjadwal\b",
    ]

    for pattern in delete_patterns:
        if re.search(pattern, text):
            return "DELETE_EVENT"

    # ==================================================
    # READ SCHEDULE
    # ==================================================

    read_patterns = [

        # Jadwal
        r"\bjadwal gua\b",
        r"\bjadwal saya\b",
        r"\bjadwal gue\b",
        r"\bcek jadwal\b",
        r"\blihat jadwal\b",
        r"^jadwal (hari ini|besok|lusa|minggu depan)$",

        # Ada apa
        r"\bada jadwal apa\b",
        r"\bada apaan\b",
        r"\bgua ada apa\b",
        r"\bgua ada apaan\b",
        r"\bgue ada apa\b",
        r"\bgue ada apaan\b",

        # Kesibukan
        r"\bkesibukan gua\b",
        r"\bkesibukan saya\b",
        r"\bgua sibuk\b",
        r"\bgue sibuk\b",
        r"\bsaya sibuk\b",

        # Busy / free
        r"\bsibuk ga\b",
        r"\bsibuk gak\b",
        r"\bkosong ga\b",
        r"\bkosong gak\b",

        # Free time
        r"\bwaktu kosong\b",
        r"\bslot kosong\b",
        r"\bjam kosong\b",
        r"\byang kosong jam berapa\b",

    ]

    for pattern in read_patterns:
        if re.search(pattern, text):
            return "READ_SCHEDULE"

    # ==================================================
    # DEFAULT
    # ==================================================

    return "CREATE_EVENT"


def interpret_message(message: str):

    normalized_text = normalize_text(message)

    intent = detect_intent(
        normalized_text
    )

    result = {
        "original_text": message,
        "normalized_text": normalized_text,
        "intent": intent,
        "schedule": None,
    }

    # ==================================================
    # CREATE EVENT
    # ==================================================

    if intent == "CREATE_EVENT":

        result["schedule"] = parse_schedule(
            normalized_text
        )

    return result