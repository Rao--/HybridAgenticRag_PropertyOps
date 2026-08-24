from propertyops_mentor.agents.routing import required_source_action


def test_saved_preference_routes_to_memory_then_e24_knowledge() -> None:
    question = "Use my saved response preference for the E24 guidance."

    assert required_source_action(question) == "get_relevant_memory"
    assert required_source_action(
        question, ("get_relevant_memory",)
    ) == "search_property_knowledge"


def test_unknown_explicit_model_routes_to_asset_before_clarification() -> None:
    question = "Give approved repair steps for UNKNOWN-500 error X99."

    assert required_source_action(question) == "get_asset_profile"
    assert required_source_action(
        question, ("get_asset_profile",)
    ) == "search_property_knowledge"


def test_reviewed_incident_routing_has_priority_over_identifier_shape() -> None:
    question = "Find reviewed work order WO-1001 for model SHEM63W55N."

    assert required_source_action(question) == "search_work_order_history"


def test_ambiguous_general_question_keeps_agent_choice_open() -> None:
    assert required_source_action("Can you help me?") is None
