import networkx as nx
import pytest

from prcrew.context.codegraph import CodeGraph
from prcrew.context.retrieval import GraphRetriever, personalized_pagerank


@pytest.fixture(scope="module")
def graph(target_repo):
    return CodeGraph.build(target_repo)


def test_graph_has_code_tests_and_fixtures(graph):
    stats = graph.stats()
    assert stats["nodes"] > 100 and stats["edges"] > 200
    for kind in ("module", "class", "method", "test", "fixture"):
        assert stats.get(f"nodes.{kind}", 0) > 0, kind
    for relation in ("contains", "imports", "calls", "tests"):
        assert stats.get(f"edges.{relation}", 0) > 0, relation


def test_resolve_and_tests_for(graph):
    nodes = graph.resolve("TaskRunner.run")
    assert nodes and "runner" in nodes[0]
    assert graph.tests_for(nodes[0]), "the runner must be linked to at least one test"


def test_notes_are_attached_to_symbols(tmp_path, target_repo):
    g = CodeGraph.build(target_repo)  # fresh graph: notes mutate it
    g.add_note("retry loop is off by one", about=["TaskRunner"], author="coder")
    assert [(a, t) for _, a, t in g.notes(about="TaskRunner")] == [("coder", "retry loop is off by one")]
    assert g.notes(about="parse_workflow") == []


def test_retrieval_ranks_the_seed_neighbourhood_first(graph):
    retriever = GraphRetriever(graph)
    ranked = [n for n, _ in retriever.rank(retriever.seeds(["retries", "TaskRunner"]), limit=5)]
    assert any("runner" in n for n in ranked)


def test_personalized_pagerank_restarts_at_the_seed():
    g = nx.Graph()
    g.add_edges_from([("a", "b"), ("b", "c"), ("c", "d"), ("d", "e")], weight=1.0)
    scores = personalized_pagerank(g, {"a": 1.0})
    assert abs(sum(scores.values()) - 1.0) < 1e-6
    assert scores["a"] > scores["c"] > scores["e"]


def test_context_block_respects_the_token_budget(graph):
    block = GraphRetriever(graph).context_block(["cache", "invalidate"], token_budget=400)
    assert block.startswith("<code_graph>") and block.endswith("</code_graph>")
    assert len(block) // 4 <= 520  # budget + the imports footer
