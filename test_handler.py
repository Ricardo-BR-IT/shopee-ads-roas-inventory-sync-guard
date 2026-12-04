import pytest
from decimal import Decimal
from datetime import datetime, timezone
from handler import execute_action, handle_webhook

@pytest.fixture
def tenant_ctx():
    return {
        "access_token": "shopee_token_abc_123",
        "live_sync_enabled": False,
        "cached_costs": {
            "ITEM-001": 50.0,
            "ITEM-002": 150.0,
            "BR-500": 200.0
        }
    }

def test_sync_sku_cost_basis_standard(tenant_ctx):
    """Test 1: Primary action sync_sku_cost_basis with standard kit payload."""
    payload = {
        "sku_id": "BR-KIT-99281",
        "cost_price": 45.5,
        "fixed_fee_per_item": 3.0,
        "is_frete_gratis_enabled": True,
        "min_roas_threshold": 4.2,
        "current_ad_spend_daily": 120.0,
        "kit_components": [
            {"sku": "SUB-1", "cost": 20.0, "qty": 2},
            {"sku": "SUB-2", "cost": 5.5, "qty": 1}
        ]
    }
    
    result = execute_action("sync_sku_cost_basis", payload, tenant_ctx)
    
    assert result["status"] == "synced"
    assert result["sku_id"] == "BR-KIT-99281"
    # (20.0 * 2) + (5.5 * 1) = 45.5
    assert result["cost_basis"] == 45.5
    assert result["is_kit"] is True
    assert "last_updated" in result
    # Ensure ISO format
    datetime.fromisoformat(result["last_updated"])

def test_calculate_realtime_net_margin_edge_cases(tenant_ctx):
    """Test 2: Margin calculation with high-value item triggering commission cap."""
    # Price 1000, Frete Gratis (14% + 6% = 20%). 
    # 20% of 1000 is 200, but capped at 100. Total fees = 100 + 3 = 103.
    payload = {
        "sku_id": "HIGH-VAL-001",
        "selling_price": 1000.0,
        "cost_price": 500.0,
        "is_frete_gratis_enabled": True
    }
    
    result = execute_action("calculate_realtime_net_margin", payload, tenant_ctx)
    
    assert result["fees"]["variable_fee"] == 100.0
    assert result["fees"]["total_fees"] == 103.0
    # Net Profit = 1000 - 103 - 500 = 397.0
    assert result["net_profit_before_ads"] == 397.0
    # Breakeven ROAS = 1000 / 397 = 2.5188... -> 2.52
    assert result["breakeven_roas"] == 2.52
    assert result["margin_percent"] == "39.70%"

def test_throttle_ads_logic_and_thresholds(tenant_ctx):
    """Test 3: Ad throttling decisions based on ROAS and custom thresholds."""
    # Scenario A: ROAS below breakeven
    payload_fail = {
        "sku_id": "ITEM-001",
        "selling_price": 100.0,
        "cost_price": 50.0,
        "current_roas": 1.5, # Breakeven: 100 / (100 - 23 - 50) = 100/27 = 3.70
        "min_roas_threshold": 4.0
    }
    res_fail = execute_action("throttle_ads_by_breakeven", payload_fail, tenant_ctx)
    assert res_fail["decision"] == "PAUSE"
    assert res_fail["reason"] == "ROAS_BELOW_BREAKEVEN"
    
    # Scenario B: ROAS above breakeven but below target threshold
    payload_mid = payload_fail.copy()
    payload_mid["current_roas"] = 3.8
    res_mid = execute_action("throttle_ads_by_breakeven", payload_mid, tenant_ctx)
    assert res_mid["decision"] == "PAUSE"
    assert res_mid["reason"] == "TARGET_NOT_MET"

    # Scenario C: Profitable
    payload_pass = payload_fail.copy()
    payload_pass["current_roas"] = 4.5
    res_pass = execute_action("throttle_ads_by_breakeven", payload_pass, tenant_ctx)
    assert res_pass["decision"] == "CONTINUE"
    assert res_pass["reason"] == "PROFITABLE"

def test_handle_webhook_routing(tenant_ctx):
    """Test 4: Webhook classification and context-aware processing."""
    # Test ORDER_PAID event
    order_payload = {
        "order_amount": 250.0,
        "items": [{"item_sku": "ITEM-002"}]
    }
    res_order = handle_webhook("ORDER_PAID", order_payload, tenant_ctx)
    assert res_order["handled"] is True
    assert res_order["data"]["sku_id"] == "ITEM-002"
    # Cost for ITEM-002 is 150.0 in tenant_ctx
    assert res_order["data"]["net_profit_before_ads"] > 0

    # Test ADS_PERFORMANCE_REPORT event
    ads_payload = {
        "item_id": "ITEM-001",
        "roas": 5.5,
        "price": 100.0
    }
    res_ads = handle_webhook("ADS_PERFORMANCE_REPORT", ads_payload, tenant_ctx)
    assert res_ads["handled"] is True
    assert "decision" in res_ads

    # Test Unhandled event
    res_unknown = handle_webhook("SHOP_UPDATE", {}, tenant_ctx)
    assert res_unknown["handled"] is False

def test_resilience_and_boundaries(tenant_ctx):
    """Test 5: Resilience against zero values and missing keys."""
    # Zero price should not crash (division by zero check)
    payload_zero = {
        "sku_id": "ZERO-001",
        "selling_price": 0.0,
        "cost_price": 10.0
    }
    res_zero = execute_action("calculate_realtime_net_margin", payload_zero, tenant_ctx)
    assert res_zero["breakeven_roas"] == 999.99
    assert res_zero["margin_percent"] == "0.00%"

    # Negative cost (invalid but should be handled by _to_decimal)
    payload_neg = {
        "sku_id": "NEG-001",
        "selling_price": 100.0,
        "cost_price": -50.0
    }
    res_neg = execute_action("calculate_realtime_net_margin", payload_neg, tenant_ctx)
    assert res_neg["net_profit_before_ads"] > 100.0 # 100 - fees - (-50)

    # Unsupported action
    with pytest.raises(ValueError, match="not supported"):
        execute_action("delete_everything", {}, tenant_ctx)

def test_precision_matching_handler_example(tenant_ctx):
    """Test 6: Verify the specific precision case mentioned in handler.py comments."""
    # Price 500, Cost 0, Fees 103 (100 cap + 3 fixed)
    # Profit = 500 - 103 = 397
    # ROAS = 500 / 397 = 1.259445... -> 1.26
    test_payload = {
        "sku_id": "BR-500", 
        "selling_price": 500.0, 
        "cost_price": 0.0, 
        "current_roas": 1.20,
        "is_frete_gratis_enabled": True
    }
    margin = execute_action("calculate_realtime_net_margin", test_payload, tenant_ctx)
    assert margin["breakeven_roas"] == 1.26
    
    throttle = execute_action("throttle_ads_by_breakeven", test_payload, tenant_ctx)
    assert throttle["decision"] == "PAUSE"
    assert throttle["metrics"]["breakeven_roas"] == 1.26

def test_live_sync_status_toggle(tenant_ctx):
    """Test 7: Verify sync_status changes when live_sync_enabled is True."""
    payload = {"sku_id": "SYNC-TEST", "selling_price": 100.0, "current_roas": 5.0}
    
    # Default (False)
    res_off = execute_action("throttle_ads_by_breakeven", payload, tenant_ctx)
    assert res_off["sync_status"] == "offline"
    
    # Enabled
    tenant_ctx["live_sync_enabled"] = True
    res_on = execute_action("throttle_ads_by_breakeven", payload, tenant_ctx)
    # Note: sync_status only becomes "synced" if httpx is also present
    import sys
    if "httpx" in sys.modules:
        assert res_on["sync_status"] == "synced"
    else:
        assert res_on["sync_status"] == "offline"

def test_kit_component_math():
    """Test 8: Deep dive into kit cost summation logic."""
    payload = {
        "action": "sync_sku_cost_basis",
        "payload": {
            "sku_id": "KIT-COMPLEX",
            "kit_components": [
                {"cost": "10.50", "qty": 3}, # 31.50
                {"cost": 5, "qty": "2"},     # 10.00
                {"cost": None, "qty": 1}      # 0.00
            ]
        },
        "ctx": {}
    }
    res = execute_action(payload["action"], payload["payload"], payload["ctx"])
    assert res["cost_basis"] == 41.50
    assert res["is_kit"] is True

if __name__ == "__main__":
    pytest.main([__file__])