import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import duckdb
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.db import engine
from backend.main import app
from backend.data_integrity import sha256
from backend.models import Account, AuditEvent, Dataset, ForecastPoint, ModelRun, Recommendation, Series
from backend.security import hash_password
from jobs.publish import persist_forecasts

PASSWORD = "test-only-password"
ORIGIN = "http://127.0.0.1:5173"
BASE = "/api/v1"


@pytest.fixture
def workflow(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a migrated dedicated PostgreSQL test database")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("OPSPILOT_ORIGIN", ORIGIN)
    engine.cache_clear()
    db = engine()
    dataset, run, series = uuid4().hex.ljust(64, "0"), uuid4(), "fixture-CA_1"
    origin = date(2016, 5, 22)
    accounts = {}
    with Session(db) as session, session.begin():
        password = hash_password(PASSWORD)
        for name, role in [
            ("author", "analyst"), ("other", "analyst"),
            ("approver", "manager"), ("reviewer", "manager"),
        ]:
            email = f"{name}-{uuid4().hex}@example.invalid"
            accounts[name] = email
            session.add(Account(id=uuid4(), email=email, password_hash=password, role=role))
        session.add(Dataset(
            id=dataset, store_id="CA_1", series_count=1, row_count=28,
            first_date=origin - timedelta(days=27), last_date=origin,
            manifest={"source": "Synthetic test fixture"},
        ))
        session.flush()
        session.add(Series(
            dataset_id=dataset, id=series, item_id="fixture", store_id="CA_1",
            department_id="fixture", category_id="fixture", state_id="CA",
        ))
        session.add(ModelRun(
            id=run, dataset_id=dataset, origin=origin, selected_model="seasonal_naive",
            manifest={"comparison": {}},
        ))
        session.flush()
        session.execute(insert(ForecastPoint), [
            {
                "dataset_id": dataset, "run_id": run, "series_id": series, "model": "seasonal_naive",
                "target_date": origin + timedelta(days=day), "units": 2.0,
            }
            for day in range(1, 29)
        ])
    yield accounts, {"run_id": str(run), "series_id": series, "assumptions": {}, "request_id": str(uuid4())}
    engine.cache_clear()
    db.dispose()


def sign_in(client, email):
    result = client.post(f"{BASE}/auth/login", json={"email": email, "password": PASSWORD})
    assert result.status_code == 200, result.text
    assert "HttpOnly" in result.headers["set-cookie"]


def test_role_origin_ownership_and_atomic_decision(workflow) -> None:
    accounts, scenario = workflow
    with (
        TestClient(app, headers={"Origin": ORIGIN}) as author,
        TestClient(app, headers={"Origin": ORIGIN}) as other,
        TestClient(app, headers={"Origin": ORIGIN}) as manager,
        TestClient(app, headers={"Origin": ORIGIN}) as reviewer,
    ):
        assert author.get(f"{BASE}/ready").status_code == 200
        assert author.get(f"{BASE}/forecasts/runs").status_code == 401
        wrong = author.post(
            f"{BASE}/auth/login", json={"email": accounts["author"], "password": PASSWORD},
            headers={"Origin": "https://other.example"},
        )
        assert wrong.status_code == 403
        failed = author.post(
            f"{BASE}/auth/login", json={"email": accounts["author"], "password": "wrong-password"}
        )
        assert failed.status_code == 401
        too_long = "test-sensitive-value" * 10
        invalid = author.post(
            f"{BASE}/auth/login", json={"email": accounts["author"], "password": too_long}
        )
        assert invalid.status_code == 422
        assert too_long not in invalid.text
        for client, key in [(author, "author"), (other, "other"), (manager, "approver"), (reviewer, "reviewer")]:
            sign_in(client, accounts[key])

        path = f"{BASE}/inventory/recommendations"
        assert manager.post(path, json=scenario).status_code == 403
        submitted = author.post(path, json=scenario)
        assert submitted.status_code == 201, submitted.text
        row = submitted.json()
        assert row["quantity"] == 28
        assert author.post(path, json=scenario).json()["id"] == row["id"]
        revised = {**scenario, "assumptions": {"on_hand": 2}}
        assert author.post(path, json=revised).status_code == 409
        detail = f"{path}/{row['id']}"
        assert other.get(detail).status_code == 404
        assert other.get(path).json() == []
        assert author.post(f"{detail}/decision", json={"status": "approved"}).status_code == 403
        assert manager.post(f"{detail}/decision", json={"status": "rejected"}).status_code == 422
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(
                lambda client: client.post(f"{detail}/decision", json={"status": "approved"}),
                [manager, reviewer],
            ))
        assert sorted(response.status_code for response in outcomes) == [200, 409]
        stored = author.get(detail).json()
        assert stored["status"] == "approved"
        assert stored["outcome"]["assumption_source"] == "simulated"
        assert stored["forecast_origin"] == "2016-05-22"
        assert stored["outcome"]["dates"][0] == "2016-05-23"
        assert stored["outcome"]["policies"]["time_phased"]["quantity"] == 28
        assert [event["action"] for event in stored["audit"]] == ["submitted", "approved"]
        with pytest.raises(IntegrityError), Session(engine()) as db, db.begin():
            actor_id = db.scalar(select(Account.id).where(Account.email == accounts["approver"]))
            db.add(AuditEvent(
                id=uuid4(), recommendation_id=UUID(row["id"]), actor_id=actor_id,
                action="rejected", reason="Contradictory decision",
            ))
        second_id = str(uuid4())
        assert author.post(path, json={**scenario, "request_id": second_id}).status_code == 201
        rejected = manager.post(
            f"{path}/{second_id}/decision", json={"status": "rejected", "reason": "Inbound confirmed"}
        )
        assert rejected.status_code == 200
        second = author.get(f"{path}/{second_id}").json()
        assert second["status"] == "rejected"
        assert second["audit"][-1]["reason"] == "Inbound confirmed"
        assert author.post(f"{BASE}/auth/logout").status_code == 204
        assert author.get(detail).status_code == 401


def test_republish_rejects_same_count_forecast_drift(workflow):
    _, scenario = workflow
    run_id = UUID(scenario["run_id"])
    table = ForecastPoint.__table__
    query = select(table).where(table.c.run_id == run_id).order_by(table.c.target_date)
    with engine().begin() as db:
        db.execute(update(table).where(
            table.c.run_id == run_id, table.c.target_date == date(2016, 5, 23),
        ).values(units=0.0))
        rows = [dict(row) for row in db.execute(query).mappings()]
    assert rows[0]["units"] == 0.0
    assert persist_forecasts(run_id, rows) == 28
    with engine().begin() as db:
        db.execute(update(table).where(
            table.c.run_id == run_id, table.c.target_date == rows[0]["target_date"],
        ).values(units=1.0))
    with pytest.raises(RuntimeError, match="Stored forecasts differ"):
        persist_forecasts(run_id, rows)
    with engine().connect() as db:
        assert db.execute(query).mappings().first()["units"] == 1.0


def test_observed_checksum_and_complete_zero_forecast(workflow, monkeypatch, tmp_path):
    accounts, scenario = workflow
    monkeypatch.setenv("OPSPILOT_DATA_DIR", str(tmp_path))
    with Session(engine()) as db:
        dataset_id = db.get(ModelRun, UUID(scenario["run_id"])).dataset_id
    path = tmp_path / "curated" / f"{dataset_id}.parquet"
    path.parent.mkdir()

    def write_snapshot(units):
        with duckdb.connect() as db:
            db.sql(
                "SELECT ? AS series_id, DATE '2016-04-25' + i::INTEGER AS date, ?::INTEGER AS units FROM range(28) t(i)",
                params=[scenario["series_id"], units],
            ).write_parquet(str(path))

    write_snapshot(2)
    run_id = UUID(scenario["run_id"])
    with engine().begin() as db:
        db.execute(update(Dataset).where(Dataset.id == dataset_id).values(
            manifest={"source": "Synthetic test fixture", "parquet_sha256": sha256(path)},
        ))
        db.execute(update(ForecastPoint).where(ForecastPoint.run_id == run_id).values(units=0.0))
    endpoint = f"{BASE}/forecasts/{run_id}/series/{scenario['series_id']}"
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        sign_in(client, accounts["author"])
        payload = client.get(endpoint).json()
        assert len(payload["observed"]) == len(payload["forecast"]) == 28
        assert all(point["units"] == 0 for point in payload["forecast"])
        path.unlink()
        assert client.get(endpoint).status_code == 503
        write_snapshot(3)
        assert client.get(endpoint).status_code == 503
        with engine().begin() as db:
            db.execute(delete(ForecastPoint).where(
                ForecastPoint.run_id == run_id, ForecastPoint.target_date == date(2016, 5, 23),
            ))
        assert client.get(endpoint).status_code == 409


def test_saved_scenario_ownership_and_pending_pagination(workflow):
    accounts, scenario = workflow
    run_id = UUID(scenario["run_id"])
    with Session(engine()) as db, db.begin():
        author_id = db.scalar(select(Account.id).where(Account.email == accounts["author"]))
        run = db.get(ModelRun, run_id)
        old_pending = uuid4()
        common = {
            "author_id": author_id, "run_id": run_id, "dataset_id": run.dataset_id,
            "series_id": scenario["series_id"], "model": "seasonal_naive",
            "quantity": 1, "assumptions": {}, "outcome": {},
        }
        db.execute(insert(Recommendation), [
            {**common, "id": uuid4(), "status": "approved"} for _ in range(101)
        ] + [{**common, "id": old_pending, "status": "pending", "created_at": datetime(2016, 1, 1, tzinfo=UTC)}])
    with TestClient(app, headers={"Origin": ORIGIN}) as author:
        sign_in(author, accounts["author"])
        url = f"{BASE}/inventory/scenarios"
        assert author.post(url, json=scenario).status_code == 201
        assert author.post(url, json=scenario).status_code == 201
        saved = author.get(url).json()
        assert len(saved) == 1 and saved[0]["outcome"]["quantity"] == 28
        assert author.get(f"{BASE}/inventory/recommendations?limit=1").json()[0]["id"] == str(old_pending)
        assert len(author.get(f"{BASE}/inventory/recommendations?offset=100").json()) == 2
    with TestClient(app, headers={"Origin": ORIGIN}) as other:
        sign_in(other, accounts["other"])
        assert other.get(url).json() == []


def test_login_attempts_are_bounded_per_account(workflow):
    accounts, _ = workflow
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        endpoint = f"{BASE}/auth/login"
        for _ in range(8):
            assert client.post(endpoint, json={"email": accounts["author"], "password": "incorrect"}).status_code == 401
        assert client.post(endpoint, json={"email": accounts["author"], "password": PASSWORD}).status_code == 401
        sign_in(client, accounts["other"])


def test_budget_respects_cap_and_admin_requires_manager(workflow):
    accounts, scenario = workflow
    line = {key: value for key, value in scenario.items() if key != "request_id"}
    line["purchasing_unit_cost"] = "2.25"
    line["assumptions"] = {"shortage_cost": 1}
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        sign_in(client, accounts["author"])
        assert client.get(f"{BASE}/operations/administration").status_code == 403
        endpoint = f"{BASE}/inventory/budget"
        result = client.post(endpoint, json={"max_spend": "0.00", "lines": [line]})
        assert result.status_code == 200
        allocation = result.json()["allocation"][0]
        assert allocation["policy"] == "no_order"
        assert allocation["stockout_days"] == allocation["baseline_stockout_days"] == 28
        assert allocation["fill_rate"] == 0
        assert client.post(endpoint, json={"max_spend": "1.00", "lines": [line, line]}).status_code == 422
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        sign_in(client, accounts["approver"])
        assert client.get(f"{BASE}/operations/administration").status_code == 200


def test_promotion_requires_improvement_and_rollback_reuses_history(workflow, monkeypatch):
    from types import SimpleNamespace

    from jobs import registry

    _, scenario = workflow
    first, second, weaker = uuid4(), uuid4(), uuid4()
    with Session(engine()) as db, db.begin():
        original = db.get(ModelRun, UUID(scenario["run_id"]))
        fold = {"train_through": "2016-01-01", "from": "2016-01-02", "through": "2016-01-29"}
        for run_id, mae in ((first, .90), (second, .80), (weaker, .85)):
            db.add(ModelRun(id=run_id, dataset_id=original.dataset_id, origin=original.origin,
                            selected_model="gru", manifest={"comparison": {
                                "validation": [fold], "mean_validation_mae": {"seasonal_naive": 1, "gru": mae},
                            }}))
    monkeypatch.setattr(registry, "publish", lambda _: 28)
    monkeypatch.setattr(registry, "register", lambda _: SimpleNamespace(version="1"))
    registry.activate(first, False)
    registry.activate(second, False)
    with pytest.raises(ValueError, match="does not improve"):
        registry.activate(weaker, False)
    with pytest.raises(ValueError, match="previously activated"):
        registry.activate(weaker, True)
    registry.activate(first, True)
    with Session(engine()) as db:
        current = db.scalar(
            select(registry.ModelActivation)
            .where(registry.ModelActivation.run_id.in_([first, second, weaker]))
            .order_by(registry.ModelActivation.created_at.desc()).limit(1)
        )
        assert current is not None and current.run_id == first and current.action == "rollback"


def test_mlflow_lifecycle_with_verified_bundle_and_real_publisher(workflow, monkeypatch, tmp_path):
    """Controlled validation scores exercise the gate, not model performance."""
    import json

    from backend.models import ModelActivation
    from jobs import registry
    from jobs.advanced_models import MODELS

    _, scenario = workflow
    monkeypatch.setenv("OPSPILOT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MLFLOW_ENABLE_TELEMETRY", "false")
    with Session(engine()) as db, db.begin():
        fixture = db.get(ModelRun, UUID(scenario["run_id"]))
        dataset_id, origin = fixture.dataset_id, fixture.origin
        observed = tmp_path / "curated" / f"{dataset_id}.parquet"
        observed.parent.mkdir()
        with duckdb.connect() as conn:
            conn.sql("SELECT 2 AS units").write_parquet(str(observed))
        dataset = db.get(Dataset, dataset_id)
        dataset.manifest = {**dataset.manifest, "provenance": "independent", "parquet_sha256": sha256(observed)}

    def bundle(mae):
        run_id = uuid4()
        directory = tmp_path / "models" / str(run_id)
        directory.mkdir(parents=True)
        for name in ("lightgbm.txt", "xgboost.ubj", "gru.pt"):
            (directory / name).write_text(f"opaque fixture artifact for {run_id}")
        with duckdb.connect() as conn:
            conn.sql("""
                SELECT model, ? AS series_id, ?::DATE + d::INTEGER AS target_date,
                       2.0::DOUBLE AS units, 1.0::DOUBLE AS lower, 3.0::DOUBLE AS upper
                FROM unnest(?::VARCHAR[]) AS models(model), range(1, 29) AS days(d)
            """, params=[scenario["series_id"], origin, list(MODELS)]).write_parquet(str(directory / "forecast.parquet"))
        manifest = {
            "kind": "advanced-v1", "dataset_id": dataset_id, "profile": "registry-test",
            "horizon": 28, "dataset_sha256": sha256(observed),
            "artifacts": {path.name: sha256(path) for path in directory.iterdir()},
            "configuration": {"purpose": "controlled registry integration fixture"},
            "comparison": {
                "mean_validation_mae": {"seasonal_naive": 1, "gru": mae},
                "validation": [{"train_through": "2016-01-01", "from": "2016-01-02", "through": "2016-01-29"}],
                "holdout": {"status": "controlled fixture", "metrics": {"gru": {"mae": mae}}},
            },
        }
        (directory / "manifest.json").write_text(json.dumps(manifest))
        with Session(engine()) as db, db.begin():
            db.add(ModelRun(id=run_id, dataset_id=dataset_id, origin=origin, selected_model="gru", manifest=manifest))
        return run_id

    first, second = bundle(.9), bundle(.8)
    assert str(registry.activate(first, False)) == "1"
    assert str(registry.activate(second, False)) == "2"
    assert str(registry.activate(first, True)) == "1"
    registration = registry.register(first)
    _, client = registry.local_client()
    tracked = client.get_run(registration.run_id)
    assert tracked.info.status == "FINISHED"
    assert tracked.data.metrics["gru.selection.mae"] == .9
    assert tracked.data.tags["data_access"] == "independent"
    with Session(engine()) as db:
        history = db.scalars(select(ModelActivation).where(ModelActivation.dataset_id == dataset_id)
                             .order_by(ModelActivation.created_at)).all()
        assert [(row.run_id, row.action) for row in history] == [
            (first, "promote"), (second, "promote"), (first, "rollback"),
        ]
        assert len(db.scalars(select(ForecastPoint).where(ForecastPoint.run_id == first)).all()) == 140
    (tmp_path / "models" / str(first) / "gru.pt").write_text("tampered")
    with pytest.raises(ValueError, match="checksum"):
        registry.register(first)


def test_internal_metrics_include_real_database_and_pipeline_counts(workflow):
    with TestClient(app) as client:
        metrics = client.get("/metrics").text
    assert "opspilot_db_query_up 1.0" in metrics
    assert "opspilot_pipeline_published_runs " in metrics
    assert "opspilot_db_connections " in metrics
