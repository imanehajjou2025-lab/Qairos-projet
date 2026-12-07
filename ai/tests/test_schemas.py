import json

from qairos_ai.schemas import AnswerOut, PlanOut, llm_json_schema


def test_schema_sent_to_model_keeps_property_named_title():
    """Régression (constatée avec le vrai modèle) : la propriété `title` ne doit pas être retirée."""
    rec = llm_json_schema(AnswerOut)["properties"]["recommendations"]["items"]
    assert "title" in rec["properties"] and rec["required"] == ["title"]


def test_schema_is_fully_inlined_and_keeps_requirements():
    for model in (AnswerOut, PlanOut):
        text = json.dumps(llm_json_schema(model))
        assert "$ref" not in text and "$defs" not in text
    step = llm_json_schema(PlanOut)["properties"]["steps"]["items"]
    assert set(step["required"]) == {"order", "asset_id", "action", "target_algorithm"}
    assert llm_json_schema(AnswerOut)["properties"]["confidence"]["enum"] == [
        "low",
        "medium",
        "high",
    ]


def test_size_bounds_removed_from_grammar_but_kept_by_pydantic():
    assert "maxLength" not in json.dumps(llm_json_schema(AnswerOut))
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        AnswerOut(answer="x" * 25000)
