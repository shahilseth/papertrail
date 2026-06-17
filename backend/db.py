"""Shared Neo4j driver helper for the retrieval backend."""

import os

from neo4j import GraphDatabase


def get_driver():
    return GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
    )
