"""Gateway calculations compared with answers computed from ground truth."""

from decimal import Decimal

from conftest import expected_spending

CHK, SAV, CC, EUR = "sbx-acc-chk-01", "sbx-acc-sav-01", "sbx-acc-cc-01", "sbx-acc-eur-01"


def _amount(env_result, currency="USD"):
    return Decimal(next(t["amount"] for t in env_result["result"]["totals"] if t["currency"] == currency))


def test_september_spending_total_matches_ground_truth(env, source, truth):
    r = env.call("compute_spending_total", consent_id="grant_spending_sep")
    assert r["status"] == "ok" and r["level"] == 5
    assert _amount(r) == expected_spending(source, truth, {CHK, CC}, "2026-09-01", "2026-10-01")
    assert r["coverage"]["status"] == "complete"
    assert r["result"]["totals"] == [{"currency": "USD", "amount": "6227.16"}]


def test_monthly_totals_handle_refunds_and_duplicates(env, source, truth):
    for month, nxt in [("2026-07", "2026-08"), ("2026-10", "2026-11"), ("2026-11", "2026-12")]:
        r = env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=[month])
        assert _amount(r) == expected_spending(source, truth, {CHK, CC}, f"{month}-01", f"{nxt}-01"), month
    # November has the possible duplicate pizza order; it is counted and reported.
    nov = env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-11"])
    assert nov["result"]["possible_duplicate_count"] == 1
    assert nov["coverage"]["status"] == "partial"  # data runs through 11-28
    assert nov["coverage"]["pending_excluded_count"] == 5  # 4 pending + 1 hold


def test_excluding_possible_duplicates(env, source, truth):
    cid = env.add_grant(consent_id="g_dupes", task="monthly_spending_total", account_refs=[CC],
                        data_window={"from": "2026-11-01", "to_exclusive": "2026-12-01"})
    r = env.call("compute_spending_total", consent_id=cid, exclude_possible_duplicates=True)
    full = expected_spending(source, truth, {CC}, "2026-11-01", "2026-12-01")
    assert _amount(r) == full - Decimal("38.40")
    assert r["result"]["possible_duplicates_excluded"] is True


def test_currencies_are_not_mixed(env, source, truth):
    cid = env.add_grant(consent_id="g_fx", task="monthly_spending_total", account_refs=[CC, EUR],
                        data_window={"from": "2026-08-01", "to_exclusive": "2026-09-01"})
    r = env.call("compute_spending_total", consent_id=cid)
    assert _amount(r) == expected_spending(source, truth, {CC}, "2026-08-01", "2026-09-01")
    # EUR has only 2 items in August (fee + market) -> withheld, not converted.
    assert r["result"]["suppressed_currencies"] == ["EUR"]


def test_group_spending_sums_to_total_and_names_sensitive_categories(env):
    total = env.call("compute_spending_total", consent_id="grant_breakdown_6m")
    groups = env.call("group_spending", consent_id="grant_breakdown_6m", group_by="category")
    assert groups["status"] == "ok"
    s = sum(Decimal(g["amount"]) for g in groups["result"]["groups"])
    assert s == _amount(total)
    cats = {g["category"] for g in groups["result"]["groups"]}
    # An L4 ceiling names sensitive categories (no merchants) instead of folding them into other_services.
    assert cats & {"medical", "mental_health", "legal"}


def test_small_groups_are_merged_with_complementary_suppression(env):
    r = env.call("group_spending", consent_id="grant_breakdown_6m", group_by="category_month")
    by_month = {}
    for g in r["result"]["groups"]:
        by_month.setdefault(g["month"], []).append(g["category"])
    # Rent, insurance and the auto loan are single monthly items: merged, never shown alone.
    for cats in by_month.values():
        assert "housing" not in cats and "insurance" not in cats
        assert "other_small_groups" in cats
    assert r["result"]["suppression"]["merged_groups"] > 0


def test_cashflow_inflows_match_income_and_interest(env, source, truth):
    r = env.call("compute_cashflow", consent_id="grant_cashflow", group_by="month")
    assert r["level"] == 4
    labels = truth["labels"]
    for row in r["result"]["months"]:
        exp = sum((Decimal(t["amount"]) for t in source["transactions"]
                   if t["transactionTimestamp"][:7] == row["month"] and t["status"] == "POSTED"
                   and labels[t["transactionId"]]["kind"] in ("income", "interest")
                   and next(a["currency"]["currencyCode"] for a in source["accounts"]
                            if a["accountId"] == t["accountId"]) == row["currency"]), Decimal(0))
        assert Decimal(row["inflows"]) == exp, row
    usd_sep = next(x for x in r["result"]["months"] if x["month"] == "2026-09" and x["currency"] == "USD")
    spend = expected_spending(source, truth, {CHK, SAV, CC}, "2026-09-01", "2026-10-01")
    assert Decimal(usd_sep["outflows"]) == spend
    assert Decimal(usd_sep["net"]) == Decimal(usd_sep["inflows"]) - spend


def test_recurring_l4_has_categories_not_merchants(env):
    r = env.call("find_recurring_charges", consent_id="grant_subscriptions")
    assert r["status"] == "ok" and r["level"] == 4
    groups = r["result"]["groups"]
    assert len(groups) == 13  # the annual plan seen once is not a recurring group
    assert all("monthly_amount" in g and "next_expected_month" in g for g in groups)
    assert all("merchant" not in g for g in groups)
    changed = [g for g in groups if g.get("price_change")]
    assert changed == [next(g for g in groups if g.get("price_change"))]
    assert changed[0]["price_change"] == {"from": "15.49", "to": "17.99", "effective_month": "2026-10"}
    assert sum(1 for g in groups if g["status"] == "ended") == 1


def test_balance_levels(env, source):
    l5 = env.call("get_balance_summary", consent_id="grant_payment_coverage")
    assert l5["result"]["totals"] == [{"currency": "USD", "deposit_available": "23127.58",
                                       "deposit_current": "23172.70", "credit_owed": "768.02"}]
    env.clock.advance(1)
    l4 = env.call("get_balance_summary", consent_id="grant_payment_coverage", level=4)
    assert {g["account_type"] for g in l4["result"]["groups"]} == {"checking", "savings", "creditcard"}
    l3 = env.call("get_balance_summary", consent_id="grant_payment_coverage", level=3)
    assert l3["status"] == "approval_required"  # grant ceiling is L4
