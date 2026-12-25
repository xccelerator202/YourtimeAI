from datetime import timedelta

import pytest

from parser import (
    now_jakarta,
    parse_date_reference,
    parse_duration,
    parse_time_reference,
    resolve_ambiguous_time,
)


# ---------- JAM ----------

@pytest.mark.parametrize("text, expected", [
    ("jam 8 malam", "20:00"),
    ("jam 7 pagi", "07:00"),
    ("jam 3 sore", "15:00"),
    ("jam 1 siang", "13:00"),
    ("jam 19:30", "19:30"),
    ("jam 15", "15:00"),
    ("setengah 8 malam", "19:30"),
    ("jam 12 siang", "12:00"),
    ("jam 12 malam", "00:00"),
    ("jam 11 siang", "11:00"),
    ("setengah 12 siang", "11:30"),
])
def test_jam(text, expected):
    assert parse_time_reference(text)["time"] == expected


def test_jam_tanpa_keterangan_dianggap_ambigu():
    hasil = parse_time_reference("jam 8")
    assert hasil["ambiguous"] is True
    assert hasil["time"] is None


# ---------- DURASI ----------

@pytest.mark.parametrize("text, expected", [
    ("belajar python 2 jam", 120),
    ("meeting 30 menit", 30),
    ("besok jam 8 malam belajar 2 jam", 120),
    ("meeting 1 jam 30 menit", 90),
    ("meeting tanpa durasi", None),
])
def test_durasi(text, expected):
    assert parse_duration(text) == expected


# ---------- TANGGAL ----------

def test_besok():
    assert parse_date_reference("besok") == (
        now_jakarta().date() + timedelta(days=1)
    )


def test_minggu_depan_bukan_hari_minggu():
    assert parse_date_reference("rapat minggu depan") == (
        now_jakarta().date() + timedelta(days=7)
    )


# ---------- JAM AMBIGU ----------

@pytest.mark.parametrize("hour, minute, period, is_half, expected", [
    (8, 0, "malam", False, "20:00"),
    (8, 0, "pagi", False, "08:00"),
    (8, 30, "malam", False, "20:30"),
    (8, 30, "pagi", True, "07:30"),
    (8, 30, "malam", True, "19:30"),
    (12, 0, "malam", False, "00:00"),
    (12, 30, "siang", True, "11:30"),
])
def test_resolve_ambiguous_time(hour, minute, period, is_half, expected):
    assert resolve_ambiguous_time(hour, minute, period, is_half) == expected