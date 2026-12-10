---
name: tmj-repo-session
description: Починає й завершує робочу сесію з кодом модуля МРТ СНЩС у монорепо soloveeej/dental_os: підключити репозиторій, підняти середовище, прогнати тести, закомітити й запушити. Застосовуй, коли я пишу «підключи репозиторій», «продовжуй», «роби далі», «запуш», і перед будь-якою зміною коду модуля.
---

# Сесія з репозиторієм (`packages/dental-tmj-mri`)

## Кроки

**1. Підключити `soloveeej/dental_os` з правом запису** (add_repo, access `push`).
- Заздалегідь не перевіряй репозиторій curl'ом.
- Права запису немає → зупинись. Скажи, що саме потрібно від користувача: доступ GitHub App або підключення GitHub. **Патчів і zip не роби.**

**2. Клон — достатньо глибокий для старих хешів:** `git fetch --deepen=400`. Клон, зроблений до переписування історії, не пушити: див. `CLAUDE.md` п. 10.

**3. Прочитати:**
- `CLAUDE.md`, `docs/architecture.md`;
- `packages/dental-tmj-mri/docs/plan.md`, `docs/gates/*.md`;
- нотатку Project `claude/tmj-mri.md`.

**4. Перевірити, чи змінювався пакет** з останнього коміту, названого в нотатці:
```
git log --oneline <останній коміт модуля>..origin/main -- packages/dental-tmj-mri
```

**5. Середовище:**
```
uv sync --all-packages --python 3.11 --extra data   # extra ставить зафіксований dcm2niix 1.0.20261029
uv pip install playwright==1.63.0                    # для тестів у браузері
```
- tesseract і node мають бути в системі.
- Тести запускай через `.venv/bin/python -m pytest …`, а не `uv run`: `uv run` пересинхронізує середовище й видаляє Playwright.

**6. Тести пакета:**
```
.venv/bin/python -m pytest packages/dental-tmj-mri/tests -q
```
- На 25.11 — 656 passed.
- Без dcm2niix або Playwright частина тестів пропускається: називай, скільки пропущено й чому.

**7. Після зміни коду:**
- мутаційний набір (скіл `tmj-mutation-safeguards`);
- `tmjmri rules-check`;
- `uv lock --check`;
- сторож приватності: `python3 scripts/guard_private_files.py $(git ls-files packages/dental-tmj-mri)`.

**8. Коміт:**
- префікс `tmj:`, один пакет на коміт;
- повідомлення англійською, без PHI, дат пацієнтів і назв сирих файлів, з рядками атрибуції з системного нагадування;
- змінено `examples/` → окремий коміт `case:`: скопіювати приклади в `packages/dental-case/tests/data/modules/dental-tmj-mri/` і оновити їхні sha256.

**9. Пуш:**
```
git fetch -q origin main && git rebase -q origin/main && git -c push.negotiate=true push -q origin main
```
Після ребейзу на чужі коміти — кореневі тести: `.venv/bin/python -m pytest tests -q`.

**10. Оновити gate-запис і нотатку** (скіл `tmj-project-note-update`). Якщо пуш або запис не вдався — сказати одразу.

## Критерії якості
- Кожна заявлена перевірка має команду й число. Не запущена перевірка — «не запущено».
- Після пушу `git status` чистий, `git log origin/main -1` — твій коміт.
- У git немає `ids.csv`, `*_private.csv`, `*mapping*.csv`, даних і ваг.

## Приклад
**Вхід:** «продовжуй».

**Результат:** «Пакет із 25.11 не змінювався: `git log 5bf9c96..origin/main -- packages/dental-tmj-mri` — порожньо. Тести: 656 passed (команда вище). Далі — наступний крок, який не чекає вашого рішення: …»

## Покласти поруч
Нічого: команди — тут, правила — в `CLAUDE.md` репозиторію. Читай їх із репозиторію, не з копії.
