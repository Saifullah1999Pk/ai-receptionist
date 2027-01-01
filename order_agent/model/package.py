"""A business folder's header (spec 023): the part of ``vertical.yaml`` every business has.

``id``, ``kind``, ``job`` (which job runs its calls; ``talk_to_order`` when not given, so the pizza shop's file is
unchanged) and ``capabilities``. The other fields name the job's own files, and the job's loader reads them:
``model/vertical.py`` for talk-to-order, ``model/practice.py`` for the front desk. Which jobs and capabilities exist
is the jobs' business; here they only have to be named.

``read_model`` reads one YAML file into a strict model; a mistake raises the caller's error with the folder, the file
and the field named.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

PACKAGE_FILE = "vertical.yaml"
DEFAULT_JOB = "talk_to_order"
_SHOP_ID = re.compile(r"^[a-z0-9_]+$")


class PackageError(ValueError):
    """A business folder that cannot be used, and why."""


class PackageHeader(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    id: str
    kind: str = Field(min_length=1)
    job: str = Field(default=DEFAULT_JOB, min_length=1)
    capabilities: tuple[str, ...] = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        if not _SHOP_ID.match(value):
            raise ValueError(f"id {value!r} must be lowercase letters, digits and underscores")
        return value


def explain(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors():
        where = ".".join(str(p) for p in error["loc"])
        message = error["msg"].removeprefix("Value error, ")
        if error["type"] == "extra_forbidden":
            message = "not a known field"
        parts.append(f"{where}: {message}" if where else message)
    return "; ".join(parts)


def read_model(folder: Path, name: str, model: type[BaseModel], error: type[ValueError] = PackageError) -> Any:
    path = folder / name
    where = f"{folder.name}/{name}"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise error(f"{where}: the file does not exist") from None
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:  # a file saved as ANSI or UTF-16 is not UTF-8
        raise error(f"{where}: cannot be read ({exc})") from None
    if not isinstance(data, dict):
        raise error(f"{where}: must hold fields, not {type(data).__name__}")
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise error(f"{where}: {explain(exc)}") from None


def read_header(folder: Path) -> PackageHeader:
    return read_model(Path(folder), PACKAGE_FILE, PackageHeader)


def package_folders(root: Path) -> list[Path]:
    """Every folder under ``root`` with a ``vertical.yaml``, in name order."""
    return [path.parent for path in sorted(Path(root).glob(f"*/{PACKAGE_FILE}"))]
