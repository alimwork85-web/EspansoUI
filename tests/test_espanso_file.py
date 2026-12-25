"""اختبارات القراءة والكتابة. التشغيل: python -m unittest discover tests"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import espanso_file as ef  # noqa: E402

# بنية الملف الذي ينشئه Espanso عند أول تشغيل: تعليقات، واختصار بسيط، واختصاران فيهما
# vars، وتعليق أخير بلا نهاية سطر
DEFAULT = """# espanso match file

# Docs: https://espanso.org/docs/

matches:
  # Simple text replacement
  - trigger: ":espanso"
    replace: "Hi there!"

  # NOTE: mind the indentation!

  # Print the current date
  - trigger: ":date"
    replace: "{{mydate}}"
    vars:
      - name: mydate
        type: date
        params:
          format: "%m/%d/%Y"

  # Print the output of a shell command
  - trigger: ":shell"
    replace: "{{output}}"
    vars:
      - name: output
        type: shell
        params:
          cmd: "echo 'Hello from your shell'"

  # And much more!"""

SIMPLE = 'matches:\n  - trigger: ";a"\n    replace: "one"\n  - trigger: ";b"\n    replace: "two"\n'


class FileCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "match", "base.yml")
        os.makedirs(os.path.dirname(self.path))
        for name, value in (("MATCH_FILE", self.path),
                            ("BACKUP_DIR", os.path.join(folder.name, "backups"))):
            patch = mock.patch.object(ef, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def put(self, text):
        with open(self.path, "wb") as f:
            f.write(text.encode("utf-8"))

    def get(self):
        with open(self.path, "rb") as f:
            return f.read().decode("utf-8")

    def matches(self):
        return ef.load()["matches"]

    def change(self, op, **args):
        return ef.change(op, ef.load()["version"], **args)

    def add(self, trigger, replace, **args):
        return self.change("add", trigger=trigger, replace=replace, **args)

    def update(self, index, **args):
        old = self.matches()[index]
        return self.change("update", index=index, **{
            "trigger": old["trigger"], "replace": old["replace"],
            "word": old.get("word", False), **args})


class DefaultFile(FileCase):
    def test_opens_with_advanced_ones_locked(self):
        self.put(DEFAULT)
        got = [(m["trigger"], bool(m.get("locked"))) for m in self.matches()]
        self.assertEqual(got, [(":espanso", False), (":date", True), (":shell", True)])

    def test_add_changes_nothing_else(self):
        self.put(DEFAULT)
        self.add(";x", "new")
        last = "          cmd: \"echo 'Hello from your shell'\"\n"
        self.assertEqual(self.get(), DEFAULT.replace(
            last, last + '  - trigger: ";x"\n    replace: "new"\n'))

    def test_edit_touches_one_line(self):
        self.put(DEFAULT)
        self.update(0, replace="Hello")
        self.assertEqual(self.get(), DEFAULT.replace("Hi there!", "Hello"))

    def test_locked_cannot_be_changed(self):
        self.put(DEFAULT)
        for op in ("update", "delete"):
            with self.assertRaises(ef.InvalidData):
                self.change(op, index=1, trigger="x", replace="y")
        self.assertEqual(self.get(), DEFAULT)


class KeepsEverythingElse(FileCase):
    def test_delete_then_undo_is_byte_identical(self):
        for text in (DEFAULT, SIMPLE, SIMPLE.rstrip("\n"), SIMPLE.replace("\n", "\r\n"),
                     ef.BOM + SIMPLE, "global_vars: []\n" + SIMPLE + "imports:\n  - a.yml\n"):
            self.put(text)
            for index, item in enumerate(self.matches()):
                if not item.get("locked"):
                    self.change("delete", index=index)
                    self.assertNotIn(item["replace"], [m["replace"] for m in self.matches()])
                    self.change("undo")
                    self.assertEqual(self.get(), text)

    def test_undo_keeps_what_was_added_after_delete(self):
        self.put(SIMPLE)
        self.change("delete", index=0)
        self.add(";c", "three")
        self.change("undo")
        self.assertEqual([m["trigger"] for m in self.matches()], [";a", ";b", ";c"])

    def test_undo_returns_between_its_comments(self):
        text = ('matches:\n  - trigger: a1\n    replace: x\n  # about b\n  - trigger: b1\n'
                '    replace: two\n\n  # about c\n  - trigger: c1\n    replace: z\n')
        self.put(text)
        self.change("delete", index=1)
        self.update(0, word=True)
        self.change("undo")
        self.assertEqual(self.get(), text.replace("replace: x\n", "replace: x\n    word: true\n"))

    def test_undo_twice_is_refused(self):
        self.put(SIMPLE)
        self.change("delete", index=0)
        self.change("undo")
        with self.assertRaises(ef.InvalidData):
            self.change("undo")
        self.assertEqual(self.get(), SIMPLE)

    def test_line_endings_bom_and_line_comments(self):
        text = ef.BOM + ('# top\r\nmatches: # list\r\n- trigger: ;a # mine\r\n'
                         "  replace: 'it''s'   # keep\r\n\r\nglobal_vars:\r\n  - name: x\r\n")
        self.put(text)
        self.update(0, replace="new", trigger=";z")
        text = text.replace(";a #", '";z" #').replace("'it''s'", '"new"')
        self.assertEqual(self.get(), text)
        self.add(";b", "two")
        self.assertEqual(self.get(), text.replace(
            "# keep\r\n", '# keep\r\n- trigger: ";b"\r\n  replace: "two"\r\n'))

    def test_open_block_at_end_of_file(self):
        # سطر جديد بعد الكتلة يضيف إلى نصها نهاية سطر لم تكن فيه
        text = 'matches:\n  - trigger: ";a"\n    replace: |\n      abc'
        self.put(text)
        self.add(";b", "two")
        self.assertTrue(self.get().endswith(text[len("matches:\n"):]))
        self.assertEqual([m["trigger"] for m in self.matches()], [";b", ";a"])

    def test_blank_lines_after_block(self):
        text = ('matches:\n  - trigger: ";a"\n    replace: |\n      abc\n\n'
                '  - trigger: ";b"\n    replace: two\n\n  - trigger: ";c"\n    replace: three\n')
        self.put(text)
        self.change("delete", index=1)
        self.assertEqual(self.get(), text.replace('  - trigger: ";b"\n    replace: two\n', ""))


class EmptyForms(FileCase):
    def test_add_to_files_without_matches(self):
        entry = '  - trigger: ";a"\n    replace: "one"\n'
        for before, after in (
                ("", ef.HEADER + "\nmatches:\n" + entry),
                ("matches: []\n", "matches:\n" + entry),
                ("matches: [ ] # none\n# end\n", "matches: # none\n" + entry + "# end\n"),
                ("matches:\n# later\n", "matches:\n" + entry + "# later\n"),
                ("# only a comment", "# only a comment\nmatches:\n" + entry),
                ("global_vars:\n  - name: x", "global_vars:\n  - name: x\nmatches:\n" + entry)):
            with self.subTest(before):
                self.put(before)
                self.assertEqual(self.matches(), [])
                self.add(";a", "one")
                self.assertEqual(self.get(), after)

    def test_missing_file(self):
        self.assertEqual(self.matches(), [])
        self.add(";a", "one")
        self.assertEqual(self.matches(), [{"trigger": ";a", "replace": "one"}])


class LocksWhatItDoesNotKnow(FileCase):
    def test_locked_values(self):
        for value in ("yes", "No", "null", "~", "123", "0x1F", "1.5e3", ".inf", "2026-01-02",
                      "0501234567", "true", "|\n      text", ">-\n      text", "two\n      lines",
                      '"two\n      lines"', "*x", "&x hi", "!!str hi", '"\\ud83d\\ude00"',
                      '"\\q"', "", "x\n    unknown: 1", "x\n    word: yes",
                      "x\n    replace: y"):
            with self.subTest(value):
                self.put(f'matches:\n  - trigger: ";a"\n    replace: {value}\n'
                         '  - trigger: ";b"\n    replace: two\n')
                self.assertEqual([m.get("locked", False) for m in self.matches()], [True, False])
                self.add(";c", "three")
                self.change("delete", index=1)

    def test_triggers_and_regex_are_shown(self):
        self.put('matches:\n  - triggers: [";a", ;b]\n    replace: x\n  - triggers:\n'
                 '      - ";c"\n      - "-d"\n    replace: x\n  - regex: "a+"\n    replace: x\n')
        self.assertEqual([m["triggers"] for m in self.matches()], [[";a", ";b"], [";c", "-d"], []])
        self.assertEqual(self.matches()[2]["trigger"], "a+")

    def test_text_that_looks_like_a_shortcut_is_not_one(self):
        for value in ('"x\n  - trigger: y\nmatches: z"', "|\n      - trigger: y\n      #x\n",
                      '["x\n  - trigger: y", z]'):
            self.put(f"matches:\n  - trigger: a1\n    replace: {value}\n")
            self.assertEqual(len(self.matches()), 1)

    def test_unclear_boundaries_make_the_file_read_only(self):
        for text in ('matches:\n  - trigger: "a\n', "matches:\n  - a: [b\n", "matches: [{a: b}]\n",
                     SIMPLE + "matches:\n", "matches:\n\t- trigger: a\n", SIMPLE + "---\n",
                     SIMPLE + " - trigger: x\n", "? a\n", "just text\n", "# x\u2028matches:\n",
                     'matches:\n  - trigger: "a" "b"\n', "matches:\n  - trigger: a: b\n", SIMPLE.replace("one", "o\x0cne")):
            with self.subTest(text):
                self.put(text)
                with self.assertRaises(ef.UnsupportedFile) as caught:
                    self.matches()
                self.assertNotEqual(caught.exception.text("ar"), caught.exception.text("en"))
                self.assertEqual(self.get(), text)

    def test_not_utf8(self):
        with open(self.path, "wb") as f:
            f.write(b"matches: \xff\n")
        with self.assertRaises(ef.UnsupportedFile):
            self.matches()


class Writing(FileCase):
    def test_special_characters_round_trip(self):
        text = "".join(map(chr, [*range(1, 0x100), 0x2028, 0x2029, 0xFEFF, 0xFFFE, 0xFFFF, 0x1F600]))
        self.add(";a", text)
        self.assertEqual(self.matches()[0]["replace"], text)
        self.assertIsNone(ef._BAD_RAW.search(self.get()))
        self.assertIn("\U0001f600", self.get())  # Espanso يرفض \ud83d\ude00

    def test_broken_character_is_refused(self):
        with self.assertRaises(ef.InvalidData):
            self.add(";a", "\ud83d")
        self.assertFalse(os.path.exists(self.path))

    def test_external_change_is_detected(self):
        self.put(SIMPLE)
        version = ef.load()["version"]
        self.put(SIMPLE + "# edited outside\n")
        for op in ("add", "update", "delete"):
            with self.assertRaises(ef.Conflict):
                ef.change(op, version, index=0, trigger=";c", replace="three")
        self.assertEqual(self.get(), SIMPLE + "# edited outside\n")

    def test_duplicate_and_empty(self):
        self.put('matches:\n  - triggers: [";a"]\n    replace: x\n')
        for trigger, replace in ((";a", "x"), (" ", "x"), (";b", "")):
            with self.assertRaises(ef.InvalidData):
                self.add(trigger, replace)

    def test_repeated_trigger_in_the_file_can_still_be_edited(self):
        text = SIMPLE.replace(";b", ";a")
        self.put(text)
        self.update(1, replace="new")
        self.assertEqual(self.get(), text.replace("two", "new"))
        self.put(SIMPLE)
        with self.assertRaises(ef.InvalidData):
            self.update(1, trigger=";a")

    def test_word(self):
        self.put(SIMPLE)
        self.update(0, word=True)
        self.assertEqual(self.get(), SIMPLE.replace('"one"\n', '"one"\n    word: true\n'))
        self.update(0, word=False)
        self.assertEqual(self.get(), SIMPLE.replace('"one"\n', '"one"\n    word: false\n'))
        self.add(";c", "three", word=True)
        self.assertEqual(self.matches()[2], {"trigger": ";c", "replace": "three", "word": True})

    def test_left_and_right_word_survive(self):
        text = SIMPLE.replace('"one"\n', '"one"\n    left_word: true\n    right_word: false\n')
        self.put(text)
        self.update(0, replace="1", word=True)
        self.assertEqual(self.get(), text.replace('"one"', '"1"'))

    def test_verification_stops_a_bad_write(self):
        self.put(SIMPLE)
        with mock.patch.object(ef, "_q", lambda value: '"wrong"'):
            with self.assertRaises(ef.InvalidData):
                self.add(";c", "three")
        self.assertEqual(self.get(), SIMPLE)

    def test_verification_compares_everything_else(self):
        self.put("# note\n" + SIMPLE)
        splice = ef._splice
        for old, new in (("one", "ONE"), ("# note", "# gone")):
            def damage(*args):
                return [line.replace(old, new) for line in splice(*args)]
            with self.subTest(old), mock.patch.object(ef, "_splice", damage):
                with self.assertRaises(ef.InvalidData):
                    self.add(";c", "three")
            self.assertEqual(self.get(), "# note\n" + SIMPLE)

    def test_change_at_the_last_moment_is_not_overwritten(self):
        self.put(SIMPLE)
        with mock.patch.object(ef, "_backup", lambda: self.put(SIMPLE + "# late\n")):
            with self.assertRaises(ef.Conflict):
                self.add(";c", "three")
        self.assertEqual(self.get(), SIMPLE + "# late\n")
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["base.yml"])

    def test_old_backups_are_removed(self):
        self.put(SIMPLE)
        os.makedirs(ef.BACKUP_DIR)
        for i in range(ef.MAX_BACKUPS):
            open(os.path.join(ef.BACKUP_DIR, f"base-2020-{i:02d}.yml.bak"), "w").close()
        self.add(";c", "three")
        names = os.listdir(ef.BACKUP_DIR)
        self.assertEqual(len(names), ef.MAX_BACKUPS)
        self.assertNotIn("base-2020-00.yml.bak", names)

    def test_backup_before_write(self):
        self.put(SIMPLE)
        self.add(";c", "three")
        name, = os.listdir(ef.BACKUP_DIR)
        with open(os.path.join(ef.BACKUP_DIR, name), encoding="utf-8") as f:
            self.assertEqual(f.read(), SIMPLE)


class Location(unittest.TestCase):
    def test_config_dir(self):
        with tempfile.TemporaryDirectory() as home:
            def found(**env):
                env = {"USERPROFILE": home, "PATH": "", **env}
                with mock.patch.dict(os.environ, env), mock.patch.object(ef, "LOCALAPPDATA", home):
                    os.environ.pop("ESPANSO_UI_FILE", None)
                    return ef._match_file()
            default = os.path.join(ef.APPDATA, "espanso", "match", "base.yml")
            self.assertEqual(found(ESPANSO_CONFIG_DIR=os.path.join(home, "none")), default)
            for parts in ((".config", "espanso"), (".espanso",), ("custom",)):
                folder = os.path.join(home, *parts)
                os.makedirs(folder)
                env = {"ESPANSO_CONFIG_DIR": folder} if parts == ("custom",) else {}
                self.assertEqual(found(**env), os.path.join(folder, "match", "base.yml"))


if __name__ == "__main__":
    unittest.main()
