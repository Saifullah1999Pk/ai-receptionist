"""Spec 021: the shops folder. The registry offers its shops beside the samples, and one that fails never stops the others
(FR-001, FR-008)."""

import shutil
from pathlib import Path

import pytest

from order_agent.jobs.registry import TALK_TO_ORDER, JobRegistry

ROOT = Path(__file__).resolve().parent.parent


def copy_sample(shops: Path, shop_id: str, name: str = "Corner Cafe") -> Path:
    """A shop in ``shops`` made from the pizza sample, under another id and name."""
    folder = shops / shop_id
    shutil.copytree(ROOT / "verticals" / "pizza", folder)
    for file in ("vertical.yaml", "menu.yaml"):
        path = folder / file
        text = path.read_text(encoding="utf-8").replace("demo_pizza", shop_id).replace("Demo Pizza", name)
        path.write_text(text, encoding="utf-8")
    return folder


def _choices(registry: JobRegistry) -> list[str]:
    return [c["id"] for c in registry.descriptor(TALK_TO_ORDER).page_data()["choices"]]


def test_the_shops_folder_is_offered_beside_the_samples(tmp_path):
    copy_sample(tmp_path, "corner_cafe")
    registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=tmp_path)
    assert _choices(registry) == ["corner_cafe", "demo_pizza"]
    assert registry.talk_to_order_shop("corner_cafe").catalogue.name == "Corner Cafe"
    registry.check()  # a good shop passes the start check


def test_a_missing_shops_folder_is_no_shops(tmp_path):
    registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=tmp_path / "none")
    assert _choices(registry) == ["demo_pizza"] and registry.shop_problems() == {}


def test_a_broken_shop_is_skipped_and_named_the_others_work(tmp_path):
    copy_sample(tmp_path, "corner_cafe")
    broken = copy_sample(tmp_path, "broken_shop")
    (broken / "menu.yaml").write_text("id: broken_shop\nname: Broken\nsections: nonsense\n", encoding="utf-8")
    registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=tmp_path)
    assert _choices(registry) == ["corner_cafe", "demo_pizza"]
    registry.check()  # the agent still starts
    problems = registry.shop_problems()
    assert list(problems) == ["broken_shop"] and "menu.yaml" in problems["broken_shop"]
    with pytest.raises(ValueError, match="unknown shop"):
        registry.talk_to_order_shop("broken_shop")


def test_a_shop_whose_id_is_taken_is_skipped(tmp_path):
    copy_sample(tmp_path, "demo_pizza")  # the sample's own id
    registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=tmp_path)
    assert _choices(registry) == ["demo_pizza"]
    assert registry.talk_to_order_shop("demo_pizza").folder == ROOT / "verticals" / "pizza"
    assert "already" in registry.shop_problems()["demo_pizza"]


def test_a_broken_sample_still_stops_the_start(tmp_path):
    samples = tmp_path / "verticals"
    copy_sample(samples, "bad")
    (samples / "bad" / "menu.yaml").write_text("id: bad\n", encoding="utf-8")
    with pytest.raises(ValueError):
        JobRegistry(ROOT / "restaurants", samples, shops_dir=tmp_path / "shops").check()


def test_the_shops_folder_defaults_to_the_setting(tmp_path, monkeypatch):
    copy_sample(tmp_path, "corner_cafe")
    monkeypatch.setenv("ORDER_AGENT_SHOPS_DIR", str(tmp_path))
    assert "corner_cafe" in _choices(JobRegistry(ROOT / "restaurants", ROOT / "verticals"))
