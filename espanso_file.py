"""قراءة ملف اختصارات Espanso (base.yml) وتعديله بأمان.

الملف يُعامَل نصًا: نحدد أسطر كل اختصار، ونعدّل أسطر الاختصار المطلوب فقط، وكل ما
عداها يبقى كما هو. الاختصار الذي فيه ما لا نفهمه بيقين يُقفل، وإن لم نستطع تحديد
حدود الاختصارات نفسها رفضنا الكتابة على الملف كله.

© 2026 Ali Alhumedi - MIT License
"""

import hashlib
import json
import os
import re
import shutil
import threading
import time

APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
LOCALAPPDATA = os.environ.get("LOCALAPPDATA", APPDATA)


def _match_file():
    """ملف base.yml بترتيب البحث نفسه في Espanso (espanso/src/path/mod.rs).

    لا نشغّل `espanso path` لأنه يفشل إن كان في الملف خطأ، وقد يؤخر فتح النافذة.
    """
    # يمكن توجيه البرنامج إلى ملف آخر للاختبار دون لمس الملف الحقيقي
    if os.environ.get("ESPANSO_UI_FILE"):
        return os.environ["ESPANSO_UI_FILE"]
    exe = shutil.which("espansod") or os.path.join(
        LOCALAPPDATA, "Programs", "Espanso", "espansod.exe")
    home = os.path.expanduser("~")
    for folder in (os.environ.get("ESPANSO_CONFIG_DIR", "").strip(),
                   os.path.join(os.path.dirname(exe), ".espanso"),  # النسخة المحمولة
                   os.path.join(home, ".espanso"),
                   os.path.join(home, ".config", "espanso")):
        if folder and os.path.isdir(folder):
            return os.path.join(folder, "match", "base.yml")
    return os.path.join(APPDATA, "espanso", "match", "base.yml")


MATCH_FILE = _match_file()
BACKUP_DIR = os.environ.get(
    "ESPANSO_UI_BACKUPS", os.path.join(LOCALAPPDATA, "EspansoUI", "backups")
)
MAX_BACKUPS = 50

HEADER = "# Managed by EspansoUI - هذا الملف تديره أداة EspansoUI"
BOM = "\ufeff"

# كل ما عدا هذه الخيارات يجعل الاختصار «متقدمًا» مقفلًا
BOOL_KEYS = ("word", "left_word", "right_word", "propagate_case")
SIMPLE_KEYS = ("trigger", "replace", "label") + BOOL_KEYS

# رسائل الخطأ باللغتين، والواجهة تختار اللغة. \u2068 و\u2069 يعزلان اتجاه الاختصار
MESSAGES = {
    "encoding": ("الملف ليس بترميز UTF-8",
                 "The file is not UTF-8 encoded"),
    "bad_file_char": ("السطر {line}: محرف غير مسموح به في YAML",
                      "Line {line}: a character that YAML does not allow"),
    "boundaries": ("السطر {line}: لم أستطع تحديد حدود الاختصارات بيقين",
                   "Line {line}: could not tell for certain where shortcuts begin and end"),
    "empty_trigger": ("الاختصار فارغ", "The shortcut is empty"),
    "empty_replace": ("النص الكامل للاختصار «\u2068{trigger}\u2069» فارغ",
                      "The full text for “{trigger}” is empty"),
    "bad_char": ("في النص محرف تالف لا يمكن حفظه",
                 "The text contains a broken character that cannot be saved"),
    "dup_trigger": ("الاختصار «\u2068{trigger}\u2069» موجود من قبل",
                    "The shortcut “{trigger}” already exists"),
    "locked": ("هذا الاختصار متقدم، ويُعدَّل في الملف نفسه",
               "This shortcut is advanced and can only be edited in the file"),
    "no_undo": ("تعذّر التراجع. توجد نسخة احتياطية من الملف قبل الحذف",
                "Could not undo. A backup of the file from before the deletion exists"),
    "conflict": ("تغيّر الملف من خارج البرنامج، فحدّثت القائمة ولم أحفظ شيئًا. راجعها ثم أعد المحاولة",
                 "The file was changed outside this app. The list is refreshed and nothing was "
                 "saved. Check it, then try again"),
    "verify_failed": ("فشل التحقق من الملف قبل حفظه، لم يتغير شيء",
                      "Verification failed before saving; nothing was changed"),
}


class AppError(Exception):
    """خطأ برسالة معروفة يمكن عرضها بالعربية أو الإنجليزية."""

    def __init__(self, key, /, **params):
        self.key, self.params = key, params
        super().__init__(self.text("ar"))

    def text(self, lang="ar"):
        ar, en = MESSAGES[self.key]
        return (en if lang == "en" else ar).format(**self.params)


class UnsupportedFile(AppError):
    """لا نعرف حدود الاختصارات في الملف بيقين، فلا نكتب فوقه."""


class InvalidData(AppError, ValueError):
    """الطلب غير سليم أو لا يمكن تنفيذه."""


class Conflict(AppError):
    """تغيّر الملف منذ آخر قراءة."""


# ---------- القيم ----------

_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "n": "\n", "v": "\v", "f": "\f",
            "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\",
            "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029"}
_HEX = {"x": 2, "u": 4, "U": 8}

# قيم غير مقتبسة لها في YAML معنى خاص: أرقام وتواريخ ومنطقية وفارغة
_SPECIAL_PLAIN = re.compile(
    r"~|null|true|false|yes|no|on|off|y|n|[-+]?\.(inf|nan)"
    r"|[-+]?\.?[0-9][0-9a-fox_.,:+-]*([t ][0-9:.z +-]+)?", re.I)


def _unescape(m):
    kind, code = m.group(1)[0], m.group(1)[1:]
    if not code:
        return _ESCAPES[kind]  # KeyError: رمز هروب غير معروف
    char = chr(int(code, 16))
    char.encode("utf-8")  # أنصاف الأزواج البديلة مثل \ud83d يرفضها Espanso
    return char


def _scalar(raw):
    """يرجع (القيمة، ما بعدها من مسافات وتعليق). يرفع ValueError أو KeyError إن شك."""
    m = re.fullmatch(r'"((?:[^"\\]|\\.)*)"([ \t]*|[ \t]+#.*)', raw)
    if m:
        return re.sub(r"\\(x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|.)",
                      _unescape, m.group(1)), m.group(2)
    m = re.fullmatch(r"'((?:[^']|'')*)'([ \t]*|[ \t]+#.*)", raw)
    if m:
        return m.group(1).replace("''", "'"), m.group(2)
    m = re.fullmatch(r"(.*?)([ \t]*|[ \t]+#.*)", raw)
    value, tail = m.groups()
    if value in ("true", "false"):
        return value == "true", tail
    if (not value or value[0] in "\"'|>[]{}&*!%@`,#" or re.match(r"[-?:]([ \t]|$)", value)
            or re.search(r":([ \t]|$)", value) or _SPECIAL_PLAIN.fullmatch(value)):
        raise ValueError(value)
    return value, tail


def _q(value):
    """يكتب القيمة بصيغة YAML يفهمها Espanso: بين علامتي تنصيص، والمحارف الممنوعة مهرّبة."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return re.sub("[\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]",
                  lambda m: f"\\u{ord(m.group()):04x}", json.dumps(value, ensure_ascii=False))


# ---------- حدود الأسطر ----------

# محارف يرفضها Espanso خامًا، أو يعدّها نهاية سطر
_BAD_RAW = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ufffe\uffff]|\r(?!\n)")


def _scan(lines):
    """يصنّف كل سطر: (blank | comment | node | cont | block، المسافة البادئة).

    cont تكملة قيمة بدأت في سطر سابق، و block نص داخل كتلة | أو >. نتتبع علامات التنصيص
    والأقواس لأن تكملتها قد تشبه اختصارًا أو قسمًا جديدًا.
    """
    kinds = []
    mode = None       # None أو plain أو block أو flow أو after أو علامة التنصيص المفتوحة
    keep = False      # كتلة |+ تملك الأسطر الفارغة التي بعدها
    parent = -1       # عمود المفتاح أو الشرطة التي تتبعها القيمة الحالية
    depth = 0         # الأقواس المفتوحة
    fresh = False     # داخل الأقواس: هل نحن في بداية قيمة؟
    for no, line in enumerate(lines, 1):
        body = line.rstrip("\r\n")
        text = body.lstrip(" ")
        indent = len(body) - len(text)
        blank = not text.strip("\t")
        doubt = UnsupportedFile("boundaries", line=no)
        if mode == "block":
            if indent > parent or blank and keep:
                kinds.append(("block", indent))
                continue
            if blank:
                kinds.append(("blank", indent))
                continue
            mode = None
        if mode in (None, "plain"):
            if blank:
                kinds.append(("blank", indent))
                continue
            if text[0] == "#":
                kinds.append(("comment", indent))
                mode = None
                continue
            if text[0] == "\t":
                raise doubt
        if re.match(r"(---|\.\.\.)([ \t]|$)|%", body):
            if body.rstrip() == "---" and all(k in ("blank", "comment") for k, _ in kinds):
                kinds.append(("comment", 0))
                continue
            raise doubt
        if mode == "plain" and indent > parent:
            value = re.split(r"[ \t]#", text)[0]
            if re.search(r":([ \t]|$)", value):
                raise doubt
            kinds.append(("cont", indent))
            if value != text:
                mode = None
            continue
        if mode in (None, "plain"):
            mode, has_key = None, False
            kinds.append(("node", indent))
            i = start = indent
        else:
            kinds.append(("cont", indent))
            i, has_key = 0, True

        while True:
            if mode in ('"', "'"):
                pattern = r'(?:[^"\\]|\\.)*' if mode == '"' else r"(?:[^']|'')*"
                i = re.compile(pattern).match(body, i).end()
                if body[i:i + 1] != mode:
                    break  # تكملة النص في السطر التالي
                i += 1
                mode, fresh = ("flow", False) if depth else ("after", False)
            elif mode == "after":
                if re.fullmatch(r"[ \t]*(#.*)?", body[i:]):
                    mode = None
                    break
                m = re.compile(r"[ \t]*:(?=[ \t]|$)").match(body, i)
                if not m or has_key:
                    raise doubt
                mode, has_key, parent, i = None, True, start, m.end()
            elif mode == "flow":
                if i >= len(body):
                    break
                ch = body[i]
                if ch == "#" and (i == 0 or body[i - 1] in " \t"):
                    break
                if ch in "\"'" and fresh:
                    mode = ch
                elif ch in "[{":
                    depth, fresh = depth + 1, True
                elif ch in "]}":
                    depth, fresh = depth - 1, False
                    if not depth:
                        mode = "after"
                elif ch not in " \t":
                    fresh = ch in ",:"
                i += 1
            else:  # بداية قيمة أو مفتاح
                i += len(body[i:]) - len(body[i:].lstrip(" \t"))
                rest = body[i:]
                if not rest or rest[0] == "#":
                    break
                if re.match(r"-([ \t]|$)", rest) and not has_key:
                    parent, i = i, i + 1
                    start = i + len(body[i:]) - len(body[i:].lstrip(" "))
                elif re.match(r"\?([ \t]|$)", rest):
                    raise doubt
                elif rest[0] in "\"'":
                    mode, i = rest[0], i + 1
                elif rest[0] in "[{":
                    mode, depth, fresh, i = "flow", 1, True, i + 1
                elif rest[0] in "&!":
                    i += len(re.match(r"[^ \t]+", rest).group())
                elif rest[0] in "|>":
                    if not re.fullmatch(r"[|>][-+0-9]*([ \t]*|[ \t]+#.*)", rest):
                        raise doubt
                    mode, keep = "block", "+" in rest.split("#")[0]
                    break
                else:
                    value = re.split(r"[ \t]#", rest)[0]
                    m = re.search(r":(?=[ \t]|$)", value)
                    if not m:
                        mode = "plain" if value == rest else None
                        break
                    if has_key:
                        raise doubt
                    has_key, parent, i = True, i, i + m.end()
    if depth or mode in ('"', "'"):
        raise UnsupportedFile("boundaries", line=len(lines))
    return kinds


class Item:
    """اختصار واحد: أسطره [start, end)، وحقوله، وما يُعرض منه في الواجهة."""

    def __init__(self, start, end):
        self.start, self.end = start, end
        self.lines = {}   # اسم الحقل -> رقم سطره، للاختصار البسيط
        self.data = {}


class Doc:
    """الملف مقسّمًا إلى أسطر واختصارات. يرفع UnsupportedFile إن لم تتضح الحدود."""

    def __init__(self, raw):
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise UnsupportedFile("encoding") from None
        self.bom = BOM if text.startswith(BOM) else ""
        text = text[len(self.bom):]
        m = _BAD_RAW.search(text)
        if m:
            raise UnsupportedFile("bad_file_char", line=text.count("\n", 0, m.start()) + 1)
        self.lines = re.findall(r"[^\n]*\n|[^\n]+", text)
        self.eol = "\r\n" if self.lines and self.lines[0].endswith("\r\n") else "\n"
        self.kinds = _scan(self.lines)
        self.header = None   # رقم سطر matches:
        self.empty_list = False
        self.indent = 2
        self.items = []
        self._find_items()
        for item in self.items:
            self._read_item(item)

    def _find_items(self):
        section = None
        for i, (kind, indent) in enumerate(self.kinds):
            if kind in ("blank", "comment"):
                continue
            doubt = UnsupportedFile("boundaries", line=i + 1)
            body = self.lines[i].rstrip("\r\n")
            dash = kind == "node" and re.match(r" *-([ \t]|$)", body)
            if kind == "node" and indent == 0 and not dash:
                m = re.fullmatch(r"([A-Za-z_][\w-]*)[ \t]*:([ \t].*)?", body)
                if not m:
                    raise doubt
                section = m.group(1)
                if section == "matches":
                    value = re.split(r"(?:^|[ \t])#", m.group(2) or "")[0].strip(" \t")
                    self.empty_list = re.fullmatch(r"\[[ \t]*\]", value) is not None
                    if self.header is not None or (value and not self.empty_list):
                        raise doubt
                    self.header = i
            elif section is None:
                raise doubt
            elif section == "matches":
                if dash and not self.items and not self.empty_list:
                    self.indent = indent
                if dash and indent == self.indent and not self.empty_list:
                    self.items.append(Item(i, i + 1))
                elif self.items and (kind != "node" or indent > self.indent):
                    self.items[-1].end = i + 1
                else:
                    raise doubt

    def _read_item(self, item):
        fields, simple, column = [], True, None  # fields: [اسم، نص القيمة، أسطر التكملة]
        for i in range(item.start, item.end):
            kind, indent = self.kinds[i]
            body = self.lines[i].rstrip("\r\n")
            if i == item.start:
                body = re.sub("-", " ", body, count=1)
                indent = column = len(body) - len(body.lstrip(" "))
            m = re.fullmatch(r" *([A-Za-z_]+)[ \t]*:(?:[ \t]+(.*))?", body)
            if kind == "node" and indent == column and m:
                name = m.group(1)
                simple = simple and name in SIMPLE_KEYS and name not in item.lines
                item.lines[name] = i
                fields.append([name, m.group(2) or "", []])
            elif kind not in ("blank", "comment"):
                simple = False
                if fields:
                    fields[-1][2].append(body)
        values = {}
        for name, raw, more in fields:
            try:
                value = _scalar(raw)[0]
                if more or isinstance(value, bool) != (name in BOOL_KEYS):
                    raise ValueError(name)
                values[name] = value
            except (ValueError, KeyError, OverflowError):
                simple = False
        if simple and "trigger" in values and "replace" in values:
            item.data = values
        else:
            item.data = _locked(fields, values, self.lines[item.start:item.end])


def _locked(fields, values, lines):
    """وصف اختصار متقدم للعرض فقط. triggers تحوي ما فهمناه بيقين."""
    raw = {name: "\n".join([text] * (text not in ("", "|", ">", "|-", ">-", "|+", ">+")) +
                           [m.strip() for m in more]) for name, text, more in fields}
    triggers = [values["trigger"]] if "trigger" in values else []
    if not triggers and "triggers" in raw:
        flow = re.fullmatch(r"\[(.*)\][ \t]*", raw["triggers"])
        parts = (re.findall(r""" *("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^,]+)""", flow.group(1))
                 if flow else re.findall(r"^-[ \t]+(.*)", raw["triggers"], re.M))
        try:
            triggers = [t for t in (_scalar(p)[0] for p in parts) if isinstance(t, str)]
        except (ValueError, KeyError, OverflowError):
            pass
    def pick(names):
        return next((values.get(n, raw[n]) for n in names if n in raw), "")
    data = {k: v for k, v in values.items() if k in BOOL_KEYS}
    data.update(locked=True, triggers=triggers,
                trigger=", ".join(triggers) or pick(("trigger", "triggers", "regex")),
                replace=pick(("replace", "form", "markdown", "html", "image_path"))
                or ("" if fields else "".join(lines).strip()))
    return data


# ---------- القراءة ----------

def _read():
    try:
        with open(MATCH_FILE, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return b""


def _snapshot(raw):
    return {"matches": [item.data for item in Doc(raw).items],
            "version": hashlib.sha256(raw).hexdigest()}


def load():
    return _snapshot(_read())


# ---------- الكتابة ----------

_lock = threading.Lock()
_deleted = None  # آخر اختصار حُذف: (أسطره، رقمه، بُعده عمّا قبله)


def _joined(lines, eol):
    """نص الأسطر، مع إكمال نهاية السطر الأخير لأن الإضافة بعده تحتاج إليها."""
    text = "".join(lines)
    return text if not text or text.endswith("\n") else text + eol


def _outside(doc):
    inside = {i for item in doc.items for i in range(item.start, item.end)}
    return [line for i, line in enumerate(doc.lines) if i not in inside]


def _set_value(line, value):
    m = re.match(r" *(?:- +)?[A-Za-z_]+[ \t]*:[ \t]+", line)
    body = line.rstrip("\r\n")
    return m.group() + _q(value) + _scalar(body[m.end():])[1] + line[len(body):]


def _check(doc, trigger, replace, current=None):
    if not isinstance(trigger, str) or not trigger.strip():
        raise InvalidData("empty_trigger")
    if not isinstance(replace, str) or not replace:
        raise InvalidData("empty_replace", trigger=trigger)
    try:
        (trigger + replace).encode("utf-8")
    except UnicodeEncodeError:
        raise InvalidData("bad_char") from None
    # المكرر من قبل في الملف يقبله Espanso، فلا نمنع تعديل نصه
    if trigger != current and any(trigger in item.data.get("triggers", [item.data["trigger"]])
                                  for item in doc.items):
        raise InvalidData("dup_trigger", trigger=trigger)


def _splice(lines, start, end, new, eol):
    """يستبدل الأسطر [start, end) ويضمن أن ما قبل السطر الأخير ينتهي بنهاية سطر."""
    out = lines[:start] + new + lines[end:]
    return [line if line.endswith("\n") or i == len(out) - 1 else line + eol
            for i, line in enumerate(out)]


def _add(doc, trigger, replace, word):
    _check(doc, trigger, replace)
    pad, eol = " " * doc.indent, doc.eol
    new = [f"{pad}- trigger: {_q(trigger)}{eol}", f"{pad}  replace: {_q(replace)}{eol}"]
    if word:
        new.append(f"{pad}  word: true{eol}")
    lines, outside, index = doc.lines, _outside(doc), len(doc.items)
    # كتلة | في آخر الملف بلا نهاية سطر: أي سطر بعدها يغيّر نصها، فنضيف قبلها
    open_block = lines and not lines[-1].endswith("\n") and doc.kinds[-1][0] == "block"
    if doc.header is None:
        if open_block:
            raise InvalidData("verify_failed")
        head = ([] if any(line.strip() for line in lines) else [HEADER + eol]) + ["matches:" + eol]
        pos, new = len(lines), head + new
        outside = _splice(outside, len(outside), len(outside), head, eol)
    elif doc.empty_list:
        pos = doc.header + 1
        head = re.sub(r"[ \t]*\[[ \t]*\]", "", lines[doc.header], count=1)
        lines = _splice(lines, doc.header, pos, [head], eol)
        outside = [head if i == doc.header else line for i, line in enumerate(outside)]
    else:
        if open_block and doc.items and doc.items[-1].end == len(lines):
            index -= 1
        pos = doc.items[index - 1].end if index else doc.header + 1
    data = {"trigger": trigger, "replace": replace, **({"word": True} if word else {})}
    return _splice(lines, pos, pos, new, eol), index, data, outside


def _update(doc, index, trigger, replace, word):
    item = doc.items[index]
    _check(doc, trigger, replace, item.data["trigger"])
    data = {**item.data, "trigger": trigger, "replace": replace}
    if word != item.data.get("word", False) and not {"left_word", "right_word"} & set(item.data):
        data["word"] = word
    lines = list(doc.lines)
    for key, value in data.items():
        if key in item.lines and value != item.data[key]:
            lines[item.lines[key]] = _set_value(lines[item.lines[key]], value)
    if "word" in data and "word" not in item.lines:
        first = doc.lines[item.start]
        pad = " " * re.match(r" *- +", first).end()
        pos = item.lines["replace"] + 1
        lines = _splice(lines, pos, pos, [f"{pad}word: true{doc.eol}"], doc.eol)
    return lines, data


def _undo(doc):
    if _deleted is None or doc.header is None or doc.empty_list:
        raise InvalidData("no_undo")
    removed, index, gap = _deleted
    index = min(index, len(doc.items))
    after = doc.items[index - 1].end if index else doc.header + 1
    limit = doc.items[index].start if index < len(doc.items) else len(doc.lines)
    pos = min(after + gap, limit)
    return _splice(doc.lines, pos, pos, removed, doc.eol), index


def _verify(old, new, index, change, outside):
    """يثبت أن التغيير المطلوب حدث، وأن كل ما عداه بقي حرفيًا.

    change قاموس الحقول المتوقعة، أو أسطر الاختصار المستعاد، أو None عند الحذف.
    """
    def texts(doc):
        return [_joined(doc.lines[i.start:i.end], doc.eol) for i in doc.items]
    before, after = texts(old), texts(new)
    if len(before) >= len(after):  # تعديل أو حذف
        before.pop(index)
    done = True
    if change is not None:
        text = after.pop(index)
        done = (new.items[index].data == change if isinstance(change, dict)
                else text == _joined(change, old.eol))
    return (done and before == after and new.bom == old.bom
            and _joined(_outside(new), old.eol) == _joined(outside, old.eol))


def _backup():
    if not os.path.exists(MATCH_FILE):
        return
    os.makedirs(BACKUP_DIR, exist_ok=True)
    name = time.strftime("base-%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}.yml.bak"
    shutil.copy2(MATCH_FILE, os.path.join(BACKUP_DIR, name))
    old = sorted(f for f in os.listdir(BACKUP_DIR) if f.endswith(".bak"))
    for f in old[:-MAX_BACKUPS]:
        os.remove(os.path.join(BACKUP_DIR, f))


def _write(old_raw, new_raw):
    _backup()
    target = os.path.realpath(MATCH_FILE)  # قد يكون رابطًا إلى مجلد آخر، فلا نستبدل الرابط
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(new_raw)
        if _read() != old_raw:
            raise Conflict("conflict")
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def change(op, version, index=None, trigger=None, replace=None, word=False):
    """ينفّذ عملية واحدة (add أو update أو delete أو undo) ويرجع القائمة ومكانها فيها."""
    global _deleted
    with _lock:
        raw = _read()
        # التراجع لا يعتمد على ما تعرضه الواجهة، فلا يمنعه تغيّر الملف
        if op != "undo" and hashlib.sha256(raw).hexdigest() != version:
            raise Conflict("conflict")
        doc = Doc(raw)
        outside, deleted = _outside(doc), None
        if op in ("update", "delete"):
            if type(index) is not int or not 0 <= index < len(doc.items):
                raise InvalidData("verify_failed")
            if doc.items[index].data.get("locked"):
                raise InvalidData("locked")
        if op == "add":
            lines, index, expected, outside = _add(doc, trigger, replace, word is True)
        elif op == "update":
            lines, expected = _update(doc, index, trigger, replace, word is True)
        elif op == "delete":
            item, expected = doc.items[index], None
            after = doc.items[index - 1].end if index else doc.header + 1
            deleted = (doc.lines[item.start:item.end], index, item.start - after)
            lines = doc.lines[:item.start] + doc.lines[item.end:]
        elif op == "undo":
            lines, index = _undo(doc)
            expected = _deleted[0]
        else:
            raise InvalidData("verify_failed")
        new_raw = (doc.bom + "".join(lines)).encode("utf-8")
        try:
            ok = _verify(doc, Doc(new_raw), index, expected, outside)
        except AppError:
            ok = False
        if not ok:
            raise InvalidData("verify_failed")
        if new_raw != raw:
            _write(raw, new_raw)
        if op in ("delete", "undo"):
            _deleted = deleted
        return {**_snapshot(new_raw), "index": index}
