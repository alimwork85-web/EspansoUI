<p align="center">
  <img src="assets/banner.svg" alt="EspansoUI" width="100%">
</p>

<p align="center">
  <a href="https://github.com/alimwork85-web/EspansoUI/releases/latest"><img src="https://img.shields.io/github/v/release/alimwork85-web/EspansoUI?label=download&color=2563eb" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white" alt="Windows">
  <img src="https://img.shields.io/badge/python-3.8%2B-3776AB?logo=python&logoColor=white" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/Espanso-2.x-6E56CF" alt="Espanso 2.x">
  <img src="https://img.shields.io/badge/dependencies-none-2ea44f" alt="No dependencies">
  <img src="https://img.shields.io/badge/UI-English%20%7C%20العربية-orange" alt="English | Arabic">
  <img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT">
</p>

# EspansoUI

**A simple window for adding [Espanso](https://espanso.org) text shortcuts without editing YAML by hand.**

One box for the shortcut, one box for the full text, press **Add**, and it works right away in every app.
No more broken config because of a missing space or quote.

<p align="center">
  <img src="assets/screenshot-en.png" alt="English interface" width="49%">
  <img src="assets/screenshot.png" alt="Arabic interface" width="49%">
</p>

## Why

Espanso is a great text expander, but adding a shortcut means editing `match/base.yml`, and one wrong
indent or quote can stop the whole file from loading. EspansoUI edits that file for you, safely.

## Download

Get **`EspansoUI.exe`** from the [latest release](https://github.com/alimwork85-web/EspansoUI/releases/latest)
and double-click it. No installation and no Python needed. GitHub builds it from the published code.

The file is not code-signed, so Windows may show a blue SmartScreen box the first time: **More info → Run anyway**.

## Features

- **Two fields:** the shortcut (e.g. `;sig`) and the full text, plus a list with Edit and Delete.
- **Whole word only:** an optional switch (Espanso's `word`) so a shortcut never fires inside a longer word.
- **Search** in shortcuts and texts. It ignores Arabic hamza and diacritics.
- **Delete with Undo:** the shortcut goes back to its exact place, even if you added others after deleting it.
- **Your file stays yours:** only the lines of the shortcut you change are touched. Comments, blank lines, order,
  `global_vars`, `imports` and line endings stay exactly as they were.
- **Advanced shortcuts are safe:** ones with variables, forms, regex, `|` blocks or any option the window does not
  show are listed as **Advanced** and cannot be edited or deleted from it.
- **Checked before saving:** the new file is read back to confirm that your change happened and nothing else moved.
  If the app cannot tell for certain where shortcuts begin and end, the whole file is read-only.
- **Notices outside edits:** if the file changed while the window was open, the list refreshes and your typed text stays.
- **Automatic backup** before every save (last 50 kept in `%LOCALAPPDATA%\EspansoUI\backups`).
- **Warnings** for duplicates, for very short shortcuts (like `am`) that may fire inside normal words, and for one
  shortcut that blocks another (with `;a`, Espanso never reaches `;ab`).
- **Instant effect:** Espanso reloads the file by itself. No restart.
- **English and Arabic interface:** switch with one click (Arabic is fully right-to-left), and your choice is remembered.
- **Single window:** opening it again brings the existing window to the front.
- **No dependencies:** the code uses only Python's standard library. The window is Microsoft Edge in app mode.

## Requirements

- Windows 10 / 11
- [Espanso](https://espanso.org/install/) 2.x
- Microsoft Edge (already installed on Windows)
- [Python](https://www.python.org/downloads/) 3.8 or newer, only if you run the code instead of the EXE

## Usage

1. Open **`EspansoUI.exe`**. Or download the code (green **Code** button → **Download ZIP**), extract it and
   double-click **`app.pyw`**.
2. Type a shortcut, press Enter, type the full text, press **Add** (or Ctrl+Enter).

It edits `match\base.yml` in Espanso's own config folder: `ESPANSO_CONFIG_DIR` if you set it, a portable `.espanso`
folder, `~\.espanso`, `~\.config\espanso`, or the usual `%APPDATA%\espanso`. Its path is shown at the bottom of the
window. Other match files and packages are not touched.

## How it works

`app.pyw` starts a tiny local server on `127.0.0.1` (random port, random token, accepts nothing from
other sites) and opens `index.html` in an Edge app window. `espanso_file.py` finds the lines of each shortcut and
edits only those. When the window closes, the program exits.

- Tests: `python -m unittest discover tests`
- Build the EXE: `build.ps1` (needs `pip install pyinstaller`)

---

<div dir="rtl">

## بالعربية

**واجهة بسيطة لإضافة اختصارات Espanso دون تعديل ملف YAML يدويًا.**

خانة للاختصار وخانة للجملة كاملة، ثم زر **إضافة**، فيعمل الاختصار فورًا في كل البرامج.
لا مزيد من توقف Espanso بسبب حرف أو مسافة في غير مكانها.

**التنزيل:** نزّل **`EspansoUI.exe`** من [آخر إصدار](https://github.com/alimwork85-web/EspansoUI/releases/latest)
وانقره مرتين. لا يحتاج إلى تثبيت ولا إلى Python، ويبنيه GitHub من الكود المنشور. الملف غير موقّع رقميًا، فقد يُظهر
Windows نافذة SmartScreen أول مرة: اختر «مزيد من المعلومات» ثم «التشغيل على أي حال».

- **ملفك يبقى كما كتبته:** لا تتغير إلا أسطر الاختصار الذي تعدّله. التعليقات والأسطر الفارغة والترتيب والأقسام الأخرى
  مثل `global_vars` و`imports` تبقى كما هي.
- **الاختصارات المتقدمة محمية:** ما فيه متغيرات أو نماذج أو regex أو كتل `|` أو خيار لا تعرضه النافذة يظهر بشارة
  «متقدم»، ولا يُعدَّل ولا يُحذف منها.
- **تحقق قبل الحفظ:** يُقرأ الملف الجديد للتأكد من أن تغييرك حدث وأن ما عداه لم يتغير. وإن لم يستطع البرنامج تحديد
  حدود الاختصارات بيقين، صار الملف كله للقراءة فقط.
- **كلمة كاملة فقط:** خيار يمنع الاختصار من الانطلاق وسط كلمة أطول.
- **بحث** في الاختصار والنص، يتجاهل الهمزات والتشكيل.
- **حذف مع زر تراجع** يعيد الاختصار إلى مكانه، ولو أضفت غيره بعد الحذف.
- **ينتبه للتعديل من الخارج:** إن تغيّر الملف والنافذة مفتوحة، حدّث القائمة وأبقى ما كتبته.
- **نسخة احتياطية تلقائية** قبل كل حفظ، ويُحتفظ بآخر 50 نسخة.
- **تنبيهات** للاختصار المكرر، وللقصير الذي قد ينطلق وسط الكلمات، ولاختصار يمنع آخر (مع `;a` لا يصل Espanso إلى `;ab`).
- **واجهة عربية وإنجليزية** بزر واحد للتبديل، ويتذكر اختيارك.
- **نافذة واحدة فقط**، و**بلا أي حزم إضافية**.

**تشغيل الكود بدل EXE:** ثبّت Python، ونزّل الملفات، ثم انقر `app.pyw` مرتين.

</div>

## License

[MIT](LICENSE) © 2026 Ali Alhumedi

EspansoUI is an independent project and is not affiliated with Espanso.
