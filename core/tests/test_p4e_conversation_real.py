# ruff: noqa: F811, F401, E501
"""4E avec le VRAI modèle (Qwen2.5-7B) : dialogue de deux tours sur un actif, la mémoire résout « cet actif ».

Lent et non déterministe : `AI_REAL_TESTS=1 pytest tests/test_p4e_conversation_real.py -s`. On vérifie la
sécurité (brouillons liés aux messages, références existantes, mémoire transmise) ; le style est jugé à la main.
"""

import os

import pytest

from app.models import Role
from tests.test_p3c_qclock import _env
from tests.test_p4c_ai_real import real_ai

pytestmark = pytest.mark.skipif(
    os.environ.get("AI_REAL_TESTS") != "1", reason="AI_REAL_TESTS=1 requis"
)
API = "/api/v1/ai/conversations"


def test_real_two_turn_dialogue_keeps_the_subject(client, org_a, login, db, real_ai):
    _, analyst, asset = _env(client, org_a, login, db, years=10)
    cid = client.post(API, headers=analyst).json()["id"]
    first = client.post(f"{API}/{cid}/messages", headers=analyst, json={
        "question": "Explique l'exposition quantique de cet actif.", "entities": [{"type": "asset", "id": asset["id"]}]})  # fmt: skip
    assert first.status_code == 201, first.text
    second = client.post(
        f"{API}/{cid}/messages",
        headers=analyst,
        json={"question": "Que me conseilles-tu de faire en priorité pour cet actif ?"},
    )
    assert second.status_code == 201, second.text
    for n, turn in enumerate((first.json(), second.json()), 1):
        print(f"\nTOUR {n} — intention : {turn['assistant_message']['intent']}")
        print("RÉPONSE :", turn["assistant_message"]["content"])
        print(
            "CONFIANCE :",
            turn["analysis"]["confidence"],
            "| VÉRIFICATION :",
            turn["analysis"]["verification"],
        )
        assert turn["analysis"]["status"] == "draft" and turn["assistant_message"]["content"]
    assert (
        second.json()["assistant_message"]["intent"] == "entity"
    )  # « cet actif » résolu par la mémoire
    assert second.json()["assistant_message"]["entity_refs"][0]["id"] == asset["id"]
    assert second.json()["analysis"]["verification"].get("unsupported_numbers", []) == []
    assert client.get(f"{API}/{cid}", headers=login(org_a.users[Role.RSSI])).status_code == 404
