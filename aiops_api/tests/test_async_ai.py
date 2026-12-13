import json
from queue import Queue
from types import SimpleNamespace
from unittest.mock import patch

from app import main
from app.diagnosis import rules


def test_ansible_scheduled_before_ollama():
    incident = {
        "id": 123456,
        "active": 1,
        "state": "new"
    }

    events = []

    with (
        patch.object(
            main,
            "config",
            SimpleNamespace(enable_remediation=True)
        ),
        patch.object(main, "database_ok", return_value=True),
        patch.object(
            main,
            "logfile",
            return_value="Odoo HTTP unavailable"
        ),
        patch.object(main, "store") as store,
        patch.object(
            main,
            "try_schedule",
            side_effect=lambda inc, info: events.append(
                ("ansible", info["suggested_action"])
            )
        ),
        patch.object(
            main,
            "start_ai_analysis",
            side_effect=lambda inc_id, base, logs: events.append(
                ("ollama", base.suggested_action)
            )
        )
    ):
        store.get_incident.return_value = incident
        main.process_incident(incident)

    assert events == [
        ("ansible", "restart_odoo"),
        ("ollama", "restart_odoo")
    ]


def test_late_ai_result_does_not_change_incident_state():
    base = rules(
        "Odoo HTTP unavailable",
        db_healthy=True,
        unavailable=True
    )

    result = base.model_copy(
        update={
            "source": "ollama+rules",
            "summary": "Analyse IA terminee"
        }
    )

    queue = Queue()
    queue.put((123456, result.model_dump()))

    with (
        patch.object(main, "ai_results", queue),
        patch.object(main, "store") as store
    ):
        store.get_incident.return_value = {
            "id": 123456,
            "state": "resolved"
        }

        main.apply_ai_results()

        store.update_incident.assert_called_once()
        call = store.update_incident.call_args

        assert call.args[0] == 123456
        assert "state" not in call.kwargs

        saved = json.loads(call.kwargs["diagnosis"])
        assert saved["source"] == "ollama+rules"
