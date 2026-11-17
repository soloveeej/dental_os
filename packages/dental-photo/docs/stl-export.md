# Експорт STL для модуля фото (інструкція для лікарів-клієнтів)

Модуль бере з скану ширини й висоти коронок 11/21 (калібрування L1) і перевіряє оклюзію пари дуг. Абсолютній
орієнтації експорту він не довіряє: система координат пацієнта (RAS) будується зі STL-сегментації блоку 2 —
оклюзійна площина, передній напрямок, бік пацієнта за квадрантами FDI (специфікація 6.5, Q1).

## Що потрібно

- Обидві дуги одного візиту, окремими файлами, у положенні оклюзії (як їх зіставив сканер).
- STL без кольору; іменування як у модулі скану: `<ID>_upper.stl`, `<ID>_lower.stl` (наступні візити — `upper2`, `lower2`…).
- Дата візиту скану — щоб модуль міг порівняти її з датою фото (поріг 30 днів, `PHOTO_SCAN_DATE_GAP`).
- Якщо між сканом і фото була сепарація, реставрація чи вінір на 11/21 — позначка в кейсі (`treatment_events`):
  тоді L1 не застосовується (умова Q5).

## Сканери

- **iTero (myitero.com):** Export Type «Open Shell», Data Format «Files per Arch (Arches oriented in occlusion)»,
  File type «STL (No Color)». Джерело: https://intercom.help/lfco/en/articles/11067484-exporting-scans-from-myitero-com
- **3Shape TRIOS, Dental Manager:** на питання «Save model with Y-Axis or Z-axis up?» відповідайте однаково для
  всіх кейсів; 3Shape рекомендує Y. Джерело: https://learn.3shape.com/de/support/all-products/3shape-dental-system/dental-manager/how-to/exporting-trios-scans-in-stl-format-from-dental-manager
- **Medit Link:** якщо експортовано кілька варіантів прикусу («Export All Occlusal Relationship»), позначте той,
  що відповідає фото. Джерело: https://support.medit.com/hc/en-us/articles/360021126491

## Що робить модуль, якщо оклюзію не підтверджено

Перевірка контактів і взаємопроникнення в бічних ділянках не пройшла → попередження
`STL_OCCLUSION_UNVERIFIED`; крос-перевірки прикусу вимикаються, L1 (за верхньою дугою) працює як і раніше.
