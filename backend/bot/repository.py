"""Colas durables para una instancia. Requiere un disco persistente en producci�n."""

import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


class Repository:
    def __init__(self, path, account="demo", max_attempts=5):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path, self.account, self.max_attempts = str(path), account, max_attempts
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS inbox (
                  id INTEGER PRIMARY KEY, account TEXT NOT NULL, provider_id TEXT NOT NULL,
                  phone TEXT NOT NULL, message TEXT NOT NULL, attachment INTEGER NOT NULL,
                  received_at REAL NOT NULL, available_at REAL NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                  attempts INTEGER NOT NULL DEFAULT 0, lease_until REAL NOT NULL DEFAULT 0,
                  batch_key TEXT,
                  image_json TEXT,
                  UNIQUE(account, provider_id));
                CREATE TABLE IF NOT EXISTS outbox (
                  id INTEGER PRIMARY KEY, account TEXT NOT NULL, phone TEXT NOT NULL,
                  body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
                  available_at REAL NOT NULL, lease_until REAL NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS sessions (
                  account TEXT NOT NULL, phone TEXT NOT NULL, state TEXT NOT NULL,
                  PRIMARY KEY(account,phone));
                CREATE TABLE IF NOT EXISTS history (
                  id INTEGER PRIMARY KEY, account TEXT NOT NULL, phone TEXT NOT NULL,
                  role TEXT NOT NULL, content TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS model_events (
                  id INTEGER PRIMARY KEY, account TEXT NOT NULL, event_key TEXT NOT NULL,
                  contact_digest TEXT NOT NULL, conversation_id TEXT NOT NULL,
                  occurred_at REAL NOT NULL, intent TEXT, confidence REAL,
                  margin REAL, route TEXT NOT NULL, status TEXT NOT NULL,
                  model_sha256 TEXT NOT NULL, input_sha256 TEXT,
                  UNIQUE(account,event_key));
                CREATE TABLE IF NOT EXISTS model_event_products (
                  event_id INTEGER NOT NULL, product_key TEXT NOT NULL,
                  product_name TEXT NOT NULL,
                  PRIMARY KEY(event_id,product_key));
                CREATE INDEX IF NOT EXISTS inbox_due ON inbox(account,status,available_at);
                CREATE INDEX IF NOT EXISTS outbox_due ON outbox(account,status,available_at);
                CREATE INDEX IF NOT EXISTS model_events_period ON model_events(account,occurred_at);
                CREATE INDEX IF NOT EXISTS model_events_conversation ON model_events(account,contact_digest,occurred_at);
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(inbox)")}
            if "batch_key" not in columns:
                db.execute("ALTER TABLE inbox ADD COLUMN batch_key TEXT")
            if "image_json" not in columns:
                db.execute("ALTER TABLE inbox ADD COLUMN image_json TEXT")
            model_columns = {row[1] for row in db.execute("PRAGMA table_info(model_events)")}
            if "input_sha256" not in model_columns:
                db.execute("ALTER TABLE model_events ADD COLUMN input_sha256 TEXT")
            outbox_columns = {row[1] for row in db.execute("PRAGMA table_info(outbox)")}
            if "dedupe_key" not in outbox_columns:
                db.execute("ALTER TABLE outbox ADD COLUMN dedupe_key TEXT")
            db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS outbox_alert_key "
                "ON outbox(account,dedupe_key) WHERE dedupe_key IS NOT NULL"
            )
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA journal_mode=WAL")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def enqueue(self, provider_id, phone, message, attachment=False, delay=0, image=None):
        now = time.time()
        with self.transaction() as db:
            result = db.execute(
                """INSERT OR IGNORE INTO inbox
                (account,provider_id,phone,message,attachment,received_at,available_at,image_json)
                VALUES (?,?,?,?,?,?,?,?)""",
                (self.account, str(provider_id), phone, message, int(attachment), now, now + delay, json.dumps(image) if image else None),
            )
            return result.rowcount == 1

    def claim_batch(self):
        now = time.time()
        with self.transaction() as db:
            db.execute(
                "UPDATE inbox SET status='pending' WHERE account=? AND status='processing' AND lease_until<?",
                (self.account, now),
            )
            first = db.execute(
                """SELECT i.* FROM inbox i WHERE i.account=? AND i.status='pending'
                AND i.available_at<=? AND NOT EXISTS (
                  SELECT 1 FROM inbox newer WHERE newer.account=i.account AND newer.phone=i.phone
                  AND newer.status='pending' AND newer.available_at>?)
                AND NOT EXISTS (SELECT 1 FROM outbox o WHERE o.account=i.account AND o.phone=i.phone
                                AND o.status IN ('pending','sending','failed'))
                AND NOT EXISTS (SELECT 1 FROM inbox blocked WHERE blocked.account=i.account
                                AND blocked.phone=i.phone AND blocked.status IN ('failed','processing'))
                ORDER BY i.id LIMIT 1""",
                (self.account, now, now),
            ).fetchone()
            if not first:
                return []
            if first["batch_key"]:
                rows = db.execute(
                    "SELECT * FROM inbox WHERE account=? AND batch_key=? AND status='pending' ORDER BY id",
                    (self.account, first["batch_key"]),
                ).fetchall()
                batch_key = first["batch_key"]
            else:
                rows = db.execute(
                    "SELECT * FROM inbox WHERE account=? AND phone=? AND status='pending' AND batch_key IS NULL ORDER BY id LIMIT 50",
                    (self.account, first["phone"]),
                ).fetchall()
                batch_key = ":".join(str(row["id"]) for row in rows)
            for row in rows:
                db.execute(
                    "UPDATE inbox SET status='processing',attempts=attempts+1,lease_until=?,batch_key=? WHERE id=?",
                    (now + 600, batch_key, row["id"]),
                )
            return [dict(row) for row in rows]

    def session(self, phone):
        with self.transaction() as db:
            row = db.execute(
                "SELECT state FROM sessions WHERE account=? AND phone=?", (self.account, phone)
            ).fetchone()
            return json.loads(row["state"]) if row else {}

    def recent_history(self, phone, limit=12):
        with self.transaction() as db:
            rows = db.execute(
                "SELECT role,content FROM history WHERE account=? AND phone=? ORDER BY id DESC LIMIT ?",
                (self.account, phone, limit),
            ).fetchall()
            return [dict(row) for row in reversed(rows)]

    def complete(self, batch, reply, state, history_reply=None, support_alert=None, model_event=None):
        phone = batch[0]["phone"]
        with self.transaction() as db:
            # Una pausa administrativa durante la generaci�n no debe ser sobrescrita.
            current = db.execute(
                "SELECT state FROM sessions WHERE account=? AND phone=?", (self.account, phone)
            ).fetchone()
            was_paused = bool(current and json.loads(current["state"]).get("human_paused"))
            if was_paused:
                paused_state = json.loads(current["state"])
                if state.get("last_order_id"):
                    paused_state["last_order_id"] = state["last_order_id"]
                state, reply = paused_state, None
            db.execute(
                "INSERT OR REPLACE INTO sessions(account,phone,state) VALUES (?,?,?)",
                (self.account, phone, json.dumps(state, ensure_ascii=False)),
            )
            if reply:
                for offset in range(0, len(reply), 3500):
                    db.execute(
                        "INSERT INTO outbox(account,phone,body,available_at) VALUES (?,?,?,?)",
                        (self.account, phone, reply[offset : offset + 3500], time.time()),
                    )
            if support_alert and state.get("human_paused") and not was_paused:
                recipient, body, dedupe_key = support_alert
                db.execute(
                    "INSERT OR IGNORE INTO outbox(account,phone,body,available_at,dedupe_key) "
                    "VALUES (?,?,?,?,?)",
                    (self.account, recipient, body, time.time(), dedupe_key),
                )
            for role, content in (
                ("user", " / ".join(row["message"] for row in batch)),
                ("assistant", history_reply if history_reply is not None else reply),
            ):
                if content:
                    db.execute(
                        "INSERT INTO history(account,phone,role,content) VALUES (?,?,?,?)",
                        (self.account, phone, role, content),
                    )
            if model_event and not was_paused:
                self._insert_model_event(db, batch, model_event)
            for row in batch:
                db.execute("UPDATE inbox SET status='done',lease_until=0,image_json=NULL WHERE id=?", (row["id"],))

    def _insert_model_event(self, db, batch, event):
        now = time.time()
        digest = hashlib.sha256(f"{self.account}:{batch[0]['phone']}".encode()).hexdigest()
        prior = db.execute(
            "SELECT conversation_id,occurred_at FROM model_events "
            "WHERE account=? AND contact_digest=? ORDER BY occurred_at DESC LIMIT 1",
            (self.account, digest),
        ).fetchone()
        conversation_id = (
            prior["conversation_id"] if prior and now - prior["occurred_at"] <= 1800
            else uuid4().hex
        )
        event_key = ":".join(str(row["provider_id"]) for row in batch)
        input_text = " / ".join(row["message"] for row in batch)
        input_sha256 = hashlib.sha256(input_text.encode("utf-8")).hexdigest()
        inserted = db.execute(
            "INSERT OR IGNORE INTO model_events "
            "(account,event_key,contact_digest,conversation_id,occurred_at,intent,"
            "confidence,margin,route,status,model_sha256,input_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (self.account, event_key, digest, conversation_id, now,
             event.get("intent"), event.get("confidence"), event.get("margin"),
             event["route"], event["status"], event.get("model_sha256", ""), input_sha256),
        )
        if inserted.rowcount:
            for key, name in event.get("products", []):
                db.execute(
                    "INSERT INTO model_event_products(event_id,product_key,product_name) "
                    "VALUES (?,?,?)", (inserted.lastrowid, key, name),
                )

    def dashboard_summary(self, days=7):
        if days not in {1, 7, 30, 90}:
            raise ValueError("Periodo no permitido")
        since = time.time() - days * 86400
        with self.transaction() as db:
            filters = (self.account, since)
            totals = db.execute(
                "SELECT COUNT(*) AS messages, COUNT(DISTINCT conversation_id) AS conversations "
                "FROM model_events WHERE account=? AND occurred_at>=?", filters,
            ).fetchone()
            intents = {
                row["intent"]: row["conversations"]
                for row in db.execute(
                    "SELECT intent,COUNT(DISTINCT conversation_id) AS conversations "
                    "FROM model_events WHERE account=? AND occurred_at>=? AND status='ok' "
                    "AND route!='clarification' AND intent IS NOT NULL GROUP BY intent", filters,
                )
            }
            products = [
                {"key": row["product_key"], "name": row["product_name"],
                 "conversations": row["conversations"]}
                for row in db.execute(
                    "SELECT p.product_key,MAX(p.product_name) AS product_name,"
                    "COUNT(DISTINCT e.conversation_id) AS conversations "
                    "FROM model_event_products p JOIN model_events e ON e.id=p.event_id "
                    "WHERE e.account=? AND e.occurred_at>=? AND e.status='ok' "
                    "AND e.intent IN ('consulta','pedido') "
                    "GROUP BY p.product_key ORDER BY conversations DESC,p.product_name", filters,
                )
            ]
            failures = db.execute(
                "SELECT COUNT(*) FROM model_events WHERE account=? AND occurred_at>=? "
                "AND status!='ok'", filters,
            ).fetchone()[0]
            clarifications = db.execute(
                "SELECT COUNT(*) FROM model_events WHERE account=? AND occurred_at>=? "
                "AND route='clarification'", filters,
            ).fetchone()[0]
        return {
            "period_days": days, "since_epoch": since,
            "messages_classified": totals["messages"],
            "conversations": totals["conversations"],
            "intent_conversations": intents,
            "product_interest_conversations": products,
            "model_failures": failures,
            "clarifications": clarifications,
            "counting_rule": "Una conversacion por contacto tras menos de 30 minutos de inactividad; "
                             "cada intencion y plataforma cuenta una vez por conversacion.",
            "sales_included": False,
        }

    def recent_model_events(self, limit=20):
        with self.transaction() as db:
            rows = db.execute(
                "SELECT occurred_at,intent,confidence,margin,route,status,model_sha256,"
                "input_sha256 FROM model_events WHERE account=? ORDER BY id DESC LIMIT ?",
                (self.account, min(max(int(limit), 1), 50)),
            ).fetchall()
            return [dict(row) for row in rows]

    def fail_batch(self, batch):
        with self.transaction() as db:
            for row in batch:
                attempts = db.execute(
                    "SELECT attempts FROM inbox WHERE id=?", (row["id"],)
                ).fetchone()[0]
                db.execute(
                    "UPDATE inbox SET status=?,available_at=?,lease_until=0 WHERE id=?",
                    (
                        "failed" if attempts >= self.max_attempts else "pending",
                        time.time() + min(300, 2**attempts * 5),
                        row["id"],
                    ),
                )

    def claim_outbox(self):
        now = time.time()
        with self.transaction() as db:
            db.execute(
                "UPDATE outbox SET status='pending' WHERE account=? AND status='sending' AND lease_until<?",
                (self.account, now),
            )
            row = db.execute(
                """SELECT o.* FROM outbox o WHERE o.account=? AND o.status='pending' AND o.available_at<=?
                AND NOT EXISTS (SELECT 1 FROM outbox older WHERE older.account=o.account AND older.phone=o.phone
                                AND older.id<o.id AND older.status IN ('pending','sending','failed'))
                ORDER BY o.id LIMIT 1""",
                (self.account, now),
            ).fetchone()
            if not row:
                return None
            db.execute(
                "UPDATE outbox SET status='sending',attempts=attempts+1,lease_until=? WHERE id=?",
                (now + 90, row["id"]),
            )
            return dict(row)

    def finish_outbox(self, row_id, accepted):
        with self.transaction() as db:
            row = db.execute(
                "SELECT attempts FROM outbox WHERE id=? AND account=?", (row_id, self.account)
            ).fetchone()
            attempts = row["attempts"]
            status = (
                "sent" if accepted else ("failed" if attempts >= self.max_attempts else "pending")
            )
            # Borrar credenciales del spool despu�s de la aceptaci�n por el proveedor.
            db.execute(
                "UPDATE outbox SET status=?,body=CASE WHEN ? THEN '' ELSE body END,available_at=?,lease_until=0 WHERE id=?",
                (status, accepted, time.time() + min(300, 2**attempts * 5), row_id),
            )

    def cancel_outbox(self, row_id):
        with self.transaction() as db:
            db.execute(
                "UPDATE outbox SET status='cancelled',body='',lease_until=0 WHERE id=? AND account=?",
                (row_id, self.account),
            )

    def pause(self, phone, paused):
        state = self.session(phone)
        state.update(human_paused=paused, manual_paused=paused, pending=None)
        if paused:
            state.pop("recharge_amount", None)
            state.pop("recharge_focus", None)
        with self.transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO sessions(account,phone,state) VALUES (?,?,?)",
                (self.account, phone, json.dumps(state)),
            )
            if paused:
                db.execute(
                    "UPDATE outbox SET status='cancelled',body='' WHERE account=? AND phone=? AND status='pending' AND dedupe_key IS NULL",
                    (self.account, phone),
                )

    def pause_all(self):
        """Require fresh owner opt-in for every existing private conversation."""
        with self.transaction() as db:
            rows = db.execute(
                "SELECT phone,state FROM sessions WHERE account=?", (self.account,)
            ).fetchall()
            for row in rows:
                state = json.loads(row["state"])
                state.update(human_paused=True, manual_paused=True, pending=None)
                state.pop("recharge_amount", None)
                state.pop("recharge_focus", None)
                state.pop("awaiting_recharge_amount", None)
                db.execute(
                    "UPDATE sessions SET state=? WHERE account=? AND phone=?",
                    (json.dumps(state, ensure_ascii=False), self.account, row["phone"]),
                )
            db.execute(
                "UPDATE outbox SET status='cancelled',body='',lease_until=0 "
                "WHERE account=? AND status='pending' AND dedupe_key IS NULL",
                (self.account,),
            )
            return len(rows)

    def stats(self):
        with self.transaction() as db:
            return {
                table: {
                    row["status"]: row["count"]
                    for row in db.execute(
                        f"SELECT status,count(*) AS count FROM {table} WHERE account=? GROUP BY status",
                        (self.account,),
                    )
                }
                for table in ("inbox", "outbox")
            }

    def paused_conversations(self):
        with self.transaction() as db:
            return [
                {"phone": row["phone"]}
                for row in db.execute(
                    "SELECT phone,state FROM sessions WHERE account=?", (self.account,)
                )
                if json.loads(row["state"]).get("human_paused")
            ]

    def pending_handoffs(self):
        """Automatic complaint handoffs only; owner `bot off` is a different state."""
        with self.transaction() as db:
            return [
                {"phone": row["phone"]}
                for row in db.execute(
                    "SELECT phone,state FROM sessions WHERE account=?", (self.account,)
                )
                if (
                    (state := json.loads(row["state"])).get("human_paused")
                    and not state.get("manual_paused")
                )
            ]

    def retry_failed(self):
        with self.transaction() as db:
            for table in ("inbox", "outbox"):
                db.execute(
                    f"UPDATE {table} SET status='pending',attempts=0,available_at=?,lease_until=0 WHERE account=? AND status='failed'",
                    (time.time(), self.account),
                )
