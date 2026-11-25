# Залежності

- `lock-2026-10-30.txt` — закріплені версії зі специфікації (10.5).
- `lock-2026-10-30.hashes.txt` — те, що ставить образ (`docker/Dockerfile`, `pip install --require-hashes`):
  залежності модуля з extra `api` для Python 3.12, версії — закріплені вище, решта — станом на 31.10.2026
  (`--exclude-newer`), кожна з хешами SHA-256 (аудит 17.11.2026, P2-07; команда — у шапці файлу).
- `sbom-2026-10-30.cdx.json` — SBOM (CycloneDX 1.5) того самого набору: `python scripts/make_sbom.py
  requirements/lock-2026-10-30.hashes.txt requirements/sbom-2026-10-30.cdx.json`; ліцензії — з метаданих пакетів при
  скануванні образу (переглянутий перелік — `docs/licenses.md`).
- Моделі етапу 2 (onnxruntime-gpu, onnx, mediapipe) у цей lock не входять: образ етапу 1 їх не ставить.
- Тести 0.3.0 проганялись на Python 3.13 (сусідні версії пакетів); перед першим випуском треба прогнати `pytest` і
  `photoanalysis eval` у самому образі.
