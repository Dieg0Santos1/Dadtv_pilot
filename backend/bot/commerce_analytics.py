"""Read-only aggregate of confirmed store payments; no customer data leaves this module."""

from datetime import datetime, timedelta, timezone

from bot.analytics import canonical_platform


def _rows(client, table, columns, tenant_id):
    rows = []
    offset = 0
    while True:
        page = (
            client.table(table).select(columns).eq("user_id", tenant_id)
            .order("id").range(offset, offset + 499).execute().data or []
        )
        rows.extend(page)
        if len(page) < 500:
            return rows
        offset += 500


def _date(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError):
        return None


def commerce_summary(client, tenant_id, days, now=None):
    """Count paid sales and recorded renewals, keeping unknown mappings visible."""
    if days not in {1, 7, 30, 90}:
        raise ValueError("Periodo no permitido")
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    payments = _rows(client, "pagos_ventas", "id,tipo,venta_id,venta_combo_id,fecha_pago", tenant_id)
    sales = {
        str(row["id"]): row
        for row in _rows(client, "ventas", "id,cuenta_servicio_id", tenant_id)
    }
    account_service = {
        str(row["id"]): str(row["servicio_id"])
        for row in _rows(client, "cuentas_servicios", "id,servicio_id", tenant_id)
    }
    services = {
        str(row["id"]): row["nombre"]
        for row in _rows(client, "servicios", "id,nombre", tenant_id)
    }
    paid_sale_ids = {
        str(row["venta_id"]) for row in payments
        if row.get("tipo") == "venta" and row.get("venta_id")
    }
    renewed_sale_ids = {
        str(row["venta_id"]) for row in payments
        if row.get("tipo") == "renovacion" and row.get("venta_id")
    }
    renewed_from_paid = paid_sale_ids & renewed_sale_ids
    period_sales = set()
    period_renewals = set()
    period_combo_sales = 0
    platform_sale_ids = {}
    unknown_sale_ids = set()
    for payment in payments:
        paid_at = _date(payment.get("fecha_pago"))
        if paid_at is None or paid_at < cutoff or paid_at > now:
            continue
        sale_id = payment.get("venta_id")
        if payment.get("tipo") == "renovacion":
            period_renewals.add(str(payment["id"]))
            continue
        if payment.get("tipo") != "venta":
            continue
        if not sale_id:
            if payment.get("venta_combo_id"):
                period_combo_sales += 1
            continue
        sale_id = str(sale_id)
        period_sales.add(sale_id)
        sale = sales.get(sale_id)
        service_id = account_service.get(str(sale["cuenta_servicio_id"])) if sale else None
        name = services.get(service_id)
        if not name:
            unknown_sale_ids.add(sale_id)
            continue
        key, label = canonical_platform(name)
        platform_sale_ids.setdefault((key, label), set()).add(sale_id)
    platforms = [
        {"key": key, "name": label, "confirmed_sales": len(ids)}
        for (key, label), ids in platform_sale_ids.items()
    ]
    seen_platforms = {item["key"] for item in platforms}
    for name in services.values():
        key, label = canonical_platform(name)
        if key and key not in seen_platforms:
            platforms.append({"key": key, "name": label, "confirmed_sales": 0})
            seen_platforms.add(key)
    platforms.sort(key=lambda item: (-item["confirmed_sales"], item["name"]))
    denominator = len(paid_sale_ids)
    return {
        "receipt_review": receipt_review_summary(client, tenant_id, days, now),
        "period_days": days,
        "confirmed_sales": len(period_sales),
        "recorded_renewals": len(period_renewals),
        "platform_sales": platforms,
        "unmapped_sales": len(unknown_sale_ids),
        "combo_payments_excluded": period_combo_sales,
        "observed_renewal": {
            "renewed_sales": len(renewed_from_paid),
            "paid_sales": denominator,
            "percent": round(100 * len(renewed_from_paid) / denominator, 1) if denominator else None,
            "label": "Fraccion historica de ventas pagadas con al menos una renovacion registrada; "
                     "incluye compras recientes que aun no tuvieron oportunidad de renovar. "
                     "No es una probabilidad individual ni un modelo predictivo.",
        },
        "source": "Supabase pagos_ventas tipo venta/renovacion; consultas de solo lectura",
        "service_names": list(services.values()),
    }


def receipt_review_summary(client, tenant_id, days, now=None):
    """Read documentary decisions without exposing OCR or customer data."""
    if days not in {1, 7, 30, 90}:
        raise ValueError("Periodo no permitido")
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    counts = {"pending": 0, "approved": 0, "rejected": 0}
    try:
        offset = 0
        while True:
            rows = (client.table("recargas").select("id,status,created_at")
                    .eq("tenant_id", tenant_id).order("id")
                    .range(offset, offset + 499).execute().data or [])
            for item in rows:
                date = _date(item.get("created_at"))
                if date is not None and cutoff <= date <= now and item.get("status") in counts:
                    counts[item["status"]] += 1
            if len(rows) < 500:
                break
            offset += 500
    except Exception:
        return {"available": False, "period_days": days}
    return {"available": True, "period_days": days, "counts": counts,
            "note": "Estados guardados de revisión documental; no verifican directamente el abono en Yape/Plin. "
                    "Las imágenes rechazadas antes de crear una recarga no aparecen en este resumen."}
