"""数据层：双路径 Markdown 存储。

目录结构（与 references/data-format.md 一致）::

    <data_root>/schedules/YYYY-MM-DD.md
    <data_root>/inspirations/YYYY-MM-DD.md
    <data_root>/inspirations/images/<附件图片>

日程条目是带完成状态的一行；灵感条目是一个围栏代码块，包含 title/content。
旧的 ``- 条目`` 写法仍然可读，写回时迁移成新格式。

本模块不依赖 Qt，可脱离界面单独测试。
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

KIND_SCHEDULE = "schedule"
KIND_INSPIRATION = "inspiration"
KINDS = (KIND_SCHEDULE, KIND_INSPIRATION)

DEFAULT_INSPIRATION_TITLE = "新想法"

_SUBDIRS = {KIND_SCHEDULE: "schedules", KIND_INSPIRATION: "inspirations"}
_IMAGE_DIR = "images"
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}

# 新日程：- [ ] 09:00 开会 / - [x] 18:00 下班
_RE_CHECKBOX = re.compile(r"^-\s+\[([ xX])\]\s+(.+?)\s*$")
# 旧日程 / 旧灵感兼容
_RE_BRACKET = re.compile(r"^-\s+\[(\d{1,2}:\d{2})\]\s+(.+?)\s*$")
_RE_BARE_TIME = re.compile(r"^-\s+(\d{1,2}:\d{2})\s+(.+?)\s*$")
_RE_PLAIN = re.compile(r"^-\s+(.+?)\s*$")
_RE_TIME = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")
_RE_IMAGE = re.compile(r"\s*!\[[^\]]*\]\(([^)]+)\)\s*$")
_RE_LEGACY_BRACKET = re.compile(r"^\[(\d{1,2}:\d{2})\]\s+(.+)$")
_RE_FIELD = re.compile(r"^(title|content|image|archived)\s*:\s*(.*)$")
_RE_FENCE = re.compile(r"^\s*```")

# update() 的默认值：保留原字段，不因改一项而丢其它字段
KEEP_IMAGE = object()
KEEP_ARCHIVED = object()
KEEP_TITLE = object()
KEEP_DONE = object()


def is_valid_time(value: str) -> bool:
    return bool(_RE_TIME.fullmatch(value.strip()))


def _split_image(text: str) -> tuple[str, str | None]:
    match = _RE_IMAGE.search(text)
    if not match:
        return text.strip(), None
    return text[: match.start()].strip(), match.group(1).strip()


@dataclass(frozen=True)
class Entry:
    """文件中的一条记录。

    日程：``line_no`` 是所在行，``end_line`` 通常等于 ``line_no``。
    灵感：``line_no`` 是围栏代码块起始行，``end_line`` 是结束围栏行。
    """

    line_no: int
    text: str
    time: str | None = None
    bracket: bool = False
    image: str | None = None
    archived: bool = False
    title: str = ""
    done: bool = False
    end_line: int | None = None

    @property
    def last_line(self) -> int:
        return self.line_no if self.end_line is None else self.end_line

    def to_line(self) -> str:
        """序列化为日程单行；日程统一带 ``[ ]`` / ``[x]`` 完成标记。"""
        if not self.time:
            body = self.text
        elif self.bracket:
            body = f"[{self.time}] {self.text}"
        else:
            body = f"{self.time} {self.text}"
        if self.archived:
            body = f"[归档] {body}"
        mark = "x" if self.done else " "
        line = f"- [{mark}] {body}"
        if self.image:
            line += f" ![]({self.image})"
        return line

    def to_block(self) -> list[str]:
        """序列化为灵感围栏代码块（title/content，可选 image/archived）。"""
        lines = ["```"]
        lines.append(f"title: {self.title.strip() or DEFAULT_INSPIRATION_TITLE}")
        lines.append("content:")
        for raw in self.text.split("\n"):
            lines.append(f"    {raw}" if raw else "    ")
        if self.image:
            lines.append(f"image: {self.image}")
        if self.archived:
            lines.append("archived: true")
        lines.append("```")
        return lines


def _parse_schedule_body(
    body: str, line_no: int, done: bool = False
) -> Entry:
    match = _RE_BRACKET.match(f"- {body}")
    if match:
        text, image = _split_image(match.group(2))
        return Entry(
            line_no, text, match.group(1), bracket=True, image=image, done=done
        )
    match = _RE_BARE_TIME.match(f"- {body}")
    if match:
        text, image = _split_image(match.group(2))
        return Entry(line_no, text, match.group(1), bracket=False, image=image, done=done)
    text, image = _split_image(body)
    return Entry(line_no, text, None, bracket=False, image=image, done=done)


def parse_entry(line: str, line_no: int) -> Entry | None:
    """解析一条日程（兼容新复选框和旧 ``- HH:MM 内容``）。"""
    match = _RE_CHECKBOX.match(line)
    if match:
        done = match.group(1).lower() == "x"
        return _parse_schedule_body(match.group(2), line_no, done)
    match = _RE_BRACKET.match(line)
    if match:
        text, image = _split_image(match.group(2))
        return Entry(line_no, text, match.group(1), bracket=True, image=image)
    match = _RE_BARE_TIME.match(line)
    if match:
        text, image = _split_image(match.group(2))
        return Entry(line_no, text, match.group(1), bracket=False, image=image)
    match = _RE_PLAIN.match(line)
    if match:
        text, image = _split_image(match.group(1))
        return Entry(line_no, text, None, bracket=False, image=image)
    return None


def _parse_legacy_inspiration(line: str, line_no: int) -> Entry | None:
    match = _RE_PLAIN.match(line)
    if match is None:
        return None
    text, image = _split_image(match.group(1))
    archived = False
    if text.startswith("[归档]"):
        archived = True
        text = text[len("[归档]") :].strip()
    else:
        legacy = _RE_LEGACY_BRACKET.match(text)
        if legacy:
            text = legacy.group(2)
    return Entry(
        line_no,
        text,
        None,
        bracket=False,
        image=image,
        archived=archived,
        title=DEFAULT_INSPIRATION_TITLE,
        end_line=line_no,
    )


def _strip_content_indent(line: str) -> str:
    if line.startswith("    "):
        return line[4:]
    if line.startswith("\t"):
        return line[1:]
    return line


def _parse_inspiration_block(
    lines: list[str], start: int, end: int
) -> Entry | None:
    title = DEFAULT_INSPIRATION_TITLE
    content_lines: list[str] = []
    image: str | None = None
    archived = False
    in_content = False

    for line in lines[start + 1 : end]:
        match = _RE_FIELD.match(line)
        # 字段只在行首；缩进行属于 content
        if match and not line.startswith((" ", "\t")):
            key, value = match.group(1), match.group(2).strip()
            if key == "title":
                title = value or DEFAULT_INSPIRATION_TITLE
                in_content = False
            elif key == "content":
                in_content = True
                if value:
                    content_lines.append(value)
            elif key == "image":
                image = value or None
                in_content = False
            elif key == "archived":
                archived = value.lower() in {"1", "true", "yes", "是"}
                in_content = False
            continue
        if in_content:
            content_lines.append(_strip_content_indent(line))

    content = "\n".join(content_lines).strip("\n")
    if not content.strip():
        return None
    return Entry(
        start,
        content,
        None,
        bracket=False,
        image=image,
        archived=archived,
        title=title.strip() or DEFAULT_INSPIRATION_TITLE,
        end_line=end,
    )


def _parse_entries(kind: str, lines: list[str]) -> list[Entry]:
    if kind == KIND_SCHEDULE:
        entries = []
        for line_no, line in enumerate(lines):
            entry = parse_entry(line, line_no)
            if entry is not None:
                entries.append(entry)
        return entries

    entries = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if _RE_FENCE.match(line):
            end = index + 1
            while end < len(lines) and not _RE_FENCE.match(lines[end]):
                end += 1
            if end >= len(lines):
                break  # 未闭合的围栏不猜内容
            entry = _parse_inspiration_block(lines, index, end)
            if entry is not None:
                entries.append(entry)
            index = end + 1
            continue
        entry = _parse_legacy_inspiration(line, index)
        if entry is not None:
            entries.append(entry)
        index += 1
    return entries


class DataManager:
    """日程 / 灵感的唯一写入口。kind 在内部映射到固定子目录。"""

    def __init__(self, data_root: str | Path):
        self.data_root = Path(data_root).expanduser()
        for sub in _SUBDIRS.values():
            (self.data_root / sub).mkdir(parents=True, exist_ok=True)

    # ---------- 路径 ----------

    def dir_for(self, kind: str) -> Path:
        self._check_kind(kind)
        return self.data_root / _SUBDIRS[kind]

    def path_for(self, kind: str, day: date) -> Path:
        self._check_day(day)
        return self.dir_for(kind) / f"{day.isoformat()}.md"

    def images_dir(self) -> Path:
        path = self.dir_for(KIND_INSPIRATION) / _IMAGE_DIR
        path.mkdir(parents=True, exist_ok=True)
        return path

    def resolve_image(self, relative: str) -> Path:
        """把条目里的相对图片路径解析成绝对路径，并阻止越界。"""
        base = self.dir_for(KIND_INSPIRATION).resolve()
        candidate = (base / relative).resolve()
        if not candidate.is_relative_to(base):
            raise ValueError(f"图片路径越界：{relative!r}")
        return candidate

    # ---------- 读 ----------

    def read(self, kind: str, day: date) -> list[Entry]:
        path = self.path_for(kind, day)
        if not path.exists():
            return []
        entries = _parse_entries(kind, self._read_lines(path))
        if kind == KIND_SCHEDULE:
            entries.sort(
                key=lambda entry: (
                    (0, entry.time, entry.line_no)
                    if entry.time
                    else (1, "", entry.line_no)
                )
            )
        return entries

    def count(self, kind: str, day: date) -> int:
        return len(self.read(kind, day))

    def all_entries(self, kind: str) -> list[tuple[date, Entry]]:
        """按日期倒序返回全部条目，供灵感墙跨日期检索。"""
        result: list[tuple[date, Entry]] = []
        for path in sorted(self.dir_for(kind).glob("*.md"), reverse=True):
            try:
                day = date.fromisoformat(path.stem)
            except ValueError:
                continue  # 不认识的 .md 文件忽略，不报错
            for entry in self.read(kind, day):
                result.append((day, entry))
        return result

    def latest_inspiration(self) -> tuple[date, Entry] | None:
        entries = [
            pair
            for pair in self.all_entries(KIND_INSPIRATION)
            if not pair[1].archived
        ]
        if not entries:
            return None
        return max(entries, key=lambda pair: (pair[0], pair[1].line_no))

    def _find_entry(self, kind: str, lines: list[str], line_no: int) -> Entry:
        for entry in _parse_entries(kind, lines):
            if entry.line_no == line_no:
                return entry
        raise ValueError("目标行不是条目")

    def set_done(self, day: date, line_no: int, done: bool) -> None:
        path = self.path_for(KIND_SCHEDULE, day)
        lines = self._read_lines(path)
        entry = self._find_entry(KIND_SCHEDULE, lines, line_no)
        lines[line_no] = Entry(
            entry.line_no,
            entry.text,
            entry.time,
            bracket=entry.bracket,
            image=entry.image,
            archived=entry.archived,
            done=bool(done),
            end_line=entry.end_line,
        ).to_line()
        self._atomic_write(path, lines)

    def set_archived(
        self, kind: str, day: date, line_no: int, archived: bool
    ) -> None:
        """给条目打/取消归档标记，只改目标条目。"""
        path = self.path_for(kind, day)
        lines = self._read_lines(path)
        entry = self._find_entry(kind, lines, line_no)
        self._replace_entry(kind, lines, entry, archived=archived)
        self._atomic_write(path, lines)

    def search(self, kind: str, query: str) -> list[tuple[date, Entry]]:
        """跨日期、跨文件的全量关键词检索；空查询返回全部。"""
        needle = query.strip().lower()
        if not needle:
            return self.all_entries(kind)
        matched = []
        for day, entry in self.all_entries(kind):
            haystack = f"{entry.title} {entry.time or ''} {entry.text}".lower()
            if needle in haystack:
                matched.append((day, entry))
        return matched

    # ---------- 写 ----------

    def add(
        self,
        kind: str,
        day: date,
        text: str,
        when: str | None = None,
        image: str | None = None,
        archived: bool = False,
        title: str | None = None,
        done: bool = False,
    ) -> Entry:
        if kind == KIND_INSPIRATION:
            text = self._normalize_content(text)
            when = None
            title = self._normalize_title(title)
        else:
            text = self._normalize_text(text)
            when = self._normalize_time(when)
            title = ""
            done = bool(done)
        if not text:
            raise ValueError("条目内容不能为空")

        path = self.path_for(kind, day)
        if path.exists():
            lines = self._read_lines(path)
            while lines and lines[-1] == "":
                lines.pop()
        else:
            suffix = "schedules" if kind == KIND_SCHEDULE else "inspirations"
            lines = [f"## {day.isoformat()}-{suffix}", "---"]

        if kind == KIND_SCHEDULE:
            entry = Entry(
                len(lines),
                text,
                when,
                bracket=False,
                image=image,
                archived=archived,
                done=done,
            )
            lines.append(entry.to_line())
        else:
            if self._has_payload(lines):
                lines.append("---")
            entry = Entry(
                len(lines),
                text,
                None,
                image=image,
                archived=archived,
                title=title or DEFAULT_INSPIRATION_TITLE,
            )
            lines.extend(entry.to_block())
        self._atomic_write(path, lines)
        return entry

    def update(
        self,
        kind: str,
        day: date,
        line_no: int,
        text: str,
        when: str | None = None,
        image: str | None | object = KEEP_IMAGE,
        archived: bool | object = KEEP_ARCHIVED,
        title: str | object = KEEP_TITLE,
        done: bool | object = KEEP_DONE,
    ) -> None:
        if kind == KIND_INSPIRATION:
            text = self._normalize_content(text)
            when = None
        else:
            text = self._normalize_text(text)
            when = self._normalize_time(when)
        if not text:
            raise ValueError("条目内容不能为空")

        path = self.path_for(kind, day)
        lines = self._read_lines(path)
        old = self._find_entry(kind, lines, line_no)
        new_title = (
            old.title
            if title is KEEP_TITLE
            else self._normalize_title(title if isinstance(title, str) else None)
        )
        new_image = old.image if image is KEEP_IMAGE else image
        if new_image is KEEP_IMAGE:
            new_image = None
        new_archived = bool(old.archived) if archived is KEEP_ARCHIVED else bool(archived)
        new_done = bool(old.done) if done is KEEP_DONE else bool(done)
        new = Entry(
            old.line_no,
            text,
            when,
            bracket=old.bracket,
            image=new_image,
            archived=new_archived,
            title=new_title if kind == KIND_INSPIRATION else "",
            done=new_done,
            end_line=None,
        )
        self._replace_entry(kind, lines, old, replacement=new)
        self._atomic_write(path, lines)

    def delete(self, kind: str, day: date, line_no: int) -> None:
        path = self.path_for(kind, day)
        lines = self._read_lines(path)
        old = self._find_entry(kind, lines, line_no)
        del lines[old.line_no : old.last_line + 1]
        self._atomic_write(path, lines)

    def attach_image(self, day: date, line_no: int, source: str | Path) -> str:
        """把外部图片复制进 inspirations/images/，并挂到指定条目上。"""
        source_path = Path(source)
        if not source_path.is_file():
            raise FileNotFoundError(source_path)
        suffix = source_path.suffix.lower()
        if suffix not in _IMAGE_EXTS:
            raise ValueError(f"不支持的图片格式：{suffix}")

        path = self.path_for(KIND_INSPIRATION, day)
        lines = self._read_lines(path)
        old = self._find_entry(KIND_INSPIRATION, lines, line_no)

        name = (
            f"{day.isoformat()}-{datetime.now().strftime('%H%M%S')}"
            f"-{uuid.uuid4().hex[:6]}{suffix}"
        )
        target = self.images_dir() / name
        shutil.copyfile(source_path, target)
        relative = f"{_IMAGE_DIR}/{name}"
        new = Entry(
            old.line_no,
            old.text,
            None,
            image=relative,
            archived=old.archived,
            title=old.title,
            end_line=None,
        )
        self._replace_entry(KIND_INSPIRATION, lines, old, replacement=new)
        self._atomic_write(path, lines)
        return relative

    # ---------- 底层 ----------

    @staticmethod
    def _normalize_text(text: str) -> str:
        """日程是单行：文本框里的换行折叠成空格。"""
        return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ").strip()

    @staticmethod
    def _normalize_content(text: str) -> str:
        """灵感 content 保留换行与行尾空格，只统一换行符并去掉首尾空行。"""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        lines = text.split("\n")
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        return "\n".join(lines)

    @staticmethod
    def _normalize_title(title: str | None) -> str:
        if title is None:
            return DEFAULT_INSPIRATION_TITLE
        title = title.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ").strip()
        return title or DEFAULT_INSPIRATION_TITLE

    @staticmethod
    def _has_payload(lines: list[str]) -> bool:
        return any(
            line.strip() and not line.startswith("##") and line.strip() != "---"
            for line in lines
        )

    @staticmethod
    def _replace_entry(
        kind: str,
        lines: list[str],
        old: Entry,
        *,
        archived: bool | object = KEEP_ARCHIVED,
        replacement: Entry | None = None,
    ) -> None:
        if replacement is None:
            replacement = Entry(
                old.line_no,
                old.text,
                old.time,
                bracket=old.bracket,
                image=old.image,
                archived=bool(old.archived) if archived is KEEP_ARCHIVED else bool(archived),
                title=old.title,
                done=old.done,
                end_line=None,
            )
        if kind == KIND_SCHEDULE:
            lines[old.line_no] = replacement.to_line()
        else:
            lines[old.line_no : old.last_line + 1] = replacement.to_block()

    @staticmethod
    def _normalize_time(when: str | None) -> str | None:
        if when is None:
            return None
        when = when.strip() or None
        if when is not None and not is_valid_time(when):
            raise ValueError(f"时间格式应为 HH:MM：{when!r}")
        return when

    @staticmethod
    def _check_kind(kind: str) -> None:
        if kind not in KINDS:
            raise ValueError(f"未知类型：{kind!r}，只允许 {KINDS}")

    @staticmethod
    def _check_day(day: date) -> None:
        if not isinstance(day, date):
            raise TypeError(f"day 必须是 datetime.date，收到 {type(day)!r}")

    @staticmethod
    def _read_lines(path: Path) -> list[str]:
        return path.read_text(encoding="utf-8").splitlines()

    @staticmethod
    def _atomic_write(path: Path, lines: list[str]) -> None:
        """写临时文件后 os.replace，保留末尾单个换行。"""
        path.parent.mkdir(parents=True, exist_ok=True)
        content = "\n".join(lines).rstrip("\n") + "\n"
        fd, temp_name = tempfile.mkstemp(
            dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
