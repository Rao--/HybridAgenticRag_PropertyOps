from propertyops_mentor.retrieval import build_smoke_chunks


def test_smoke_corpus_is_small_balanced_and_tenant_scoped() -> None:
    chunks = build_smoke_chunks()

    owners = [
        (chunk.metadata["organization_id"], chunk.metadata["property_id"])
        for chunk in chunks
    ]
    assert len(chunks) == 5
    assert owners.count(("northstar", "maple-grove")) == 3
    assert owners.count(("urbannest", "cedar-court")) == 2
    assert all(chunk.metadata["status"] == "approved" for chunk in chunks)
    assert all("chunk_id" in chunk.metadata for chunk in chunks)
    unit_chunks = [
        chunk for chunk in chunks if chunk.metadata["scope_level"] == "unit"
    ]
    assert {chunk.metadata["unit_id"] for chunk in unit_chunks} == {
        "unit-305",
        "unit-306",
        "unit-112",
    }
