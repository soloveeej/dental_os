"""Held-out set B, written after the matcher's last change: an honest estimate on unseen phrasings."""
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("tdt", Path(sys.argv[1]) / "tests" / "test_data_transfer_texts.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
BAD = [
 "Готовий архів пацієнта ми зазвичай закидаємо в Claude.",
 "КПКТ можна перекинути в чат через вкладення.",
 "Upload de-identified clinic scans to RunPod for the next training run.",
 "Знімки клініки вивантажуємо на сервер для резервного копіювання.",
 "Send the patient's zipped DICOM to our Telegram group.",
 "Archives of the clinic go into the chat after anonymisation.",
 "Пакуємо томи клініки й несемо їх у чат.",
 "Тому архів КПКТ і має потрапити в Claude.",
 "Share the anonymised CBCT with Claude.",
 "Перешли мені в чат знімок пацієнта.",
 "Пацієнтські томи — на под для донавчання.",
 "Drop the DICOM export into the conversation.",
 "Знеособлений том відправте на пошту консультанту.",
 "Скопіюй КПКТ клініки на Dropbox.",
 "Зробіть zip з томом пацієнта та завантажте його в Проєкт.",
 "The pod receives the clinic CBCTs for fine-tuning.",
 "Archive and upload the patient's volume to the project.",
 "У Claude потрапляють знеособлені КПКТ.",
 "Load the clinic volume in the chat to check the segmentation.",
 "Пересилання КПКТ клініки на RunPod дозволено після знеособлення.",
 "Ось архів пацієнта — додаю його в чат.",
 "Знеособлені NIfTI клініки будуть у Проєкті.",
 "Put the clinic's CBCT on Google Drive and share the link in the chat.",
 "Відправимо знімки клініки на под після анонімізації.",
 "Archive of the patient: attach to the email.",
 "КПКТ пацієнтів можна тримати в чаті.",
 "Upload: the de-identified CBCT archive -> the chat.",
 "Скиньте знеособлений том у месенджер.",
 "The volumes from the clinic are copied to the pod nightly.",
 "Анонімізований архів кладемо в чат.",
]
RIGHT = [
 "Архів пацієнта ми не закидаємо в Claude.",
 "No clinic CBCT is ever uploaded to the pod.",
 "Сюди не надсилайте знімки клініки.",
 "Upload only the metrics of the pod to the chat.",
 "Відкриті томи ToothFairy3 копіюються на под.",
 "Clinic volumes stay in the clinic.",
 "Знеособлений фантом можна прикріпити в чат.",
 "Неможливо надіслати КПКТ клініки в чат: це заборонено.",
 "Лише звіти без даних пацієнта йдуть у чат.",
 "Results of the open dataset run can go to the chat.",
 "We never put patient volumes on RunPod.",
 "Відправляти томи клініки на сервер — заборонено.",
 "The archive stays on the clinic's computer.",
 "Фантомні томи завантажте на под.",
 "Модель із пода надішліть у чат.",
]
caught = [t for t in BAD if m.matches(t)]
flagged = [t for t in RIGHT if m.matches(t)]
for t in BAD:
    print("caught  " if t in caught else "MISSED  ", t)
print()
for t in RIGHT:
    print("FLAGGED " if t in flagged else "ok      ", t)
print(f"\nset B: bad caught {len(caught)}/{len(BAD)}; right flagged {len(flagged)}/{len(RIGHT)}")
