"""数据层：双路径 Markdown 存储。

目录结构（与 references/data-format.md 一致）::

    <data_root>/schedules/YYYY-MM-DD.md
    <data_root>/inspirations/YYYY-MM-DD.md
    <data_root>/inspirations/images/<附件图片>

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

_SUBDIRS = {KIND_SCHEDULE: "schedules", KIND_INSPIRATION: "inspirations"}
_IMAGE_DIR = "images"
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}

# 解析顺序：带方括号的灵感 → 裸时间 → 兜底（见 data-format.md 第 2 节）
_RE_BRACKET = re.compile(r"^-\s+\[(\d{1,2}:\d{2})\]\s+(.+?)\s*$")
_RE_BARE_TIME = re.compile(r"^-\s+(\d{1,2}:\d{2})\s+(.+?)\s*$")
_RE_PLAIN = re.compile(r"^-\s+(.+?)\s*$")
_RE_TIME = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")
_RE_IMAGE = re.compile(r"\s*!\[[^\]]*\]\(([^)]+)\)\s*$")
_RE_LEGACY_BRACKET = re.compile(r"^\[(\d{1,2}:\d{2})\]\s+(.+)$")

# update() 的默认值：保留原图片，不因改文字而丢图
KEEP_IMAGE = object()
# update() 的默认值：保留原归档状态
KEEP_ARCHIVED = object()


def is_valid_time(value: str) -> bool:
    return bool(_RE_TIME.fullmatch(value.strip()))


def _split_image(text: str) -> tuple[str, str | None]:
    match = _RE_IMAGE.search(text)
    if not match:
        return text.strip(), None
    return text[: match.start()].strip(), match.group(1).strip()


@dataclass(frozen=True)
class Entry:
    """文件中的一条记录。line_no 是文件内 0 基行号。"""

    line_no: int
    text: str
    time: str | None = None
    bracket: bool = False
    image: str | None = None
    archived: bool = False

    def to_line(self) -> str:
        if not self.time:
            body = self.text
        elif self.bracket:
            body = f"[{self.time}] {self.text}"
        else:
            body = f"{self.time} {self.text}"
        if self.archived:
            body = f"[归档] {body}"
        line = f"- {body}"
        if self.image:
            line += f" ![]({self.image})"
        return line


def parse_entry(line: str, line_no: int) -> Entry | None:
    """把一行文本解析成 Entry；不是条目（标题/空行/注释）返回 None。"""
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


def _parse_for_kind(kind: str, line: str, line_no: int) -> Entry | None:
    """灵感不再有“时间”语义：整行都是正文，旧版 [HH:MM] 前缀读取时剥掉。"""
    if kind == KIND_INSPIRATION:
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
            line_no, text, None, bracket=False, image=image, archived=archived
        )
    return parse_entry(line, line_no)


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
        entries: list[Entry] = []
        for line_no, line in enumerate(self._read_lines(path)):
            entry = _parse_for_kind(kind, line, line_no)
            if entry is not None:
                entries.append(entry)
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

    def set_archived(
        self, kind: str, day: date, line_no: int, archived: bool
    ) -> None:
        """给条目打/取消归档标记，只改目标行。"""
        path = self.path_for(kind, day)
        lines = self._read_lines(path)
        if not 0 <= line_no < len(lines):
            raise IndexError(f"行号越界：{line_no}")
        entry = _parse_for_kind(kind, lines[line_no], line_no)
        if entry is None:
            raise ValueError("目标行不是条目")
        lines[line_no] = Entry(
            entry.line_no,
            entry.text,
            entry.time,
            bracket=entry.bracket,
            image=entry.image,
            archived=archived,
        ).to_line()
        self._atomic_write(path, lines)

    def search(self, kind: str, query: str) -> list[tuple[date, Entry]]:
        """跨日期、跨文件的全量关键词检索；空查询返回全部。"""
        needle = query.strip().lower()
        if not needle:
            return self.all_entries(kind)
        matched = []
        for day, entry in self.all_entries(kind):
            haystack = f"{entry.time or ''} {entry.text}".lower()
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
    ) -> Entry:
        text = self._normalize_text(text)
        if not text:
            raise ValueError("条目内容不能为空")
        if kind == KIND_INSPIRATION:
            when = None  # 灵感没有时间语义
        else:
            when = self._normalize_time(when)

        path = self.path_for(kind, day)
        if path.exists():
            lines = self._read_lines(path)
            while lines and lines[-1] == "":
                lines.pop()
        else:
            # 文件不存在：按 ## YYYY-MM-DD + 空行 的模板创建
            lines = [f"## {day.isoformat()}", ""]
        entry = Entry(
            len(lines), text, when, bracket=False, image=image, archived=archived
        )
        lines.append(entry.to_line())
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
    ) -> None:
        text = self._normalize_text(text)
        if not text:
            raise ValueError("条目内容不能为空")
        if kind == KIND_INSPIRATION:
            when = None
        else:
            when = self._normalize_time(when)

        path = self.path_for(kind, day)
        lines = self._read_lines(path)
        if not 0 <= line_no < len(lines):
            raise IndexError(f"行号越界：{line_no}")
        old = _parse_for_kind(kind, lines[line_no], line_no)
        bracket = old.bracket if old is not None else False
        new_image = old.image if (image is KEEP_IMAGE and old) else image
        if new_image is KEEP_IMAGE:
            new_image = None
        if archived is KEEP_ARCHIVED:
            new_archived = bool(old.archived) if old is not None else False
        else:
            new_archived = bool(archived)
        lines[line_no] = Entry(
            line_no,
            text,
            when,
            bracket=bracket,
            image=new_image,
            archived=new_archived,
        ).to_line()
        self._atomic_write(path, lines)

    def delete(self, kind: str, day: date, line_no: int) -> None:
        path = self.path_for(kind, day)
        lines = self._read_lines(path)
        if not 0 <= line_no < len(lines):
            raise IndexError(f"行号越界：{line_no}")
        del lines[line_no]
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
        if not 0 <= line_no < len(lines):
            raise IndexError(f"行号越界：{line_no}")
        entry = _parse_for_kind(KIND_INSPIRATION, lines[line_no], line_no)
        if entry is None:
            raise ValueError("目标行不是灵感条目")

        name = (
            f"{day.isoformat()}-{datetime.now().strftime('%H%M%S')}"
            f"-{uuid.uuid4().hex[:6]}{suffix}"
        )
        target = self.images_dir() / name
        shutil.copyfile(source_path, target)
        relative = f"{_IMAGE_DIR}/{name}"
        lines[line_no] = Entry(
            entry.line_no,
            entry.text,
            entry.time,
            bracket=entry.bracket,
            image=relative,
        ).to_line()
        self._atomic_write(path, lines)
        return relative

    # ---------- 底层 ----------

    @staticmethod
    def _normalize_text(text: str) -> str:
        """一条记录在 markdown 里只占一行，文本框里的换行折叠成空格。"""
        return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ").strip()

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
