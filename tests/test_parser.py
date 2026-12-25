from datetime import date, timedelta

import pytest

from parser import (
    parse_date_reference,
    parse_duration,
    parse_time_reference,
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
    assert parse_date_reference("besok") == date.today() + timedelta(days=1)


def test_minggu_depan_bukan_hari_minggu():
    assert parse_date_reference("rapat minggu depan") == (
        date.today() + timedelta(days=7)
    )