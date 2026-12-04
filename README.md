# shopee-ads-roas-inventory-sync-guard (SHOPEE)

Automates real-time ad spend throttling by calculating net margin after 20% commission + fixed fees, automatically pausing Shopee Ads campaigns when ROAS falls below the calculated breakeven threshold per SKU.

- **Live Cloud Console & OAuth Install:** https://www.cronorio.com.br/platform-hub/apps/shopee/shopee-ads-roas-inventory-sync-guard
- **REST Execution Endpoint:** `https://www.cronorio.com.br/platform-hub/api/shopee/shopee-ads-roas-inventory-sync-guard/execute`
- **Webhook Receiver:** `https://www.cronorio.com.br/platform-hub/webhooks/shopee/shopee-ads-roas-inventory-sync-guard`
- **Commercial License (Stripe / PIX):** https://www.cronorio.com.br/venture-studio/apps/shopee-ads-roas-inventory-sync-guard/checkout.php?plan=Pro&amount=79

## Run Tests Locally
```bash
pytest test_handler.py -v
```
