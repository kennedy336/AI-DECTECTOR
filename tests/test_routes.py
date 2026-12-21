"""Tests des routes HTTP, avec des doublures à la place des serveurs MCP."""
from __future__ import annotations

from fastapi.testclient import TestClient

from detector_api.domain.errors import UpstreamCallError, UpstreamTimeoutError, UpstreamToolError
from tests.conftest import (
    ACCOUNT_RESULT,
    AI_RESULT,
    FREE_PREVIEW,
    MAX_UPLOAD_BYTES,
    PAID_PREVIEW,
    PLAGIARISM_RESULT,
    build_app,
    check_tool,
)
from tests.documents import make_docx, make_pdf

TEXT = "Le renard brun rapide saute par-dessus le chien paresseux."


def preview_then_confirm(text: str) -> list[tuple[str, dict]]:
    """Appels attendus : aperçu du coût, puis lancement confirmé."""
    return [("check_plagiarism", {"text": text}), ("check_plagiarism", {"text": text, "confirm": True})]


# --- Santé --------------------------------------------------------------------


def test_health_ok_when_both_servers_respond(make_client):
    response = make_client().get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "services": {
            "ai-detect": {"connected": True, "error": None},
            "plagiarism-free": {"connected": True, "error": None},
        },
        "supported_file_types": [".docx", ".htm", ".html", ".md", ".pdf", ".txt"],
    }


def test_health_degraded_when_one_server_is_not_connected(make_client):
    response = make_client(plagiarism_start_error="connexion requise").get("/health")

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "degraded"
    assert body["services"]["plagiarism-free"] == {"connected": False, "error": "connexion requise"}
    assert body["services"]["ai-detect"]["connected"] is True


def test_only_the_expected_routes_are_exposed(make_client):
    paths = make_client().get("/openapi.json").json()["paths"]

    assert set(paths) == {
        "/health",
        "/api/v1/ai-detection/text",
        "/api/v1/ai-detection/file",
        "/api/v1/ai-detection/models",
        "/api/v1/plagiarism/preview",
        "/api/v1/plagiarism/check",
        "/api/v1/plagiarism/file",
        "/api/v1/plagiarism/checks/{check_id}",
        "/api/v1/plagiarism/account",
        "/api/v1/analysis",
        "/api/v1/analysis/file",
    }


# --- Détection d'IA : texte ---------------------------------------------------


def test_detect_text_forwards_text_and_options_to_ai_detect(make_client):
    client = make_client()

    response = client.post(
        "/api/v1/ai-detection/text",
        json={"text": TEXT, "model": "gpttrace-150m,desklib", "device": "cpu", "perplexity": True},
    )

    assert response.status_code == 200
    assert response.json() == AI_RESULT
    assert client.fakes["ai-detect"].calls == [
        (
            "detect_ai_text",
            {
                "text": TEXT,
                "model": "gpttrace-150m,desklib",
                "device": "cpu",
                "include_all_sentences": False,
                "perplexity": True,
            },
        )
    ]
    assert client.fakes["plagiarism-free"].calls == []


def test_detect_text_rejects_blank_text_without_calling_mcp(make_client):
    client = make_client()

    response = client.post("/api/v1/ai-detection/text", json={"text": "   "})

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert client.fakes["ai-detect"].calls == []


def test_detect_text_rejects_unknown_fields_and_devices(make_client):
    client = make_client()

    assert client.post("/api/v1/ai-detection/text", json={"text": TEXT, "modle": "x"}).status_code == 422
    assert client.post("/api/v1/ai-detection/text", json={"text": TEXT, "device": "tpu"}).status_code == 422


def test_model_downloading_returns_503_with_retry_after(make_client):
    downloading = {"status": "downloading", "ready": False, "message": "Téléchargement à 40 %."}
    client = make_client(ai_handlers={"detect_ai_text": downloading, "list_models": {}})

    response = client.post("/api/v1/ai-detection/text", json={"text": TEXT})

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "30"
    assert response.json() == {
        "code": "model_downloading",
        "detail": "Téléchargement à 40 %.",
        "service": "ai-detect",
        "upstream": downloading,
    }


def test_failed_model_download_has_its_own_code_and_no_retry_after(make_client):
    failed = {"status": "failed", "ready": False, "message": "Disque plein."}
    client = make_client(ai_handlers={"detect_ai_text": failed, "list_models": {}})

    response = client.post("/api/v1/ai-detection/text", json={"text": TEXT})

    assert response.status_code == 503
    assert "Retry-After" not in response.headers
    assert response.json()["code"] == "model_download_failed"


def test_upstream_errors_map_to_their_status(make_client):
    def client_failing_with(error):
        return make_client(ai_handlers={"detect_ai_text": error, "list_models": {}})

    tool = client_failing_with(UpstreamToolError("Unknown model 'xyz'", service="ai-detect"))
    timeout = client_failing_with(UpstreamTimeoutError("trop long", service="ai-detect"))
    broken = client_failing_with(UpstreamCallError("tuyau cassé", service="ai-detect"))

    response = tool.post("/api/v1/ai-detection/text", json={"text": TEXT})
    assert response.status_code == 422
    assert response.json() == {"code": "tool_error", "detail": "Unknown model 'xyz'", "service": "ai-detect"}
    assert timeout.post("/api/v1/ai-detection/text", json={"text": TEXT}).status_code == 504
    assert broken.post("/api/v1/ai-detection/text", json={"text": TEXT}).status_code == 502


def test_ai_detection_returns_503_when_ai_detect_is_down(make_client):
    response = make_client(ai_start_error="ai-detect-mcp introuvable").post(
        "/api/v1/ai-detection/text", json={"text": TEXT}
    )

    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"
    assert response.json()["service"] == "ai-detect"


def test_list_models(make_client):
    response = make_client().get("/api/v1/ai-detection/models")

    assert response.status_code == 200
    assert response.json()["default"] == "gpttrace-150m"


# --- Détection d'IA : fichier -------------------------------------------------


def test_detect_file_extracts_docx_and_passes_form_options(make_client):
    client = make_client()

    response = client.post(
        "/api/v1/ai-detection/file",
        files={"file": ("devoir.docx", make_docx("Premier paragraphe.", "Second paragraphe."))},
        data={"device": "cpu", "include_all_sentences": "true"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "file": {"filename": "devoir.docx", "characters": 38, "words": 4},
        "result": AI_RESULT,
    }
    tool, arguments = client.fakes["ai-detect"].calls[0]
    assert tool == "detect_ai_text"
    assert arguments["text"] == "Premier paragraphe.\nSecond paragraphe."
    assert arguments["device"] == "cpu"
    assert arguments["include_all_sentences"] is True


def test_detect_file_accepts_pdf(make_client):
    client = make_client()

    response = client.post(
        "/api/v1/ai-detection/file", files={"file": ("rapport.pdf", make_pdf("Text inside a PDF"))}
    )

    assert response.status_code == 200
    assert client.fakes["ai-detect"].calls[0][1]["text"] == "Text inside a PDF"


def test_file_errors(make_client):
    client = make_client()

    unsupported = client.post("/api/v1/ai-detection/file", files={"file": ("image.png", b"\x89PNG")})
    empty = client.post("/api/v1/ai-detection/file", files={"file": ("vide.txt", b"")})
    too_large = client.post(
        "/api/v1/ai-detection/file", files={"file": ("long.txt", b"x" * (MAX_UPLOAD_BYTES + 1))}
    )
    missing = client.post("/api/v1/ai-detection/file", data={"device": "cpu"})

    assert (unsupported.status_code, unsupported.json()["code"]) == (415, "unsupported_file_type")
    assert (empty.status_code, empty.json()["code"]) == (422, "invalid_file")
    assert (too_large.status_code, too_large.json()["code"]) == (413, "file_too_large")
    assert (missing.status_code, missing.json()["code"]) == (422, "validation_error")
    assert client.fakes["ai-detect"].calls == []


def test_file_form_rejects_invalid_options(make_client):
    response = make_client().post(
        "/api/v1/ai-detection/file", files={"file": ("a.txt", b"du texte")}, data={"device": "tpu"}
    )

    assert response.status_code == 422


# --- Plagiat ------------------------------------------------------------------


def test_plagiarism_check_sends_text_to_plagiarism_free(make_client):
    client = make_client()

    response = client.post("/api/v1/plagiarism/check", json={"text": TEXT})

    assert response.status_code == 200
    assert response.json() == PLAGIARISM_RESULT
    assert client.fakes["plagiarism-free"].calls == preview_then_confirm(TEXT)
    assert client.fakes["ai-detect"].calls == []


def test_paid_check_is_refused_with_402_and_never_confirmed(make_client):
    client = make_client(
        plagiarism_handlers={
            "check_plagiarism": check_tool(PAID_PREVIEW, PLAGIARISM_RESULT),
            "get_check": PLAGIARISM_RESULT,
            "get_account": {},
        }
    )

    response = client.post("/api/v1/plagiarism/check", json={"text": TEXT})

    assert response.status_code == 402
    assert response.json()["code"] == "paid_check_refused"
    assert response.json()["upstream"] == PAID_PREVIEW
    assert client.fakes["plagiarism-free"].calls == [("check_plagiarism", {"text": TEXT})]


def test_preview_shows_the_cost_without_running_a_check(make_client):
    client = make_client()

    response = client.post("/api/v1/plagiarism/preview", json={"text": TEXT})

    assert response.status_code == 200
    assert response.json() == FREE_PREVIEW
    assert client.fakes["plagiarism-free"].calls == [("check_plagiarism", {"text": TEXT})]


def test_plagiarism_check_no_longer_accepts_references(make_client):
    response = make_client().post("/api/v1/plagiarism/check", json={"text": TEXT, "references": ["x"]})

    assert response.status_code == 422


def test_plagiarism_file(make_client):
    client = make_client()

    response = client.post(
        "/api/v1/plagiarism/file", files={"file": ("essai.txt", TEXT.encode("utf-8"), "text/plain")}
    )

    assert response.status_code == 200
    assert response.json()["result"] == PLAGIARISM_RESULT
    assert response.json()["file"]["filename"] == "essai.txt"
    assert client.fakes["plagiarism-free"].calls == preview_then_confirm(TEXT)


def test_slow_plagiarism_check_returns_202_with_check_id(make_client):
    client = make_client(
        plagiarism_handlers={
            "check_plagiarism": check_tool(FREE_PREVIEW, {"check_id": "chk_lent", "status": "queued"}),
            "get_check": {"check_id": "chk_lent", "status": "running"},
            "get_account": {},
        },
        max_wait=0.05,
    )

    response = client.post("/api/v1/plagiarism/check", json={"text": TEXT})

    assert response.status_code == 202
    assert response.json()["code"] == "check_pending"
    assert response.json()["check_id"] == "chk_lent"
    assert response.headers["Location"] == "/api/v1/plagiarism/checks/chk_lent"
    assert response.headers["Retry-After"] == "15"


def test_get_check_and_account(make_client):
    client = make_client()

    report = client.get("/api/v1/plagiarism/checks/chk_123")
    account = client.get("/api/v1/plagiarism/account")
    invalid = client.get("/api/v1/plagiarism/checks/pas valide!")

    assert report.json() == PLAGIARISM_RESULT
    assert account.json() == ACCOUNT_RESULT
    assert invalid.status_code == 422
    assert client.fakes["plagiarism-free"].calls == [
        ("get_check", {"check_id": "chk_123"}),
        ("get_account", {}),
    ]


def test_plagiarism_returns_503_when_not_logged_in(make_client):
    client = make_client(plagiarism_start_error="Connectez-vous une fois avec : python -m ...")

    response = client.post("/api/v1/plagiarism/check", json={"text": TEXT})

    assert response.status_code == 503
    assert "Connectez-vous" in response.json()["detail"]


# --- Analyse complète ---------------------------------------------------------


def test_analysis_runs_both_checks(make_client):
    client = make_client()

    response = client.post("/api/v1/analysis", json={"text": TEXT, "ai_detection": {"device": "cpu"}})

    assert response.status_code == 200
    assert response.json() == {
        "ai_detection": AI_RESULT,
        "plagiarism": PLAGIARISM_RESULT,
        "errors": {},
        "skipped": [],
        "file": None,
    }
    assert client.fakes["ai-detect"].calls[0][1]["device"] == "cpu"


def test_analysis_can_skip_plagiarism(make_client):
    client = make_client()

    response = client.post("/api/v1/analysis", json={"text": TEXT, "plagiarism": False})

    assert response.json()["plagiarism"] is None
    assert response.json()["skipped"] == ["plagiarism"]
    assert client.fakes["plagiarism-free"].calls == []


def test_analysis_keeps_the_working_part_when_the_other_fails(make_client):
    client = make_client(plagiarism_start_error="non connecté")

    response = client.post("/api/v1/analysis", json={"text": TEXT})

    body = response.json()
    assert response.status_code == 200
    assert body["ai_detection"] == AI_RESULT
    assert body["plagiarism"] is None
    assert body["errors"]["plagiarism"]["code"] == "service_unavailable"
    assert body["errors"]["plagiarism"]["service"] == "plagiarism-free"


def test_analysis_returns_error_status_when_everything_fails(make_client):
    client = make_client(ai_start_error="ai-detect absent", plagiarism_start_error="non connecté")

    response = client.post("/api/v1/analysis", json={"text": TEXT})

    assert response.status_code == 503
    assert response.json()["service"] == "ai-detect"


def test_analysis_file(make_client):
    client = make_client()

    response = client.post(
        "/api/v1/analysis/file",
        files={"file": ("page.html", b"<p>Un paragraphe en HTML.</p>")},
        data={"plagiarism": "true", "model": "gpttrace-150m"},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["file"] == {"filename": "page.html", "characters": 22, "words": 4}
    assert body["ai_detection"] == AI_RESULT
    assert body["plagiarism"] == PLAGIARISM_RESULT
    assert client.fakes["plagiarism-free"].calls == preview_then_confirm("Un paragraphe en HTML.")


def test_connections_are_stopped_on_shutdown():
    app, fakes = build_app()

    with TestClient(app):
        assert not fakes["ai-detect"].stopped

    assert fakes["ai-detect"].stopped and fakes["plagiarism-free"].stopped
