"""
exam_config.py

Save and load the full GUI configuration (BuildConfig + output folder) to/from JSON
so that an exam can be easily re-run or reshuffled without re-entering all settings,
and optionally the built exam itself, so it can be reprinted exactly.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from exam_builder import FONT_SIZES, BuildConfig, PoolConfig
from renderer import safe_name
from models import Answer, Dropdown, ExamVersion, MatchLeft, MatchRight, OrderItem, Question

_SCHEMA_VERSION = 1


def _stored(path, base: Path) -> str | None:
    """A path as the config keeps it: relative to the config's own folder
    when it is inside it (a source in 0-source/), so the exam folder can be
    moved or copied and still build; absolute otherwise (a shared bank)."""
    if path is None:
        return None
    p = Path(path)
    try:
        return p.resolve().relative_to(base.resolve()).as_posix() if p.is_absolute() else str(p)
    except ValueError:
        return str(p)


def _restored(text, base: Path) -> Path | None:
    """The reverse of _stored: a relative path is the config's folder's."""
    if not text:
        return None
    p = Path(text)
    return p if p.is_absolute() else base / p


def save_config(config: BuildConfig, output_folder: Path, dest: Path,
                versions: list[ExamVersion] | None = None) -> None:
    """Serialize config + output_folder to a JSON file at dest.

    With versions, the file also records the exam exactly as printed: every
    question's full text, in order, with its answers in order. The content is
    stored rather than a random seed because a seed only reproduces an exam
    until a bank file is edited. load_versions reads it back.
    """
    base = dest.parent
    pools_data = [
        {
            "filepath": _stored(p.filepath, base),
            "count": p.count,
            "points": p.points,
        }
        for p in config.pools
    ]
    data = {
        "schema_version": _SCHEMA_VERSION,
        "title": config.title,
        "course": config.course,
        "num_versions": config.num_versions,
        "shuffle_questions": config.shuffle_questions,
        "shuffle_answers": config.shuffle_answers,
        "same_questions": config.same_questions,
        "version_question": config.version_question,
        "version_question_position": config.version_question_position,
        "default_points": config.default_points,
        "font_size": config.font_size,
        "source_mode": "pools" if config.pools else "exact",
        "exact_file": _stored(config.exact_file, base),
        "pools": pools_data,
        "output_folder": str(output_folder),
    }
    if versions:
        data["versions"] = [_version_to_dict(v, base) for v in versions]
    dest.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_config(path: Path) -> tuple[BuildConfig, Path]:
    """Load a previously saved config file. Returns (BuildConfig, output_folder)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    base = path.parent

    pools = [
        PoolConfig(
            filepath=_restored(p["filepath"], base),
            count=p["count"],
            points=p.get("points"),
        )
        for p in data.get("pools", [])
    ]

    exact_file = _restored(data.get("exact_file"), base)

    # A config saved before the font size setting existed has no font_size key.
    font_size = data.get("font_size", "medium")
    if font_size not in FONT_SIZES:
        font_size = "medium"

    config = BuildConfig(
        title=data.get("title", ""),
        course=data.get("course", ""),
        num_versions=data.get("num_versions", 1),
        shuffle_questions=data.get("shuffle_questions", False),
        shuffle_answers=data.get("shuffle_answers", False),
        exact_file=exact_file,
        pools=pools,
        version_question=data.get("version_question", False),
        version_question_position=data.get("version_question_position", "last"),
        default_points=data.get("default_points", 1.0),
        same_questions=data.get("same_questions", False),
        font_size=font_size,
    )

    # A config a build wrote sits in <output folder>/<title>/, so where it is
    # now says where the exam is now, even if the folder was moved since.
    # The saved folder is kept for a config saved anywhere else.
    output_folder = Path(data.get("output_folder", ""))
    stem = safe_name(config.title.strip())
    if path.name == f"{stem}.exam.json" and path.parent.name == stem:
        output_folder = path.resolve().parent.parent
    # A source in the exam's own 0-source/ decides the exam folder; the
    # output folder is then just the folder holding it
    if exact_file is not None and exact_file.parent.name == "0-source" \
            and exact_file.parent.parent.resolve() == path.parent.resolve():
        output_folder = path.resolve().parent.parent
    return config, output_folder


def load_versions(path: Path) -> list[ExamVersion]:
    """The exam recorded by save_config, or [] if the file holds settings only."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return [_version_from_dict(v, path.parent) for v in data.get("versions", [])]


def _version_to_dict(version: ExamVersion, base: Path) -> dict:
    questions = []
    for q in version.questions:
        q_data = asdict(q)
        q_data["source_folder"] = _stored(q.source_folder, base)
        questions.append(q_data)
    return {
        "title": version.title,
        "course": version.course,
        "version_num": version.version_num,
        "source_folder": _stored(version.source_folder, base),
        "questions": questions,
    }


def _version_from_dict(data: dict, base: Path) -> ExamVersion:
    return ExamVersion(
        title=data["title"],
        course=data["course"],
        version_num=data["version_num"],
        questions=[_question_from_dict(q, base) for q in data["questions"]],
        source_folder=_restored(data["source_folder"], base) or Path('.'),
    )


def _question_from_dict(data: dict, base: Path) -> Question:
    return Question(
        q_type=data["q_type"],
        text=data["text"],
        answers=[Answer(**a) for a in data["answers"]],
        dropdowns=[Dropdown(name=d["name"], answers=[Answer(**a) for a in d["answers"]])
                   for d in data["dropdowns"]],
        order_items=[OrderItem(**item) for item in data["order_items"]],
        order_top_label=data["order_top_label"],
        order_bottom_label=data["order_bottom_label"],
        match_lefts=[MatchLeft(**left) for left in data["match_lefts"]],
        match_rights=[MatchRight(**right) for right in data["match_rights"]],
        image_paths=data["image_paths"],
        points=data["points"],
        source_text=data["source_text"],
        source_folder=_restored(data["source_folder"], base),
        # An exam saved before questions recorded their place in the bank has none
        source_id=data.get("source_id", ""),
    )
