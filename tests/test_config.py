import pytest

from propertyops_mentor.config import (
    AgentSettings,
    AppSettings,
    ConfigurationError,
    MemorySettings,
    ObservabilitySettings,
    RetrievalMode,
    RetrievalSettings,
    SearchSettings,
)


def test_loads_valid_development_configuration() -> None:
    settings = AppSettings.from_environment(
        {
            "PROPERTYOPS_APP_ENV": "development",
            "PROPERTYOPS_MOCK_AUTH_ENABLED": "true",
        }
    )

    assert settings.app_env == "development"
    assert settings.mock_auth_enabled is True
    assert settings.log_level == "INFO"


def test_missing_required_configuration_fails_clearly() -> None:
    with pytest.raises(ConfigurationError, match="PROPERTYOPS_MOCK_AUTH_ENABLED"):
        AppSettings.from_environment({"PROPERTYOPS_APP_ENV": "development"})


def test_mock_authentication_is_rejected_in_production() -> None:
    with pytest.raises(ConfigurationError, match="cannot be enabled in production"):
        AppSettings.from_environment(
            {
                "PROPERTYOPS_APP_ENV": "production",
                "PROPERTYOPS_MOCK_AUTH_ENABLED": "true",
            }
        )


def retrieval_environment() -> dict[str, str]:
    return {
        "NEBIUS_API_KEY": "nebius-secret",
        "NEBIUS_BASE_URL": "https://api.tokenfactory.nebius.com/v1",
        "NEBIUS_EMBEDDING_MODEL": "Qwen/Qwen3-Embedding-8B",
        "NEBIUS_EMBEDDING_DIMENSION": "1536",
        "NEBIUS_CHAT_MODEL": "Qwen/Qwen3-30B-A3B-Instruct-2507",
        "NEBIUS_RERANK_MODEL": "",
        "PINECONE_API_KEY": "pinecone-secret",
        "PINECONE_INDEX_NAME": "propertyops-mentor-qwen3-embedding-1536",
    }


def test_loads_pinned_retrieval_configuration_without_exposing_secrets() -> None:
    settings = RetrievalSettings.from_environment(retrieval_environment())

    assert settings.embedding_model == "Qwen/Qwen3-Embedding-8B"
    assert settings.embedding_dimension == 1536
    assert settings.rerank_model is None
    assert settings.evidence_guard_model is None
    assert settings.pinecone_cloud == "aws"
    assert settings.pinecone_region == "us-east-1"
    assert "nebius-secret" not in repr(settings)
    assert "pinecone-secret" not in repr(settings)


def test_missing_retrieval_secret_fails_clearly() -> None:
    environment = retrieval_environment()
    environment["PINECONE_API_KEY"] = ""

    with pytest.raises(ConfigurationError, match="PINECONE_API_KEY"):
        RetrievalSettings.from_environment(environment)


def test_invalid_retrieval_dimension_fails_clearly() -> None:
    environment = retrieval_environment()
    environment["NEBIUS_EMBEDDING_DIMENSION"] = "not-an-integer"

    with pytest.raises(ConfigurationError, match="embedding_dimension"):
        RetrievalSettings.from_environment(environment)


def test_search_configuration_defaults_to_hybrid() -> None:
    settings = SearchSettings.from_environment({})

    assert settings.mode == RetrievalMode.HYBRID
    assert settings.dense_candidate_k == 10
    assert settings.sparse_candidate_k == 10
    assert settings.final_top_k == 5
    assert settings.rrf_k == 60


def test_search_mode_and_candidate_counts_are_configurable() -> None:
    settings = SearchSettings.from_environment(
        {
            "PROPERTYOPS_RETRIEVAL_MODE": "sparse",
            "PROPERTYOPS_DENSE_CANDIDATE_K": "7",
            "PROPERTYOPS_SPARSE_CANDIDATE_K": "9",
            "PROPERTYOPS_FINAL_TOP_K": "3",
            "PROPERTYOPS_RRF_K": "40",
        }
    )

    assert settings.mode == RetrievalMode.SPARSE
    assert settings.dense_candidate_k == 7
    assert settings.sparse_candidate_k == 9
    assert settings.final_top_k == 3
    assert settings.rrf_k == 40


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("PROPERTYOPS_RETRIEVAL_MODE", "prompt-controlled"),
        ("PROPERTYOPS_DENSE_CANDIDATE_K", "0"),
        ("PROPERTYOPS_SPARSE_CANDIDATE_K", "-1"),
        ("PROPERTYOPS_FINAL_TOP_K", "0"),
        ("PROPERTYOPS_RRF_K", "0"),
    ],
)
def test_invalid_search_configuration_fails_clearly(
    field: str, value: str
) -> None:
    with pytest.raises(ConfigurationError, match="search configuration"):
        SearchSettings.from_environment({field: value})


def test_observability_configuration_is_bounded_to_logs_directory() -> None:
    settings = ObservabilitySettings.from_environment(
        {
            "PROPERTYOPS_TRACE_ENABLED": "true",
            "PROPERTYOPS_TRACE_FILE": "logs/test-trace.jsonl",
            "PROPERTYOPS_TRACE_MAX_BYTES": "2048",
            "PROPERTYOPS_TRACE_BACKUP_COUNT": "2",
        }
    )

    assert settings.enabled is True
    assert settings.trace_file == "logs/test-trace.jsonl"
    assert settings.max_bytes == 2048
    assert settings.backup_count == 2


@pytest.mark.parametrize(
    "path",
    ["/tmp/propertyops.jsonl", "../outside.jsonl", "trace.jsonl"],
)
def test_observability_rejects_trace_paths_outside_logs(path: str) -> None:
    with pytest.raises(ConfigurationError, match="inside logs"):
        ObservabilitySettings.from_environment({"PROPERTYOPS_TRACE_FILE": path})


def test_agent_limits_have_production_shaped_defaults() -> None:
    settings = AgentSettings.from_environment({})

    assert settings.max_agent_steps == 6
    assert settings.max_tool_calls == 4
    assert settings.max_identical_tool_calls == 1
    assert settings.max_evidence_guard_calls == 1
    assert settings.tool_timeout_seconds == 20
    assert settings.model_timeout_seconds == 30
    assert settings.evidence_guard_timeout_seconds == 40


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("PROPERTYOPS_MAX_AGENT_STEPS", "0"),
        ("PROPERTYOPS_MAX_TOOL_CALLS", "0"),
        ("PROPERTYOPS_MAX_IDENTICAL_TOOL_CALLS", "0"),
        ("PROPERTYOPS_MAX_EVIDENCE_GUARD_CALLS", "2"),
        ("PROPERTYOPS_TOOL_TIMEOUT_SECONDS", "0"),
        ("PROPERTYOPS_MODEL_TIMEOUT_SECONDS", "121"),
        ("PROPERTYOPS_EVIDENCE_GUARD_TIMEOUT_SECONDS", "61"),
    ],
)
def test_invalid_agent_limits_fail_configuration(field: str, value: str) -> None:
    with pytest.raises(ConfigurationError, match="agent configuration"):
        AgentSettings.from_environment({field: value})


def test_memory_settings_are_bounded_and_secrets_are_hidden() -> None:
    settings = MemorySettings.from_environment(
        {"MEM0_API_KEY": "mem0-secret", "PROPERTYOPS_APP_ENV": "development"}
    )

    assert settings.top_k == 3
    assert settings.local_dir == "tmp/mem0"
    assert settings.telemetry_enabled is False
    assert settings.effective_scope_key() != b"mem0-secret"
    assert "mem0-secret" not in repr(settings)


def test_memory_scope_secret_is_required_in_production() -> None:
    with pytest.raises(ConfigurationError, match="SCOPE_SECRET"):
        MemorySettings.from_environment(
            {"MEM0_API_KEY": "mem0-secret", "PROPERTYOPS_APP_ENV": "production"}
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("MEM0_DIR", "../outside"),
        ("MEM0_TELEMETRY", "true"),
        ("PROPERTYOPS_MEMORY_TOP_K", "6"),
        ("PROPERTYOPS_MEMORY_SESSION_TTL_DAYS", "8"),
    ],
)
def test_invalid_memory_configuration_fails_clearly(
    field: str, value: str
) -> None:
    with pytest.raises(ConfigurationError, match="memory configuration"):
        MemorySettings.from_environment({"MEM0_API_KEY": "secret", field: value})
