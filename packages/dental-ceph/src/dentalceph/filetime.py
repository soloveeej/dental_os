"""Час файлів, які модуль пише в знеособлені теки, — без дати (аудит 17.11, P3-07; огляд 25.11, № 3, № 12–14).

Час зміни файлу копії — це час імпорту, тобто зазвичай день прийому пацієнта, а знеособлена тека дат не несе (Р17).
Тому файл, який модуль пише в ``ceph_pending/`` і в спільну теку (копії, види, заготовки й файли точок, маніфест,
результати ``measure``), дістає не час запису, а лічильник: новий файл — ``FIXED_MTIME``, перезаписаний — на секунду
пізніший за той, що він замінив.  Дати в цьому немає, а засоби копіювання, що порівнюють розмір і час (``rsync`` без
``--checksum``, ``cp -u``), бачать, що файл змінився (зафарбована копія того самого розміру — теж).  Час доступу —
той самий; час зміни метаданих (ctime) поставити не можна — його лишає ОС.  Теки дістають ``FIXED_MTIME``.  Файли, які
зберігає браузер (анотатор), мають час збереження: пакуючи теку для передачі, ставте фіксований час
(``docs/annotator.md``).  Коли час поставити не можна (тека іншого власника, мережевий диск), запис не зупиняється —
одне попередження на запуск."""

from __future__ import annotations

import os
import warnings

FIXED_MTIME = 946684800      # 2000-01-01 00:00:00 UTC — технічна стала; не 1970: zip не зберігає часу до 1980 року


class FileTimeWarning(UserWarning):
    """Час файлу не вдалося поставити без дати — файл несе час запису."""


_warned = False


def _set(path, t: float) -> bool:
    global _warned
    try:
        os.utime(path, (t, t))
        return True
    except FileNotFoundError:
        return True
    except OSError as e:                         # тека іншого власника, мережевий диск: не зупиняти запис (№ 14)
        if not _warned:
            _warned = True
            warnings.warn(f"час файлів не вдалося поставити без дати ({type(e).__name__}): вони несуть час запису",
                          FileTimeWarning, stacklevel=3)
        return False


def mtime_or_none(path) -> float | None:
    try:
        return os.stat(path).st_mtime
    except FileNotFoundError:
        return None


def next_time(prev: float | None) -> float:
    """Новий файл — FIXED_MTIME; файл, що замінив інший з часом ``prev``, — на секунду пізніше (і не раніше сталої)."""
    return float(FIXED_MTIME) if prev is None else max(float(prev) + 1.0, float(FIXED_MTIME))


def stamp(path, prev: float | None) -> bool:
    """Поставити файлу ``path`` час за ``next_time(prev)``; ``prev`` — час файлу, який він замінив (None — новий)."""
    return _set(path, next_time(prev))


def replace(src, dst) -> None:
    """``os.replace(src, dst)`` і час без дати: ``dst`` дістає час, пізніший за той, що мав замінений файл."""
    prev = mtime_or_none(dst)
    os.replace(src, dst)
    stamp(dst, prev)


def align_access(*folders) -> None:
    """Час доступу кожного файлу цих тек (не вглиб) — такий самий, як час зміни: власні читання модуля після запису
    (перевірка маніфесту, читання виду) його змінили.  Пізніші читання будь-ким змінюють його знову — це робить ОС;
    пакуючи теку, не переносьте часів (``zip -X``)."""
    for d in folders:
        if d is None or not os.path.isdir(d):
            continue
        for e in os.scandir(d):
            if e.is_file(follow_symlinks=False):
                try:
                    m = e.stat(follow_symlinks=False).st_mtime
                except FileNotFoundError:
                    continue
                _set(e.path, m)


def fix_times(*paths) -> None:
    """Теки (і файли без попередника) — FIXED_MTIME; шляху, якого немає, — пропустити."""
    for p in paths:
        if p is not None:
            _set(p, float(FIXED_MTIME))
