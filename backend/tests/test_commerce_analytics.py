from datetime import datetime, timezone
from types import SimpleNamespace

from bot.commerce_analytics import commerce_summary


class FakeClient:
    def __init__(self, tables):
        self.tables = tables

    def table(self, name):
        return FakeQuery(self.tables[name])


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows

    def select(self, columns):
        self.columns = columns.split(",")
        return self

    def eq(self, key, value):
        self.rows = [row for row in self.rows if row[key] == value]
        return self

    def order(self, key):
        self.rows = sorted(self.rows, key=lambda row: row[key])
        return self

    def range(self, start, end):
        self.rows = self.rows[start:end + 1]
        return self

    def execute(self):
        return SimpleNamespace(data=[{key: row.get(key) for key in self.columns} for row in self.rows])


def test_confirmed_sales_are_distinct_from_interest_and_renewals():
    now = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    tables = {
        "pagos_ventas": [
            {"id": "p1", "user_id": "tenant", "tipo": "venta", "venta_id": "s1", "venta_combo_id": None, "fecha_pago": "2026-11-30T10:00:00+00:00"},
            {"id": "p2", "user_id": "tenant", "tipo": "venta", "venta_id": "s1", "venta_combo_id": None, "fecha_pago": "2026-11-30T10:01:00+00:00"},
            {"id": "p3", "user_id": "tenant", "tipo": "renovacion", "venta_id": "s1", "venta_combo_id": None, "fecha_pago": "2026-12-01T10:00:00+00:00"},
            {"id": "p4", "user_id": "tenant", "tipo": "venta", "venta_id": "s2", "venta_combo_id": None, "fecha_pago": "2026-11-30T10:00:00+00:00"},
            {"id": "p5", "user_id": "tenant", "tipo": "venta", "venta_id": None, "venta_combo_id": "combo1", "fecha_pago": "2026-11-30T10:00:00+00:00"},
        ],
        "ventas": [
            {"id": "s1", "user_id": "tenant", "cuenta_servicio_id": "a1"},
            {"id": "s2", "user_id": "tenant", "cuenta_servicio_id": "removed"},
        ],
        "cuentas_servicios": [{"id": "a1", "user_id": "tenant", "servicio_id": "svc1"}],
        "servicios": [
            {"id": "svc1", "user_id": "tenant", "nombre": "Disney premium"},
            {"id": "svc2", "user_id": "tenant", "nombre": "Netflix"},
        ],
    }
    summary = commerce_summary(FakeClient(tables), "tenant", 7, now)
    assert summary["confirmed_sales"] == 2
    assert summary["recorded_renewals"] == 1
    assert summary["platform_sales"] == [
        {"key": "disney", "name": "Disney", "confirmed_sales": 1},
        {"key": "netflix", "name": "Netflix", "confirmed_sales": 0},
    ]
    assert summary["unmapped_sales"] == 1
    assert summary["combo_payments_excluded"] == 1
    assert summary["observed_renewal"]["percent"] == 50.0
