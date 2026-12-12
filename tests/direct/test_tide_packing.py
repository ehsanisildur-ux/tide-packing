import json
import re

import pytest


STATION = "8443970"
DAY = "2024-03-01"
SOURCE = ("https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?begin_date=20240301&end_date=20240301"
          "&station=8443970&product=water_level&datum=MLLW&time_zone=gmt&units=metric&format=json&application=TidePacking")


@pytest.fixture
def contract(direct_deploy):
    return direct_deploy("contracts/tide_packing.py", sdk_version="v0.2.16")


def supply(vm, edit=None):
    rows = [{"t": f"{DAY} {i // 10:02d}:{i % 10 * 6:02d}", "v": "-0.500" if i < 5 else "0.100",
             "q": "v", "f": "0,0,0,0"} for i in range(240)]
    data = {"metadata": {"id": STATION}, "data": rows}
    if edit:
        edit(data)
    vm.clear_mocks()
    vm.mock_web(re.escape(SOURCE), {"status": 200, "body": json.dumps(data).encode()})


def test_signed_frontier_gap_and_reusable_witnesses(direct_vm, contract, direct_bob):
    supply(direct_vm)
    with direct_vm.prank(direct_bob):
        audit = contract.publish(STATION, DAY, 2, 1)
    assert direct_vm.run_validator() is True
    assert audit["levels_mm"] == [-500, -500] + [100] * 78
    key = audit["id"]
    assert contract.schedule(key, 1) == {"ceiling_mm": -500, "capacity_below": 0, "earliest": [0], "latest": [3]}
    assert contract.schedule(key, 3) == {"ceiling_mm": 100, "capacity_below": 2, "earliest": [0, 3, 6], "latest": [232, 235, 238]}
    assert contract.schedule(key, 81) is None
    assert contract.get_audit(key) == audit
    direct_vm.clear_mocks()
    assert contract.publish(STATION, DAY, 2, 1) == audit


def test_validator_rejects_nonminimal_and_infeasible_results(direct_vm, contract):
    supply(direct_vm)
    audit = contract.publish(STATION, DAY, 2, 1)
    for level in (-501, -499):
        forged = {**audit, "levels_mm": [level] + audit["levels_mm"][1:]}
        assert direct_vm.run_validator(leader_result=json.dumps(forged)) is False
    assert direct_vm.run_validator(leader_result=json.dumps({**audit, "levels_mm": audit["levels_mm"][:-1]})) is False


def test_validator_reacquires_material_readings(direct_vm, contract):
    supply(direct_vm)
    audit = contract.publish(STATION, DAY, 2, 1)
    forged = {**audit, "samples_mm": [-500.0] + audit["samples_mm"][1:]}
    assert direct_vm.run_validator(leader_result=json.dumps(forged)) is False
    supply(direct_vm, lambda data: data["data"][0].update(v="-0.5"))
    assert direct_vm.run_validator() is True
    supply(direct_vm, lambda data: data["data"][10].update(v="0.099"))
    assert direct_vm.run_validator() is False


@pytest.mark.parametrize("edit", [
    lambda data: data["metadata"].update(id="0000000"),
    lambda data: data["data"][0].update(q="p"),
    lambda data: data["data"][0].update(f="0,0,0,1"),
    lambda data: data["data"][1].update(t=data["data"][0]["t"]),
    lambda data: data["data"].pop(),
])
def test_invalid_day_cannot_be_published(direct_vm, contract, edit):
    supply(direct_vm, edit)
    with direct_vm.expect_revert("Expected a complete, unflagged verified NOAA day"):
        contract.publish(STATION, DAY, 2, 1)
    assert contract.get_audit(f"{STATION}:{DAY}:2:1") is None
