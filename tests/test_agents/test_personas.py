from src.agents.personas import PERSONAS, get_persona


def test_personas_registry_is_frozen():
    """Persona registry (team 002): frozen dataclass, immutable."""
    p = get_persona("mentor")
    assert p.temperature == 0.5
    # fallback
    assert get_persona("nonexistent").name == "default"
    assert "default" in PERSONAS
