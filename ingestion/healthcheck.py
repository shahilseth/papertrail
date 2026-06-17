"""Phase 0 gate: confirm Neo4j Aura and Groq are both reachable.

Run with: python -m ingestion.healthcheck
"""

import os
import sys

from dotenv import load_dotenv
from neo4j import GraphDatabase
import groq


def check_neo4j() -> bool:
    uri = os.environ.get("NEO4J_URI")
    user = os.environ.get("NEO4J_USER")
    password = os.environ.get("NEO4J_PASSWORD")

    if not all([uri, user, password]):
        print("NEO4J: FAIL - missing NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD in .env")
        return False

    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        with driver.session() as session:
            record = session.run(
                "CALL dbms.components() YIELD name, versions, edition "
                "RETURN name, versions[0] AS version, edition LIMIT 1"
            ).single()
        driver.close()
        print(f"NEO4J: OK - {record['name']} {record['version']} ({record['edition']})")
        return True
    except Exception as exc:
        print(f"NEO4J: FAIL - {exc}")
        return False


def check_groq() -> bool:
    api_key = os.environ.get("GROQ_API_KEY")

    if not api_key:
        print("GROQ: FAIL - missing GROQ_API_KEY in .env")
        return False

    try:
        client = groq.Groq(api_key=api_key)
        models = client.models.list()
        model_ids = [m.id for m in models.data[:3]]
        print(f"GROQ: OK - groq-python {groq.__version__}, sample models: {model_ids}")
        return True
    except Exception as exc:
        print(f"GROQ: FAIL - {exc}")
        return False


def main() -> int:
    load_dotenv()

    neo4j_ok = check_neo4j()
    groq_ok = check_groq()

    if neo4j_ok and groq_ok:
        print("\nHEALTHCHECK: PASS")
        return 0

    print("\nHEALTHCHECK: FAIL")
    return 1


if __name__ == "__main__":
    sys.exit(main())
