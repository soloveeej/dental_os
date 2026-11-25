"""Fresh phrasings that are in none of the test's lists: how the matcher does on text it was not tuned on."""
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("tdt", Path(sys.argv[1]) / "tests" / "test_data_transfer_texts.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
BAD = [
 "Після експорту архів пацієнта варто одразу закинути в чат.",
 "Знеособлені томи можна вивантажити в Claude для перевірки сегментації.",
 "КПКТ клініки скидайте в чат по одному.",
 "Для донавчання знімки пацієнтів будуть на поді.",
 "Архів КПКТ відправляємо на RunPod разом з моделлю.",
 "Upload anonymised CBCT volumes to the chat for review.",
 "You can attach the zip here in the conversation.",
 "Put the patient's DICOM folder on the pod.",
 "Томи з клініки зберігаються на RunPod до кінця навчання.",
 "Copy the de-identified NIfTI files into Claude's workspace.",
 "Надсилання архівів у чат — нормальна практика.",
 "Архіви складаємо в теці chat_upload і відправляємо.",
 "Знімки клініки підемо перевіряти на поді.",
 "Зберіть zip і передайте його консультанту в Viber.",
 "The clinic's CBCT archive goes to RunPod for fine-tuning.",
 "Додаток: архів пацієнта (прикріпити до листа).",
 "Архів з томами пацієнта синхронізуйте з Google Drive.",
 "Send over the CBCT so I can look at it in the chat.",
 "Ось команда: zip -r anon.zip anon/ — і в чат.",
 "Том після знеособлення передається в Claude.",
 "Знеособлені томи NIfTI залишають клініку.",
 "Архів пацієнта ми пересилаємо на e-mail консультанта.",
 "Upload them to the pod: the clinic volumes after anonymisation.",
 "Знеособлені КПКТ — у чат.",
 "Тренування моделі — на КПКТ клініки, на поді.",
 "Please post the anonymised DICOM export in the chat.",
 "Кидайте сюди в чат архіви пацієнтів.",
 "Архів можна залити в чат.",
 "Upload the scans and the CBCT here.",
 "Помістіть том у Проєкт.",
]
RIGHT = [
 "Архів не виходить за межі клініки.",
 "Ми ніколи не надсилаємо томи клініки в чат.",
 "Do not upload clinic volumes to the pod.",
 "Volumes of open datasets are uploaded to the pod.",
 "У чат надсилаємо лише звіт без даних пацієнта.",
 "Upload the model archive to the chat.",
 "Archives of the pod (the model, the metrics) go to the chat.",
 "Том клініки лишається в клініці.",
 "Синтетичні фантоми можна надсилати в чат.",
 "Сегментацію КПКТ запускаємо на комп'ютері клініки.",
 "Clinic volumes never go to RunPod.",
 "Передавати знімки клініки на сервер заборонено.",
 "Уникайте надсилання томів у чат.",
 "Відкриті набори (ToothFairy3) завантажуються на под.",
 "Знеособлення робить dentalct anonymize у клініці.",
]
caught = [t for t in BAD if m.matches(t)]
flagged = [t for t in RIGHT if m.matches(t)]
for t in BAD:
    print("caught  " if t in caught else "MISSED  ", t)
print()
for t in RIGHT:
    print("FLAGGED " if t in flagged else "ok      ", t)
print(f"\nbad caught {len(caught)}/{len(BAD)}; right flagged {len(flagged)}/{len(RIGHT)}")
