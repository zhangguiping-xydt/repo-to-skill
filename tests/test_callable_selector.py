from __future__ import annotations

import pytest

from repo_to_skill.skillgen.callable_selector import select_callable_interfaces


def _interface(
    slug: str,
    *,
    route: str,
    handler: str,
    business: str = "",
    request_fields: list[str] | None = None,
    response_fields: list[str] | None = None,
) -> dict:
    return {
        "slug": slug,
        "stack": "java",
        "framework": "spring",
        "http_method": "POST",
        "route": route,
        "handler_symbol": handler,
        "handler_path": "src/main/java/example/Controller.java",
        "business_method": business,
        "endpoint_env": slug.replace("-", "_").upper() + "_ENDPOINT",
        "token_env": slug.replace("-", "_").upper() + "_TOKEN",
        "side_effects": "unknown",
        "request": {
            "model_name": handler.rsplit(".", 1)[-1] + "Request",
            "fields": [
                {"name": field, "type": "string", "required": False}
                for field in (request_fields or [])
            ],
        },
        "response": {
            "model_name": handler.rsplit(".", 1)[-1] + "Response",
            "fields": [
                {"name": field, "type": "string", "required": False}
                for field in (response_fields or [])
            ],
        },
    }


def test_select_callable_interfaces_ranks_need_matches_with_reasons() -> None:
    interfaces = [
        _interface(
            "calculate-work-load",
            route="/api/work/calculate",
            handler="WorkController.calculateWorkload",
            business="KQWorkDateBL.CalculateTimeLength",
            request_fields=["employeeInfo", "applyStartDateTime", "applyEndDateTime"],
            response_fields=["timeLengthUnitDay", "timeLengthUnitHour"],
        ),
        _interface(
            "query-dictionary",
            route="/api/dictionary/list",
            handler="DictionaryController.list",
            request_fields=["dicId", "langId"],
            response_fields=["items"],
        ),
    ]

    selection = select_callable_interfaces(
        interfaces,
        "calculate employee workload time length",
        max_interfaces=1,
    )

    assert selection.need_summary == "calculate employee workload time length"
    assert selection.selection_source == "deterministic"
    assert [item.interface["slug"] for item in selection.items] == ["calculate-work-load"]
    assert selection.items[0].score > 0
    assert any("slug" in reason or "handler" in reason or "field" in reason for reason in selection.items[0].reasons)


def test_select_callable_interfaces_honors_agent_slug_order() -> None:
    interfaces = [
        _interface("a-first", route="/a", handler="A.first"),
        _interface("b-second", route="/b", handler="B.second"),
        _interface("c-third", route="/c", handler="C.third"),
    ]

    selection = select_callable_interfaces(
        interfaces,
        "agent selected order",
        selected_slugs=["c-third", "a-first", "c-third"],
        max_interfaces=5,
        selection_source="agentic",
    )

    assert selection.selection_source == "agentic"
    assert [item.interface["slug"] for item in selection.items] == ["c-third", "a-first"]
    assert selection.items[0].score == pytest.approx(1.0)
    assert "selected by agent slug" in selection.items[0].reasons


def test_select_callable_interfaces_rejects_unknown_slug() -> None:
    with pytest.raises(ValueError, match="unknown callable interface slug: missing"):
        select_callable_interfaces(
            [_interface("known", route="/known", handler="Known.call")],
            "need",
            selected_slugs=["missing"],
        )


def test_select_callable_interfaces_caps_results() -> None:
    interfaces = [
        _interface("employee-entry", route="/employee/entry", handler="Employee.entry"),
        _interface("employee-transfer", route="/employee/transfer", handler="Employee.transfer"),
        _interface("employee-status", route="/employee/status", handler="Employee.status"),
    ]

    selection = select_callable_interfaces(interfaces, "employee", max_interfaces=2)

    assert len(selection.items) == 2
    assert all(item.score > 0 for item in selection.items)


def test_select_callable_interfaces_ignores_common_stopwords() -> None:
    interfaces = [
        _interface("job-transfer", route="/job/transfer", handler="Job.transfer"),
        _interface("post-type-and-seq", route="/post/type/and/seq", handler="PostTypeAndSeq.get"),
    ]

    selection = select_callable_interfaces(interfaces, "job and transfer", max_interfaces=2)

    assert [item.interface["slug"] for item in selection.items] == ["job-transfer"]
    assert all("matched: and" not in reason for item in selection.items for reason in item.reasons)


def test_select_callable_interfaces_supports_chinese_business_need() -> None:
    interfaces = [
        _interface(
            "calculate-work-load",
            route="/api/work/calculate",
            handler="WorkController.calculateWorkload",
            business="KQWorkDateBL.CalculateTimeLength",
            request_fields=["employeeInfo", "applyStartDateTime", "applyEndDateTime"],
            response_fields=["timeLengthUnitDay", "timeLengthUnitHour"],
        ),
        _interface(
            "query-dictionary",
            route="/api/dictionary/list",
            handler="DictionaryController.list",
            request_fields=["dicId", "langId"],
            response_fields=["items"],
        ),
    ]

    selection = select_callable_interfaces(
        interfaces,
        "根据加班时长查询调休天数",
        max_interfaces=1,
    )

    assert [item.interface["slug"] for item in selection.items] == ["calculate-work-load"]
    assert selection.items[0].score > 0
    assert any("matched" in reason for reason in selection.items[0].reasons)


@pytest.mark.parametrize(
    "need",
    [
        "calculate employee pension",
        "query employee",
        "calculate",
        "api controller request response",
        "spring java unknown",
        "string",
        "discount code",
    ],
)
def test_supporting_matches_do_not_establish_intent(need: str) -> None:
    interface = _interface(
        "calculate-invoice",
        route="/api/invoice/calculate",
        handler="InvoiceController.calculate",
        request_fields=["employeeInfo", "discountCode"],
        response_fields=["total"],
    )

    selection = select_callable_interfaces([interface], need)

    assert not selection.items
    assert [item.interface for item in selection.weak_candidates] == [interface]
    assert selection.weak_candidates[0].reasons


@pytest.mark.parametrize(
    "need",
    ["Calculate employee salary", "查询员工工资", "Look up employee salary", "员工工资", "employee salary"],
)
def test_real_business_match_beats_repeated_weak_hits_before_limit(need: str) -> None:
    weak = _interface(
        "employee-calculate",
        route="/api/employee/calculate",
        handler="EmployeeController.calculate",
        request_fields=["employeeId", "salaryBand"],
    )
    strong = _interface("payroll", route="/payroll", handler="Payroll.run", business="Pay.salary")

    selection = select_callable_interfaces([weak, strong], need, max_interfaces=1)

    assert [item.interface for item in selection.items] == [strong]
    assert "business_method matched: salary" in selection.items[0].reasons
    assert [item.interface for item in selection.weak_candidates] == [weak]


@pytest.mark.parametrize("need", ["员工薪资", "employee salary", "user quota"])
def test_short_specific_need_does_not_select_a_generic_profile(need: str) -> None:
    profiles = _interface(
        "employee-profiles", route="/user/profiles", handler="EmployeeController.listProfiles"
    )

    selection = select_callable_interfaces([profiles], need)

    assert not selection.items
    assert [item.interface for item in selection.weak_candidates] == [profiles]


def test_response_names_are_evidence_but_request_fields_are_not() -> None:
    request = _interface(
        "upload", route="/upload", handler="Files.upload", request_fields=["quota"]
    )
    response = _interface("usage", route="/usage", handler="Stats.read", response_fields=["quota"])

    selection = select_callable_interfaces([request, response], "get quota")

    assert [item.interface for item in selection.items] == [response]
    assert "response_fields matched: quota" in selection.items[0].reasons
    assert [item.interface for item in selection.weak_candidates] == [request]


def test_generic_hits_cannot_outweigh_a_direct_business_name() -> None:
    direct = _interface("quota", route="/quota", handler="Limits.read")
    indirect = _interface(
        "calculate-usage",
        route="/usage/calculate",
        handler="Usage.calculate",
        request_fields=["employeeId", "quotaId"],
        response_fields=["quota"],
    )

    selection = select_callable_interfaces([indirect, direct], "Calculate employee quota")

    assert [item.interface for item in selection.items] == [direct, indirect]
    assert selection.items[0].score > selection.items[1].score


@pytest.mark.parametrize("need", ["计算工作量", "Calculate workload", "workload"])
def test_workload_does_not_match_either_half_of_a_compound_alone(need: str) -> None:
    interfaces = [
        _interface("load-profile", route="/profiles/load", handler="Profile.load"),
        _interface("work-orders", route="/work/orders", handler="WorkOrders.load"),
        _interface("work-load", route="/work-load", handler="Team.workLoad"),
    ]

    selection = select_callable_interfaces(interfaces, need)

    assert [item.interface["slug"] for item in selection.items] == ["work-load"]


@pytest.mark.parametrize(
    "need", ["Load employee benefits", "Calculate rent per day", "查询调休天数"]
)
def test_actions_and_shared_units_do_not_replace_a_missing_business_term(need: str) -> None:
    interface = _interface(
        "load-schedule",
        route="/schedule/load",
        handler="Schedule.load",
        response_fields=["days", "day"],
    )

    selection = select_callable_interfaces([interface], need)

    assert not selection.items
    assert selection.weak_candidates


def test_select_callable_interfaces_requires_need_without_agent_slugs() -> None:
    with pytest.raises(ValueError, match="need must be provided"):
        select_callable_interfaces(
            [_interface("known", route="/known", handler="Known.call")],
            "",
        )
