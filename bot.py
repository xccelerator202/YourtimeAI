import os
import re
import logging
from datetime import datetime, timedelta

from calendar_service import (
    create_event,
    get_events_for_date,
    check_conflict,
    find_next_available_slot,
    find_events_by_title,
    delete_event,
    update_event,
)

from dotenv import load_dotenv
from nlp import interpret_message
from parser import (
    JAM_BIASA_RE,
    now_jakarta,
    resolve_ambiguous_time,
    parse_date_reference,
    parse_time_reference,
    parse_duration,
    remove_date_text,
)

from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)


# ==================================================
# ENV
# ==================================================

load_dotenv()
logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_USER_IDS = {
    int(user_id)
    for user_id in os.getenv("ALLOWED_USER_IDS", "").split(",")
    if user_id.strip()
}

if not ALLOWED_USER_IDS:
    raise SystemExit(
        "ALLOWED_USER_IDS belum diisi di .env. "
        "Bot dihentikan demi keamanan."
    )

user_filter = filters.User(user_id=ALLOWED_USER_IDS)


# ==================================================
# HELPER FUNCTIONS
# ==================================================

def get_relative_date(text: str):
    return parse_date_reference(text)


def format_event_line(event):
    title = event.get(
        "summary",
        "Tanpa judul"
    )

    start = event["start"].get(
        "dateTime"
    )

    end = event["end"].get(
        "dateTime"
    )

    if start and end:
        start_dt = datetime.fromisoformat(
            start
        )

        end_dt = datetime.fromisoformat(
            end
        )

        return (
            f"🕐 {start_dt.strftime('%H:%M')} - "
            f"{end_dt.strftime('%H:%M')} "
            f"— {title}\n"
        )

    return (
        f"📌 All day — {title}\n"
    )


def format_duration(duration_minutes):
    hours = duration_minutes // 60
    minutes = duration_minutes % 60

    parts = []

    if hours:
        parts.append(
            f"{hours} jam"
        )

    if minutes:
        parts.append(
            f"{minutes} menit"
        )

    return " ".join(parts)



def get_missing_create_field(data):
    """Cari data CREATE EVENT yang masih kurang."""

    if not data.get("date"):
        return "date"

    if data.get("time_ambiguous"):
        return "time_ambiguous"

    if not data.get("start_time"):
        return "time"

    if not data.get("duration_minutes"):
        return "duration"

    if not data.get("title"):
        return "title"

    return None


async def ask_for_missing_create_field(
    update,
    data,
    missing_field
):
    """Kirim pertanyaan follow-up sesuai data yang masih kurang."""

    if missing_field == "date":
        await update.message.reply_text(
            "Tanggalnya kapan bro?"
        )
        return

    if missing_field == "time":
        await update.message.reply_text(
            "Jam berapa bro?"
        )
        return

    if missing_field == "duration":
        await update.message.reply_text(
            "Berapa lama bro? "
            "Contoh: 1 jam atau 30 menit."
        )
        return

    if missing_field == "title":
        await update.message.reply_text(
            "Kegiatannya apa bro?"
        )
        return

    if missing_field == "time_ambiguous":
        hour = data.get("ambiguous_hour")
        minute = data.get("ambiguous_minute") or 0

        if data.get("is_half"):
            await update.message.reply_text(
                f"Setengah {hour} itu "
                "pagi, siang, sore, "
                "atau malam bro?"
            )
        elif minute:
            await update.message.reply_text(
                f"Jam {hour}:{minute:02d} itu "
                "pagi, siang, sore, "
                "atau malam bro?"
            )
        else:
            await update.message.reply_text(
                f"Jam {hour} itu "
                "pagi, siang, sore, "
                "atau malam bro?"
            )


async def create_calendar_event_from_data(
    update,
    context,
    data
):
    """
    Create event setelah semua data sudah lengkap.
    Termasuk conflict detection.
    """

    conflicts = check_conflict(
        date_str=data["date"],
        start_time=data["start_time"],
        duration_minutes=data[
            "duration_minutes"
        ]
    )

    if conflicts:
        response = (
            "⚠️ Jadwal bentrok bro!\n\n"
        )

        for event in conflicts:
            response += format_event_line(
                event
            )

        response += (
            "\nJadwal baru belum gue tambahin "
            "ke Calendar.\n"
            "Coba tanya: "
            "\"yang kosong jam berapa?\""
        )

        context.user_data[
            "pending_event"
        ] = data

        await update.message.reply_text(
            response
        )

        return

    try:
        create_event(
            title=data["title"],
            date=data["date"],
            start_time=data[
                "start_time"
            ],
            duration_minutes=data[
                "duration_minutes"
            ]
        )

        duration_text = format_duration(
            data["duration_minutes"]
        )

        await update.message.reply_text(
            "✅ Jadwal berhasil ditambahkan!\n\n"
            f"📌 Kegiatan: "
            f"{data['title'].title()}\n"
            f"📅 Tanggal: "
            f"{data['date']}\n"
            f"🕐 Mulai: "
            f"{data['start_time']}\n"
            f"⏱ Durasi: "
            f"{duration_text}"
        )

    except Exception as error:
        print(
            f"Calendar error: {error}"
        )

        await update.message.reply_text(
            "❌ Gagal menambahkan jadwal "
            "ke Google Calendar."
        )


# ==================================================
# UPDATE PARSER
# ==================================================

def parse_update_request(text: str):
    text = text.lower().strip()

    # =========================
    # DATE
    # =========================

    target_date = parse_date_reference(
        text
    )

    # =========================
    # TIME
    # =========================

    time_result = parse_time_reference(
        text
    )

    new_time = time_result[
        "time"
    ]

    time_ambiguous = time_result[
        "ambiguous"
    ]

    ambiguous_hour = time_result[
        "hour"
    ]

    ambiguous_minute = time_result[
        "minute"
    ]

    is_half = bool(
        re.search(
            r"(?:jam\s+)?setengah\s+\d{1,2}",
            text
        )
    )

    # =========================
    # TITLE
    # =========================

    title_query = text

    title_query = remove_date_text(
        title_query
    )

    remove_words = [
        "pindahin",
        "pindahkan",
        "pindah jadwal",
        "ubah jadwal",
        "reschedule",
        " ke ",
        " jadi ",
    ]

    for word in remove_words:
        title_query = title_query.replace(
            word,
            " "
        )

    # setengah 8 malam
    title_query = re.sub(
        (
            r"(?:jam\s+)?setengah\s+"
            r"\d{1,2}"
            r"\s*(?:pagi|siang|sore|malam)?"
        ),
        "",
        title_query
    )

    # jam 7 / jam 7 malam / jam 19:30
    title_query = re.sub(JAM_BIASA_RE, "", title_query)

    title_query = re.sub(
        r"\s+",
        " ",
        title_query
    ).strip()

    return {
        "title": title_query,

        "date": (
            target_date.isoformat()
            if target_date
            else None
        ),

        "new_time": new_time,

        "time_ambiguous":
            time_ambiguous,

        "ambiguous_hour":
            ambiguous_hour,

        "ambiguous_minute":
            ambiguous_minute,

        "is_half":
            is_half,
    }


# ==================================================
# COMMANDS
# ==================================================

async def start_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    await update.message.reply_text(
        "Halo! Gue YourtimeAI 👋\n\n"
        "Gue bakal bantu ngatur jadwal lu "
        "lewat chat biasa.\n\n"
        "Coba ketik /help buat lihat "
        "fitur yang tersedia."
    )


async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    await update.message.reply_text(
        "Perintah YourtimeAI:\n\n"

        "/start - Mulai bot\n"
        "/help - Lihat bantuan\n"
        "/schedule - Lihat jadwal besok\n\n"

            "/cancel - Batalin pertanyaan yang lagi jalan\n"

        "Contoh bikin jadwal:\n"
        "\"senin depan jam setengah 8 malam "
        "belajar Python 2 jam\"\n\n"

        "Contoh cek jadwal:\n"
        "\"jumat depan gue ada apaan?\"\n\n"

        "Contoh pindahin jadwal:\n"
        "\"majuin belajar SQL besok "
        "jadi jam 7 malam\"\n\n"

        "Contoh hapus jadwal:\n"
        "\"hapus jadwal meeting tanggal 20\""
    )


async def schedule_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    tomorrow = (
        now_jakarta()
        + timedelta(days=1)
    ).date().isoformat()

    events = get_events_for_date(
        tomorrow
    )

    if not events:
        await update.message.reply_text(
            "📅 Besok belum ada jadwal bro."
        )
        return

    response = (
        "📅 Jadwal lu besok:\n\n"
    )

    for event in events:
        response += format_event_line(
            event
        )

    await update.message.reply_text(
        response
    )


# ==================================================
# MAIN MESSAGE HANDLER
# ==================================================

async def reply_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user_message = update.message.text

    interpretation = interpret_message(
        user_message
    )

    text = interpretation[
        "normalized_text"
    ]

    intent = interpretation[
        "intent"
    ]

    # ==================================================
    # INCOMPLETE CREATE FOLLOW-UP
    # ==================================================

    incomplete_create = context.user_data.get(
        "incomplete_create"
    )

    if incomplete_create:
        missing_field = context.user_data.get(
            "missing_field"
        )

        # ------------------------------
        # TANGGAL
        # ------------------------------
        if missing_field == "date":
            target_date = parse_date_reference(
                text
            )

            if not target_date:
                await update.message.reply_text(
                    "Tanggalnya kapan bro?"
                )
                return

            incomplete_create["date"] = (
                target_date.isoformat()
            )

        # ------------------------------
        # JAM
        # ------------------------------
        elif missing_field == "time":
            time_result = parse_time_reference(
                text
            )

            if time_result["ambiguous"]:
                incomplete_create[
                    "time_ambiguous"
                ] = True

                incomplete_create[
                    "ambiguous_hour"
                ] = time_result["hour"]

                incomplete_create[
                    "ambiguous_minute"
                ] = time_result["minute"]

                incomplete_create[
                    "is_half"
                ] = bool(
                    re.search(
                        r"(?:jam\s+)?setengah\s+\d{1,2}",
                        text
                    )
                )

                context.user_data.pop(
                    "incomplete_create",
                    None
                )

                context.user_data.pop(
                    "missing_field",
                    None
                )

                context.user_data[
                    "ambiguous_create"
                ] = incomplete_create

                await ask_for_missing_create_field(
                    update,
                    incomplete_create,
                    "time_ambiguous"
                )
                return

            if not time_result["time"]:
                await update.message.reply_text(
                    "Jam berapa bro?"
                )
                return

            incomplete_create["start_time"] = (
                time_result["time"]
            )

        # ------------------------------
        # DURASI
        # ------------------------------
        elif missing_field == "duration":
            duration = parse_duration(
                text
            )

            if not duration:
                await update.message.reply_text(
                    "Berapa lama bro? "
                    "Contoh: 1 jam atau 30 menit."
                )
                return

            incomplete_create[
                "duration_minutes"
            ] = duration

        # ------------------------------
        # JUDUL / KEGIATAN
        # ------------------------------
        elif missing_field == "title":
            title = text.strip()

            if not title:
                await update.message.reply_text(
                    "Kegiatannya apa bro?"
                )
                return

            incomplete_create["title"] = title

        next_missing = get_missing_create_field(
            incomplete_create
        )

        if next_missing:
            context.user_data[
                "incomplete_create"
            ] = incomplete_create

            context.user_data[
                "missing_field"
            ] = next_missing

            await ask_for_missing_create_field(
                update,
                incomplete_create,
                next_missing
            )
            return

        # Data sudah lengkap
        context.user_data.pop(
            "incomplete_create",
            None
        )

        context.user_data.pop(
            "missing_field",
            None
        )

        await create_calendar_event_from_data(
            update,
            context,
            incomplete_create
        )
        return

    # ==================================================
    # AMBIGUITY FOLLOW-UP:
    # CREATE EVENT
    # ==================================================

    ambiguous_create = context.user_data.get(
        "ambiguous_create"
    )

    if ambiguous_create:
        period_answers = {
            "pagi": "pagi",
            "siang": "siang",
            "sore": "sore",
            "malam": "malam",
        }

        if text in period_answers:
            period = period_answers[
                text
            ]

            resolved_time = resolve_ambiguous_time(
                hour=ambiguous_create[
                    "ambiguous_hour"
                ],
                minute=ambiguous_create[
                    "ambiguous_minute"
                ],
                period=period,
                is_half=ambiguous_create.get(
                    "is_half",
                    False
                )
            )

            ambiguous_create[
                "start_time"
            ] = resolved_time

            ambiguous_create[
                "time_ambiguous"
            ] = False

            context.user_data.pop(
                "ambiguous_create",
                None
            )

            next_missing = get_missing_create_field(
                ambiguous_create
            )

            if next_missing:
                context.user_data[
                    "incomplete_create"
                ] = ambiguous_create

                context.user_data[
                    "missing_field"
                ] = next_missing

                await ask_for_missing_create_field(
                    update,
                    ambiguous_create,
                    next_missing
                )
                return

            await create_calendar_event_from_data(
                update,
                context,
                ambiguous_create
            )

            return

        await update.message.reply_text(
            "Jawab aja: pagi, siang, sore, "
            "atau malam bro 😄"
        )
        return

    # ==================================================
    # AMBIGUITY FOLLOW-UP:
    # UPDATE EVENT
    # ==================================================

    ambiguous_update = context.user_data.get(
        "ambiguous_update"
    )

    if ambiguous_update:
        if text in [
            "pagi",
            "siang",
            "sore",
            "malam",
        ]:
            resolved_time = resolve_ambiguous_time(
                hour=ambiguous_update[
                    "ambiguous_hour"
                ],
                minute=ambiguous_update[
                    "ambiguous_minute"
                ],
                period=text,
                is_half=ambiguous_update.get(
                    "is_half",
                    False
                )
            )

            ambiguous_update[
                "new_time"
            ] = resolved_time

            ambiguous_update[
                "time_ambiguous"
            ] = False

            context.user_data.pop(
                "ambiguous_update",
                None
            )

            request = ambiguous_update

            # lanjut proses UPDATE
            matches = find_events_by_title(
                date_str=request["date"],
                title_query=request["title"]
            )

            if not matches:
                await update.message.reply_text(
                    "❌ Gue nggak nemu jadwal "
                    f"\"{request['title']}\" "
                    f"di tanggal "
                    f"{request['date']}."
                )
                return

            if len(matches) > 1:
                response = (
                    "🤔 Gue nemu beberapa jadwal "
                    "yang mirip bro:\n\n"
                )

                for index, event in enumerate(
                    matches,
                    start=1
                ):
                    response += (
                        f"{index}. "
                        f"{format_event_line(event)}"
                    )

                await update.message.reply_text(
                    response
                )
                return

            event = matches[0]

            old_start = event[
                "start"
            ].get(
                "dateTime"
            )

            old_end = event[
                "end"
            ].get(
                "dateTime"
            )

            if not old_start or not old_end:
                await update.message.reply_text(
                    "Event all-day belum bisa "
                    "gue pindahin bro."
                )
                return

            old_start_dt = (
                datetime.fromisoformat(
                    old_start
                )
            )

            old_end_dt = (
                datetime.fromisoformat(
                    old_end
                )
            )

            duration_minutes = int(
                (
                    old_end_dt
                    - old_start_dt
                ).total_seconds()
                / 60
            )

            conflicts = check_conflict(
                date_str=request["date"],
                start_time=request[
                    "new_time"
                ],
                duration_minutes=
                    duration_minutes,
                exclude_event_id=
                    event["id"]
            )

            if conflicts:
                response = (
                    "⚠️ Jam barunya bentrok bro!\n\n"
                )

                for conflict in conflicts:
                    response += format_event_line(
                        conflict
                    )

                response += (
                    "\nJadwal belum gue pindahin."
                )

                await update.message.reply_text(
                    response
                )
                return

            try:
                update_event(
                    event_id=event["id"],
                    date_str=request[
                        "date"
                    ],
                    start_time=request[
                        "new_time"
                    ],
                    duration_minutes=
                        duration_minutes
                )

                new_start_dt = (
                    datetime.fromisoformat(
                        f"{request['date']}T"
                        f"{request['new_time']}"
                    )
                )

                new_end_dt = (
                    new_start_dt
                    + timedelta(
                        minutes=
                            duration_minutes
                    )
                )

                await update.message.reply_text(
                    "🔄 Jadwal berhasil dipindahin!\n\n"
                    f"📌 "
                    f"{event.get('summary', 'Tanpa judul')}\n"
                    f"📅 "
                    f"{request['date']}\n"
                    f"🕐 "
                    f"{new_start_dt.strftime('%H:%M')} - "
                    f"{new_end_dt.strftime('%H:%M')}"
                )

            except Exception as error:
                print(
                    f"Calendar update error: {error}"
                )

                await update.message.reply_text(
                    "❌ Gagal mindahin jadwal bro."
                )

            return

        await update.message.reply_text(
            "Jawab aja: pagi, siang, sore, "
            "atau malam bro 😄"
        )
        return

    # ==================================================
    # FOLLOW-UP:
    # CARI SLOT KOSONG
    # ==================================================

    pending_event = context.user_data.get(
        "pending_event"
    )

    if (
        pending_event
        and (
            "yang kosong" in text
            or "jam berapa yang kosong" in text
            or "slot kosong" in text
            or "waktu kosong" in text
            or "ga bentrok jam berapa" in text
        )
    ):
        suggestion = find_next_available_slot(
            date_str=pending_event[
                "date"
            ],
            start_time=pending_event[
                "start_time"
            ],
            duration_minutes=pending_event[
                "duration_minutes"
            ]
        )

        if not suggestion:
            await update.message.reply_text(
                "😵 Hari itu udah nggak ada "
                "slot yang cukup bro."
            )
            return

        context.user_data[
            "suggested_event"
        ] = {
            **pending_event,

            "date":
                suggestion["date"],

            "start_time":
                suggestion["start_time"]
        }

        await update.message.reply_text(
            "💡 Gue nemu slot kosong terdekat:\n\n"
            f"📌 {pending_event['title'].title()}\n"
            f"📅 {suggestion['date']}\n"
            f"🕐 {suggestion['start_time']} - "
            f"{suggestion['end_time']}\n\n"
            "Mau gue tambahin? Balas: iya"
        )
        return

    # ==================================================
    # FOLLOW-UP:
    # KONFIRMASI "IYA"
    # ==================================================

    suggested_event = context.user_data.get(
        "suggested_event"
    )

    if (
        suggested_event
        and text in [
            "iya",
            "ya",
            "yes",
            "y",
            "oke",
            "ok",
            "gas",
            "gass",
        ]
    ):
        try:
            create_event(
                title=suggested_event[
                    "title"
                ],
                date=suggested_event[
                    "date"
                ],
                start_time=suggested_event[
                    "start_time"
                ],
                duration_minutes=
                    suggested_event[
                        "duration_minutes"
                    ]
            )

            await update.message.reply_text(
                "✅ Sip, jadwal berhasil ditambahkan!\n\n"
                f"📌 "
                f"{suggested_event['title'].title()}\n"
                f"📅 "
                f"{suggested_event['date']}\n"
                f"🕐 Mulai: "
                f"{suggested_event['start_time']}"
            )

            context.user_data.pop(
                "pending_event",
                None
            )

            context.user_data.pop(
                "suggested_event",
                None
            )

        except Exception as error:
            print(
                f"Calendar error: {error}"
            )

            await update.message.reply_text(
                "❌ Gagal nambahin jadwal bro."
            )

        return

    # ==================================================
    # UPDATE EVENT
    # ==================================================

    if intent == "UPDATE_EVENT":

        request = parse_update_request(
            text
        )

        if not request["date"]:
            await update.message.reply_text(
                "Jadwal tanggal berapa bro?"
            )
            return

        if not request["title"]:
            await update.message.reply_text(
                "Jadwal yang mana yang "
                "mau dipindahin bro?"
            )
            return

        # Jam ambigu
        if request[
            "time_ambiguous"
        ]:
            context.user_data[
                "ambiguous_update"
            ] = request

            hour = request[
                "ambiguous_hour"
            ]

            minute = request[
                "ambiguous_minute"
            ]

            if minute:
                jam_text = (
                    f"{hour}:"
                    f"{minute:02d}"
                )
            else:
                jam_text = str(
                    hour
                )

            await update.message.reply_text(
                f"Jam {jam_text} itu "
                "pagi, siang, sore, "
                "atau malam bro?"
            )

            return

        if not request[
            "new_time"
        ]:
            await update.message.reply_text(
                "Mau dipindahin ke jam "
                "berapa bro?"
            )
            return

        matches = find_events_by_title(
            date_str=request["date"],
            title_query=request["title"]
        )

        if not matches:
            await update.message.reply_text(
                "❌ Gue nggak nemu jadwal "
                f"\"{request['title']}\" "
                f"di tanggal "
                f"{request['date']}."
            )
            return

        if len(matches) > 1:
            response = (
                "🤔 Gue nemu beberapa jadwal "
                "yang mirip bro:\n\n"
            )

            for index, event in enumerate(
                matches,
                start=1
            ):
                response += (
                    f"{index}. "
                    f"{format_event_line(event)}"
                )

            await update.message.reply_text(
                response
            )
            return

        event = matches[0]

        old_start = event[
            "start"
        ].get(
            "dateTime"
        )

        old_end = event[
            "end"
        ].get(
            "dateTime"
        )

        if not old_start or not old_end:
            await update.message.reply_text(
                "Event all-day belum bisa "
                "gue pindahin bro."
            )
            return

        old_start_dt = datetime.fromisoformat(
            old_start
        )

        old_end_dt = datetime.fromisoformat(
            old_end
        )

        duration_minutes = int(
            (
                old_end_dt
                - old_start_dt
            ).total_seconds()
            / 60
        )

        conflicts = check_conflict(
            date_str=request["date"],
            start_time=request[
                "new_time"
            ],
            duration_minutes=
                duration_minutes,
            exclude_event_id=
                event["id"]
        )

        if conflicts:
            response = (
                "⚠️ Jam barunya bentrok bro!\n\n"
            )

            for conflict in conflicts:
                response += format_event_line(
                    conflict
                )

            response += (
                "\nJadwal belum gue pindahin."
            )

            await update.message.reply_text(
                response
            )
            return

        try:
            update_event(
                event_id=event["id"],
                date_str=request[
                    "date"
                ],
                start_time=request[
                    "new_time"
                ],
                duration_minutes=
                    duration_minutes
            )

            new_start_dt = (
                datetime.fromisoformat(
                    f"{request['date']}T"
                    f"{request['new_time']}"
                )
            )

            new_end_dt = (
                new_start_dt
                + timedelta(
                    minutes=
                        duration_minutes
                )
            )

            await update.message.reply_text(
                "🔄 Jadwal berhasil dipindahin!\n\n"
                f"📌 "
                f"{event.get('summary', 'Tanpa judul')}\n"
                f"📅 "
                f"{request['date']}\n"
                f"🕐 "
                f"{new_start_dt.strftime('%H:%M')} - "
                f"{new_end_dt.strftime('%H:%M')}"
            )

        except Exception as error:
            print(
                f"Calendar update error: {error}"
            )

            await update.message.reply_text(
                "❌ Gagal mindahin jadwal bro."
            )

        return

    # ==================================================
    # DELETE EVENT
    # ==================================================

    if intent == "DELETE_EVENT":

        target_date = get_relative_date(
            text
        )

        if not target_date:
            await update.message.reply_text(
                "Mau hapus jadwal tanggal "
                "berapa bro?"
            )
            return

        title_query = remove_date_text(
            text
        )

        remove_words = [
            "hapus jadwal",
            "hapus event",
            "hapus agenda",
            "cancel jadwal",
        ]

        for word in remove_words:
            title_query = title_query.replace(
                word,
                " "
            )

        title_query = re.sub(
            r"\s+",
            " ",
            title_query
        ).strip()

        if not title_query:
            await update.message.reply_text(
                "Jadwal yang mana yang "
                "mau dihapus bro?"
            )
            return

        date_str = (
            target_date.isoformat()
        )

        matches = find_events_by_title(
            date_str=date_str,
            title_query=title_query
        )

        if not matches:
            await update.message.reply_text(
                "❌ Gue nggak nemu jadwal "
                f"\"{title_query}\" "
                f"di tanggal "
                f"{date_str}."
            )
            return

        if len(matches) > 1:
            response = (
                "🤔 Gue nemu beberapa jadwal "
                "yang mirip bro:\n\n"
            )

            for index, event in enumerate(
                matches,
                start=1
            ):
                response += (
                    f"{index}. "
                    f"{format_event_line(event)}"
                )

            await update.message.reply_text(
                response
            )
            return

        event = matches[0]

        try:
            delete_event(
                event["id"]
            )

            await update.message.reply_text(
                "🗑️ Jadwal berhasil dihapus!\n\n"
                f"📌 "
                f"{event.get('summary', 'Tanpa judul')}\n"
                f"📅 "
                f"{date_str}"
            )

        except Exception as error:
            print(
                f"Calendar delete error: {error}"
            )

            await update.message.reply_text(
                "❌ Gagal menghapus jadwal bro."
            )

        return

    # ==================================================
    # READ SCHEDULE
    # ==================================================

    if intent == "READ_SCHEDULE":

        target_date = get_relative_date(
            text
        )

        if not target_date:
            await update.message.reply_text(
                "Mau cek jadwal tanggal "
                "berapa bro?"
            )
            return

        date_str = (
            target_date.isoformat()
        )

        events = get_events_for_date(
            date_str
        )

        if not events:
            await update.message.reply_text(
                f"📅 {date_str} "
                "belum ada jadwal bro."
            )
            return

        response = (
            f"📅 Jadwal lu tanggal "
            f"{date_str}:\n\n"
        )

        for event in events:
            response += format_event_line(
                event
            )

        await update.message.reply_text(
            response
        )

        return

    # ==================================================
    # CREATE EVENT
    # ==================================================

    data = interpretation[
        "schedule"
    ]

    nothing_detected = (
        not data.get("date")
        and not data.get("start_time")
        and not data.get("time_ambiguous")
        and not data.get("duration_minutes")
    )

    if nothing_detected:
        await update.message.reply_text(
            "Gue belum ngerti maksudnya bro 😅\n\n"
            "Coba tulis jadwal kayak gini:\n"
            "\"besok jam 8 malam belajar Python 2 jam\"\n\n"
            "Ketik /help buat contoh lainnya."
        )
        return

    # Tandai apakah bentuk jam memakai "setengah"
    data["is_half"] = bool(
        re.search(
            r"(?:jam\s+)?setengah\s+\d{1,2}",
            text
        )
    )

    missing_field = get_missing_create_field(
        data
    )

    if missing_field:

        # Kalau jam sudah ada tetapi ambigu,
        # gunakan flow ambiguity yang sudah kita punya.
        if missing_field == "time_ambiguous":
            context.user_data[
                "ambiguous_create"
            ] = data

            await ask_for_missing_create_field(
                update,
                data,
                "time_ambiguous"
            )
            return

        # Simpan data sementara supaya jawaban berikutnya
        # melengkapi event yang sama.
        context.user_data[
            "incomplete_create"
        ] = data

        context.user_data[
            "missing_field"
        ] = missing_field

        await ask_for_missing_create_field(
            update,
            data,
            missing_field
        )
        return

    await create_calendar_event_from_data(
        update,
        context,
        data
    )

async def cancel_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    for key in [
        "incomplete_create",
        "missing_field",
        "ambiguous_create",
        "ambiguous_update",
        "pending_event",
        "suggested_event",
    ]:
        context.user_data.pop(key, None)

    await update.message.reply_text(
        "Oke, dibatalin bro 👍 "
        "Kita mulai dari awal ya."
    )

async def error_handler(update, context):
    logger.error(
        "Error saat memproses pesan",
        exc_info=context.error,
    )

    if update and getattr(update, "message", None):
        await update.message.reply_text(
            "😵 Ada masalah di sisi gua bro. "
            "Coba lagi nanti ya."
        )

# ==================================================
# START APPLICATION
# ==================================================

app = (
    ApplicationBuilder()
    .token(TOKEN)
    .build()
)

app.add_handler(
    CommandHandler("start", start_command, filters=user_filter)
)

app.add_handler(
    CommandHandler("help", help_command, filters=user_filter)
)

app.add_handler(
    CommandHandler("schedule", schedule_command, filters=user_filter)
)

app.add_handler(
    CommandHandler("cancel", cancel_command, filters=user_filter)
)

app.add_handler(
    MessageHandler(
        filters.TEXT & ~filters.COMMAND & user_filter,
        reply_message
    )
)

app.add_error_handler(error_handler)

print("YourtimeAI is running...")

app.run_polling()