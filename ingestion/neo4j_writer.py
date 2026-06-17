"""Neo4j constraints and batched writes for Phase 1 (citations only)."""

CONSTRAINTS = [
    "CREATE CONSTRAINT paper_id IF NOT EXISTS FOR (p:Paper) REQUIRE p.openalex_id IS UNIQUE",
    "CREATE CONSTRAINT author_id IF NOT EXISTS FOR (a:Author) REQUIRE a.openalex_id IS UNIQUE",
    "CREATE CONSTRAINT method_name IF NOT EXISTS FOR (m:Method) REQUIRE m.name IS UNIQUE",
]


def ensure_constraints(driver):
    with driver.session() as session:
        for constraint in CONSTRAINTS:
            session.run(constraint)


def write_papers(tx, papers):
    tx.run(
        """
        UNWIND $papers AS paper
        MERGE (p:Paper {openalex_id: paper.openalex_id})
        SET p.title = paper.title,
            p.year = paper.year,
            p.abstract = paper.abstract,
            p.arxiv_id = paper.arxiv_id,
            p.has_fulltext = paper.has_fulltext,
            p.cited_by_count = paper.cited_by_count
        """,
        papers=papers,
    )


def write_authors(tx, authors):
    tx.run(
        """
        UNWIND $authors AS author
        MERGE (a:Author {openalex_id: author.openalex_id})
        SET a.name = author.name,
            a.orcid = author.orcid
        """,
        authors=authors,
    )


def write_authored_by(tx, edges):
    tx.run(
        """
        UNWIND $edges AS edge
        MATCH (p:Paper {openalex_id: edge.paper_id}), (a:Author {openalex_id: edge.author_id})
        MERGE (p)-[:AUTHORED_BY]->(a)
        """,
        edges=edges,
    )


def write_cites(tx, edges):
    tx.run(
        """
        UNWIND $edges AS edge
        MATCH (p:Paper {openalex_id: edge.from_id}), (q:Paper {openalex_id: edge.to_id})
        MERGE (p)-[:CITES]->(q)
        """,
        edges=edges,
    )


def write_embeddings(tx, embeddings):
    tx.run(
        """
        UNWIND $embeddings AS item
        MATCH (p:Paper {openalex_id: item.openalex_id})
        SET p.embedding = item.embedding
        """,
        embeddings=embeddings,
    )


def write_methods(tx, edges):
    """Write Method nodes + MENTIONS_METHOD edges (low-confidence, LLM-derived tier).

    Each edge: {paper_id, method_name, canonical, confidence}.
    """
    tx.run(
        """
        UNWIND $edges AS edge
        MERGE (m:Method {name: edge.method_name})
        SET m.canonical = edge.canonical
        WITH m, edge
        MATCH (p:Paper {openalex_id: edge.paper_id})
        MERGE (p)-[r:MENTIONS_METHOD]->(m)
        SET r.source = 'llm', r.confidence = edge.confidence
        """,
        edges=edges,
    )


def get_method_counts(driver):
    with driver.session() as session:
        return {
            "methods": session.run("MATCH (m:Method) RETURN count(m) AS c").single()["c"],
            "mentions_method": session.run(
                "MATCH ()-[r:MENTIONS_METHOD]->() RETURN count(r) AS c"
            ).single()["c"],
        }


def create_vector_index(driver, dimension):
    with driver.session() as session:
        session.run(
            f"""
            CREATE VECTOR INDEX paper_embedding IF NOT EXISTS
            FOR (p:Paper) ON (p.embedding)
            OPTIONS {{ indexConfig: {{
                `vector.dimensions`: {dimension},
                `vector.similarity_function`: 'cosine'
            }} }}
            """
        )


def get_embedding_counts(driver, dimension):
    with driver.session() as session:
        total = session.run("MATCH (p:Paper) RETURN count(p) AS c").single()["c"]
        with_embedding = session.run(
            "MATCH (p:Paper) WHERE p.embedding IS NOT NULL "
            "AND size(p.embedding) = $dim RETURN count(p) AS c",
            dim=dimension,
        ).single()["c"]
        without_embedding = session.run(
            "MATCH (p:Paper) WHERE p.embedding IS NULL RETURN count(p) AS c"
        ).single()["c"]
        return {
            "total": total,
            "with_embedding": with_embedding,
            "without_embedding": without_embedding,
        }


def get_counts(driver):
    with driver.session() as session:
        return {
            "papers": session.run("MATCH (p:Paper) RETURN count(p) AS c").single()["c"],
            "authors": session.run("MATCH (a:Author) RETURN count(a) AS c").single()["c"],
            "cites": session.run("MATCH ()-[r:CITES]->() RETURN count(r) AS c").single()["c"],
            "authored_by": session.run(
                "MATCH ()-[r:AUTHORED_BY]->() RETURN count(r) AS c"
            ).single()["c"],
        }
