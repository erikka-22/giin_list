"""候補のデータ構造と保存."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

# 原本として読める形式（優先順）
READABLE_FORMATS = ("csv", "xlsx", "xls", "linkdata")
FILE_EXTENSIONS = {"csv": "csv", "xlsx": "xlsx", "xlsm": "xlsx", "xls": "xls", "txt": "linkdata", "pdf": "pdf"}

STATUS_NEW = "未確認"
STATUS_APPROVED = "承認"
STATUS_REJECTED = "却下"


@dataclass
class FileLink:
    url: str
    name: str = ""
    format: str = ""  # csv / xlsx / xls / pdf / ...（小文字）

    @property
    def readable(self) -> bool:
        return self.format in READABLE_FORMATS


@dataclass
class Candidate:
    団体コード: str
    都道府県: str
    自治体: str
    アダプタ: str  # ckan / dataeye / shirasagi / html
    掲載先: str
    タイトル: str
    ページURL: str
    ファイル: list[FileLink] = field(default_factory=list)
    更新日: str = ""
    ライセンス: str = ""
    スコア: int = 0
    根拠: list[str] = field(default_factory=list)
    状態: str = STATUS_NEW
    発見日: str = ""
    メモ: str = ""

    @property
    def id(self) -> str:
        return hashlib.sha1(self.ページURL.encode()).hexdigest()[:8]

    def best_file(self) -> FileLink | None:
        for fmt in READABLE_FORMATS:
            for f in self.ファイル:
                if f.format == fmt:
                    return f
        return None

    def to_dict(self) -> dict:
        d = asdict(self)
        return {"id": self.id, **d}

    @classmethod
    def from_dict(cls, d: dict) -> Candidate:
        d = {k: v for k, v in d.items() if k != "id"}
        d["ファイル"] = [FileLink(**f) for f in d.get("ファイル", [])]
        return cls(**d)


def guess_format(url: str, hint: str = "") -> str:
    hint = hint.strip().lower()
    if hint in FILE_EXTENSIONS.values() or hint in FILE_EXTENSIONS:
        return FILE_EXTENSIONS.get(hint, hint)
    ext = urlsplit(url).path.rsplit(".", 1)[-1].lower() if "." in urlsplit(url).path else ""
    return FILE_EXTENSIONS.get(ext, ext or hint)


class CandidateStore:
    """data/candidates/{団体コード}.json の読み書き."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def path(self, code: str) -> Path:
        return self.directory / f"{code}.json"

    def load(self, code: str) -> list[Candidate]:
        p = self.path(code)
        if not p.exists():
            return []
        return [Candidate.from_dict(d) for d in json.loads(p.read_text(encoding="utf-8"))["候補"]]

    def load_all(self) -> list[Candidate]:
        result: list[Candidate] = []
        for p in sorted(self.directory.glob("*.json")):
            result.extend(self.load(p.stem))
        return result

    def save(self, code: str, candidates: list[Candidate]) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        candidates = sorted(candidates, key=lambda c: (-c.スコア, c.ページURL))
        body = {"団体コード": code, "候補": [c.to_dict() for c in candidates]}
        self.path(code).write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def merge(
        self, found: list[Candidate], searched: set[str] | None = None, codes: set[str] | None = None
    ) -> tuple[int, int]:
        """新しい発見結果を保存済みの候補に統合する。人の判断（状態・メモ）は保持する.

        searched: 今回検索した掲載先。そこで見つからなくなった「未確認」の候補は消す
        （採点基準の変更や掲載終了で候補でなくなったもの）。承認・却下済みは残す。
        codes: 消す対象をこの団体コードに限る（自前サイト巡回は1自治体ずつのため）
        戻り値: (新規件数, 更新件数)
        """
        by_code: dict[str, list[Candidate]] = {}
        for c in found:
            by_code.setdefault(c.団体コード, []).append(c)
        if searched:
            found_ids = {c.id for c in found}
            for p in self.directory.glob("*.json"):
                if codes is not None and p.stem not in codes:
                    continue
                kept = [
                    c for c in self.load(p.stem)
                    if c.状態 != STATUS_NEW or c.掲載先 not in searched or c.id in found_ids
                ]
                if kept:
                    self.save(p.stem, kept)
                else:
                    p.unlink()
        new = updated = 0
        for code, items in by_code.items():
            existing = {c.id: c for c in self.load(code)}
            for c in items:
                old = existing.get(c.id)
                if old:
                    c.状態, c.メモ, c.発見日 = old.状態, old.メモ, old.発見日 or c.発見日
                    updated += 1
                else:
                    new += 1
                existing[c.id] = c
            self.save(code, list(existing.values()))
        return new, updated

    def find(self, candidate_id: str) -> Candidate | None:
        matches = [c for c in self.load_all() if c.id.startswith(candidate_id)]
        if len(matches) > 1:
            raise ValueError(f"id が複数の候補に一致します: {candidate_id}")
        return matches[0] if matches else None

    def update(self, candidate: Candidate) -> None:
        items = [c for c in self.load(candidate.団体コード) if c.id != candidate.id]
        self.save(candidate.団体コード, [*items, candidate])
