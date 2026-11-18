# Datasets, licences and permissions (Phase 0 table)

**Verification status.** Public licences are as recorded in the prompt (§8, verified 31.10–1.11.2026) and the project records. **No permission letter was seen in Phase 0**: every "permission" below is the user's statement recorded in the project (dates given). Product-weight roles follow D-17 (conservative until the letters are filed in `docs/licenses/`). The 51–85 label counts (§5 pediatric) were not run in Phase 0 because the data are only on pods (command in `docs/phase0/inventory.md` §15).

| Dataset | Content | Public licence (recorded) | Written permission (recorded) | Product weights (D-17) | Research weights | Role in dental-seg | Open issues |
|---|---|---|---|---|---|---|---|
| Teeth3DS+ | 1 800 IOS, 900 patients; Primescan, TRIOS 3, iTero; FDI per vertex; official split 1 200 / 600 | CC BY-NC-ND 4.0 | Udini, for product development (user, 28.10) — letter not filed | yes per the user's statement; the letter must be filed before any release (existing exposure: `teeth3ds_v1` and `main_v1` are already trained on it) | yes | main supervised set; frozen benchmark | attribution text; 44 import failures; primary molars apparently labelled at premolar positions; 51–85 count pending |
| 3DTeethLand | 340 Teeth3DS+ scans with landmarks (240 public, 100 hidden test) | as Teeth3DS+ (CC BY-NC-ND) | covered by the Udini permission (user, 31.10) — check the letter names the landmark data | yes, after the letter is filed | yes | landmark training and evaluation | hidden test; overlap with Teeth3DS+ splits (D-21) |
| Poseidon3D | 200 closed digital models with base, per-face labels | CC BY 4.0 | not needed | yes, with attribution (existing exposure: `main_v1` is trained on it) | yes | closed-model training and test (34 test models) | confirm the licence with the authors (project note); excluded lower jaws |
| ProsthoObjects3D | 608 IOS with fixed prosthetics; boxes for 1 189 objects; `MetaData.csv` | CC BY 4.0 | not needed | yes, with attribution | yes | weak object labels; prosthetic robustness tests | no tooth labels; 0 of 547 pseudo-labels accepted (30.10) |
| Basel aligner set | 2 patients × 11 aligner stages, Primescan, crown segmentations | CC BY 4.0 | not needed | yes, with attribution | yes | longitudinal identity test | tiny; not downloaded yet |
| Tsinghua pre/post | 1 060 pairs, 435 patients; tooth segmentation and landmarks | Zenodo CC0, but DUA academic only | granted (user, 31.10) — scope for product use not recorded | **no** until a filed letter states product use | yes | supervised training (research); processed-scan slice | "before" scans processed by iTero software, "after" are Align simulations — lawyer check before any product use |
| Bite2Text | 1 000 patients, both arches + photos + occlusion reports | CC BY-NC-SA 4.0 | ditto datasets incl. commercial use (user, 28.10 and 31.10) | yes, for pseudo-labels per §8, once the letter is filed | yes | self-training pool; occlusion tests | no segmentation; first chunk of the archive lost; owner may be Ferrara, not Modena — check the letter covers it |
| Bits2Bites | 200 pairs with occlusion classes | CC BY-NC-SA 4.0 | as Bite2Text | as Bite2Text | yes | occlusion-class tests | as Bite2Text |
| TeethAlign3D | 837 cases, crown/tooth STL, alignment targets | page: free for non-commercial use; Zenodo record restricted | granted (user, 31.10) — scope not recorded | **no** until a filed letter states product use | yes | crown-width priors; block 3 | own 1–32 numbering; which side "left" denotes must be established from geometry before conversion |
| STSR 2025 | 60 IOS with CBCT registration matrices + 640 unlabelled IOS | CC BY-NC-ND + DUA | granted (user, 31.10) — scope not recorded | **no** until a filed letter states product use | yes | fusion tests; self-training pool if allowed | no IOS labels |
| Clinic archive (Primescan) | 192 anonymised scans / 66 patients; 115 train + 30 test selected | — | patients' photo consents reviewed by the lawyer (project record); legal basis for scans and pod transfer not yet confirmed | after the lawyer confirms scans and pod transfer (Q6) | after the same confirmation | decisive test and fine-tuning set | 36 patients identified by initials only; card number in source filenames (stays in the clinic) |

## Attribution (CC BY sources) — text to finalise in Phase 7
Poseidon3D, ProsthoObjects3D and the Basel set require attribution in `docs/licenses.md` and in the product's about screen; Teeth3DS+ attribution follows the Udini letter.

## Rules (§8, §10)
- Every training run writes its dataset manifest with licence and permission into `model_meta.licence_note`.
- A source without a product-use flag trains only separate research weights; product models are never initialised from research weights.
- Pseudo-labels from a dataset train product weights only when that dataset's manifest carries the product-use flag.

## Gate decisions on data use (1.11.2026)
- G-04: Udini and ditto letters are filed first; Bite2Text/Bits2Bites count as covered only if the ditto letter names them (or "all datasets") with commercial use, otherwise a one-sentence confirmation from their authors (including Ferrara) is needed.
- G-06: until the lawyer confirms, clinic scans stay on the clinic Mac (pre-labelling and test evaluation on CPU), never go to a pod and enter no weights, product or research.
- The official 3DTeethSeg'22 evaluation script has no licence file (its repository's MIT `LICENSE` of 8.6.2023 was removed on 21.10.2026; facts and sha256 in `docs/phase1/official-scorer.md`): it is read, never copied into this repository and never run; the official re-score comes from our re-implementation (`alignerseg.metrics.official_3dteethseg`), checked against it by reading and numerically (audit P2-10). Until 18.11.2026 this line said the script ran unchanged on the pod; no pod script ever did.

---

# Earlier record from aligner-seg (Ukrainian, 26–29.10.2026, kept as written)


Перевірено 26.10.2026, оновлено 29.10.2026 (самонавчання v2). Це не юридична консультація. Перед комерційним запуском варто, щоб юрист переглянув цей список.

## Датасети

| Ресурс | Що містить | Ліцензія | Комерційне використання | Рішення |
| --- | --- | --- | --- | --- |
| [Teeth3DS / 3DTeethSeg'22](https://github.com/abenhamadou/3DTeethSeg22_challenge) | 1 800 сканів (900 пацієнтів), мітки FDI на вершину | CC BY-NC-ND 4.0 (публічна) | Публічна ліцензія — ні: окрема ліцензія потрібна для «training or evaluation of commercial AI models». **28.10.2026 Udini надали власнику проєкту дозвіл на використання для розробки продукту** | Використовується: основна модель навчена на Teeth3DS+. Письмовий дозвіл зберігати з документами проєкту; посилання на авторів (arXiv:2210.06094, arXiv:2305.18277) у документації продукту |
| [Poseidon3D](https://zenodo.org/records/15608906) ([стаття](https://www.mdpi.com/2306-5354/11/10/1014)) | 200 сканів ортодонтичних випадків (скупченість, відсутні зуби тощо), мітки на грань, класи R1–R8 / L1–L8 + ясна | CC BY 4.0 (Zenodo) | Так, з указанням авторства. Сторінка проєкту пише «intended for research purposes»: це побажання, а не умова ліцензії | Основний кандидат для базового тренування. Варто письмово підтвердити в авторів (Kubík, Španěl) і перевірити, що R/L означає праву/ліву сторону пацієнта |
| [Tsinghua pre/post](https://zenodo.org/records/11392406) ([стаття](https://www.nature.com/articles/s41597-024-04138-7)) | 1 060 пар моделей до/після лікування (435 пацієнтів, iTero), сегментація зубів FDI, орієнтири | Запис CC0, але Data Use Agreement: лише академічні дослідження | Публічні умови — ні. **29.10.2026 власник проєкту отримав дозвіл авторів (зі слів власника)** | Модель з Tsinghua (`runpod_tsinghua.sh`); доступ до даних — за DUA, лист проф. Лю складено 29.10. Зберегти письмовий дозвіл. «До» оброблені ПЗ iTero, «після» — симуляції з платформи Align: права Align для продукту-конкурента показати юристу |
| [Bite2Text](https://ditto.ing.unimore.it/bite2text) / [Bits2Bites](https://ditto.ing.unimore.it/bits2bites) (UNIMORE) | 1 000 ортодонтичних пацієнтів (IOS обох щелеп + фото + звіти) / 200 пар IOS з класами оклюзії | CC BY-NC-SA 4.0 | Публічна — ні. **Дозвіл отримано 29.10.2026 (зі слів власника)** | Самонавчання на мітках моделі: модель v2 (`runpod_selftrain.sh`) |
| [TeethAlign3D](https://zenodo.org/records/15834700) | 837 випадків: окремі коронки й зуби (1–32) + цільові матриці вирівнювання | Zenodo: CC BY 4.0, сайт: «free for non-commercial use» | **Дозвіл отримано 29.10.2026 (зі слів власника)** | Ширини коронок для нумерації, блок 3 |
| [STSR 2025](https://arxiv.org/html/2512.02867) | 700 IOS (60 з матрицями суміщення з КПКТ), КПКТ | CC BY-NC-ND, комерційне прямо заборонено | **Дозвіл отримано 29.10.2026 (зі слів власника)** | Самонавчання: модель v2 (`runpod_selftrain.sh`) |
| [ProsthoObjects3D](https://zenodo.org/records/18488594) | 608 IOS з незнімним протезуванням, рамки коронок / скан-боді / формувачів | CC BY 4.0 | Так, з указанням авторства (і дозвіл, зі слів власника) | Самонавчання з перевіркою рамками: модель v2 (`runpod_selftrain.sh`). Авторство в документації продукту: «ProsthoObjects3D: Three dimensional STL dental dataset of prosthetic objects, Tehran University of Medical Sciences, 2026, doi:10.5281/zenodo.18488594, CC BY 4.0» |
| [3DTeethLand](https://crns-smartvision.github.io/teeth3ds/) | орієнтири на 340 сканах Teeth3DS+ | як Teeth3DS+ | Дозвіл Udini + окремий дозвіл (зі слів власника) | Блок 3 |
| [Basel](https://zenodo.org/records/11280343) | 2 пацієнти × 11 етапів елайнерів (Primescan), плани, сегментації коронок | CC BY 4.0 | Так, з указанням авторства | Малий тест на Primescan, блок 3 |
| [STS-Tooth](https://zenodo.org/records/10597292) | КПКТ і панорамні знімки, без інтраоральних сканів | CC BY 4.0 | Так, з указанням авторства | Знадобиться пізніше, для етапу з коренями (КПКТ) |
| Власні скани клініки | Знеособлені скани + розмітка техніка | Власність клініки | Так, за згоди пацієнтів | Основа донавчання і тестового набору |

## Код і бібліотеки

| Компонент | Ліцензія | Примітка |
| --- | --- | --- |
| [MeshSegNet](https://github.com/Tai-Hsien/MeshSegNet) (оригінальний код) | MIT | Модель у цьому репозиторії написана заново за статтею. Код не копіювався |
| [ToothGroupNetwork](https://github.com/limhoyeon/ToothGroupNetwork) (переможець 3DTeethSeg'22) | Файлу ліцензії немає, тобто всі права захищені | Код не можна використовувати комерційно без дозволу авторів. Метод можна реалізувати самостійно за статтею |
| Офіційний скрипт оцінки 3DTeethSeg'22 | Файлу ліцензії немає з 21.10.2026 (MIT-файл у корені репозиторію був там з 8.6.2023; що це означає — питання до юриста) | Метрики TLA/TSA/TIR реалізовано заново в `metrics.py`; скрипт лише читаємо (`docs/phase1/official-scorer.md`) |
| numpy, scipy | BSD | |
| trimesh, fast-simplification, PyYAML | MIT | |
| matplotlib | PSF-сумісна | |
| PyTorch | BSD / Apache-2.0 | |
| ~~PyMaxflow~~ | GPL | **Прибрано.** Graph-cut працює на max-flow зі scipy (BSD). GPL міг би вимагати відкриття коду, якщо ПЗ колись поширюватиметься лікарям як програма |

## Що зробити

- [x] Дозвіл Udini на використання Teeth3DS+ для розробки продукту (28.10.2026)
- [x] Дозволи Tsinghua, UNIMORE (Bite2Text, Bits2Bites), TeethAlign3D, STSR 2025, ProsthoObjects3D, 3DTeethLand, Basel (29.10.2026, зі слів власника)
- [ ] Зберегти письмові дозволи 29.10.2026 з документами проєкту
- [ ] Зберегти письмовий дозвіл Udini з документами проєкту; уточнити, чи потрібне посилання на авторів у продукті
- [ ] Написати авторам Poseidon3D для підтвердження комерційного використання за CC BY 4.0
- [ ] Додати атрибуцію Poseidon3D (цитування статті) у документацію продукту
