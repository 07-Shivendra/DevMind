from typing import Any

from neo4j import AsyncGraphDatabase

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class GraphService:
    """Module 5 (Knowledge Graph).

    Schema (labels and relationships):

        (:Repository {id})
        (:Commit {sha, message, author})-[:BELONGS_TO]->(:Repository)
        (:PullRequest {number, title})-[:BELONGS_TO]->(:Repository)
        (:PullRequest)-[:INTRODUCED_BY]->(:Commit)   -- PR merge commit link
        (:Deployment {id, status, environment})-[:DEPLOYED_TO]->(:Repository)
        (:Deployment)-[:DEPLOYS]->(:Commit)
        (:Service {name})-[:DEFINED_IN]->(:Repository)
        (:Service)-[:DEPENDS_ON]->(:Service)          -- from ingested traces (Phase 4)
        (:Incident {id, title})-[:CAUSED_BY]->(:Commit)
        (:Incident)-[:AFFECTED]->(:Service)

    Why Neo4j over a relational adjacency table: blast-radius queries are
    variable-depth graph traversals ("everything downstream of Service X,
    N hops out") which Cypher expresses directly (`-[:DEPENDS_ON*1..3]->`)
    without recursive CTEs, and traversal performance doesn't degrade with
    graph size the way a recursive SQL join does.
    """

    def __init__(self):
        self._driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
        )

    async def close(self) -> None:
        await self._driver.close()

    async def ensure_constraints(self) -> None:
        constraints = [
            "CREATE CONSTRAINT commit_sha IF NOT EXISTS FOR (c:Commit) REQUIRE c.sha IS UNIQUE",
            "CREATE CONSTRAINT repo_id IF NOT EXISTS FOR (r:Repository) REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT service_name IF NOT EXISTS FOR (s:Service) REQUIRE s.name IS UNIQUE",
            "CREATE CONSTRAINT pr_key IF NOT EXISTS FOR (p:PullRequest) REQUIRE (p.repository_id, p.number) IS UNIQUE",
        ]
        async with self._driver.session() as session:
            for stmt in constraints:
                await session.run(stmt)

    async def upsert_repository(self, repository_id: str, full_name: str) -> None:
        async with self._driver.session() as session:
            await session.run(
                "MERGE (r:Repository {id: $id}) SET r.full_name = $full_name",
                id=repository_id,
                full_name=full_name,
            )

    async def upsert_commits(self, repository_id: str, commits: list[dict[str, Any]]) -> None:
        """`commits`: [{sha, message, author}, ...]"""
        async with self._driver.session() as session:
            await session.run(
                """
                UNWIND $commits AS c
                MERGE (commit:Commit {sha: c.sha})
                SET commit.message = c.message, commit.author = c.author
                WITH commit
                MATCH (r:Repository {id: $repository_id})
                MERGE (commit)-[:BELONGS_TO]->(r)
                """,
                commits=commits,
                repository_id=repository_id,
            )

    async def upsert_pull_requests(self, repository_id: str, prs: list[dict[str, Any]]) -> None:
        """`prs`: [{number, title, merge_commit_sha}, ...]"""
        async with self._driver.session() as session:
            await session.run(
                """
                UNWIND $prs AS p
                MERGE (pr:PullRequest {repository_id: $repository_id, number: p.number})
                SET pr.title = p.title
                WITH pr, p
                MATCH (r:Repository {id: $repository_id})
                MERGE (pr)-[:BELONGS_TO]->(r)
                WITH pr, p
                OPTIONAL MATCH (c:Commit {sha: p.merge_commit_sha})
                FOREACH (_ IN CASE WHEN c IS NOT NULL THEN [1] ELSE [] END |
                    MERGE (pr)-[:INTRODUCED_BY]->(c)
                )
                """,
                prs=prs,
                repository_id=repository_id,
            )

    async def upsert_service_dependency(self, from_service: str, to_service: str, repository_id: str) -> None:
        """Called by the telemetry ingestion pipeline (Phase 4) once traces
        reveal which services call which."""
        async with self._driver.session() as session:
            await session.run(
                """
                MERGE (a:Service {name: $from_service})
                MERGE (b:Service {name: $to_service})
                MERGE (a)-[:DEPENDS_ON]->(b)
                WITH a
                MATCH (r:Repository {id: $repository_id})
                MERGE (a)-[:DEFINED_IN]->(r)
                """,
                from_service=from_service,
                to_service=to_service,
                repository_id=repository_id,
            )

    async def upsert_deployment(
        self, deployment_id: str, repository_id: str, commit_sha: str, status: str, environment: str, deployed_at: str
    ) -> None:
        """Populates the Deployment node type referenced in the schema
        comment above. `status: "rolled_back"` is what lets a later Incident
        Agent (or a human) trace "which deployment caused this" by walking
        Deployment -> Commit and cross-referencing Incident -> CAUSED_BY -> Commit.
        """
        async with self._driver.session() as session:
            await session.run(
                """
                MERGE (d:Deployment {id: $deployment_id})
                SET d.status = $status, d.environment = $environment, d.deployed_at = $deployed_at
                WITH d
                MATCH (r:Repository {id: $repository_id})
                MERGE (d)-[:DEPLOYED_TO]->(r)
                WITH d
                OPTIONAL MATCH (c:Commit {sha: $commit_sha})
                FOREACH (_ IN CASE WHEN c IS NOT NULL THEN [1] ELSE [] END |
                    MERGE (d)-[:DEPLOYS]->(c)
                )
                """,
                deployment_id=deployment_id,
                repository_id=repository_id,
                commit_sha=commit_sha,
                status=status,
                environment=environment,
                deployed_at=deployed_at,
            )

    async def deployments_for_commit(self, commit_sha: str) -> list[dict[str, Any]]:
        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (d:Deployment)-[:DEPLOYS]->(c:Commit {sha: $commit_sha})
                RETURN d.id AS id, d.status AS status, d.environment AS environment, d.deployed_at AS deployed_at
                """,
                commit_sha=commit_sha,
            )
            return [record.data() async for record in result]

    async def link_incident(
        self, incident_id: str, title: str, service_name: str, commit_sha: str | None = None
    ) -> None:
        async with self._driver.session() as session:
            await session.run(
                """
                MERGE (i:Incident {id: $incident_id})
                SET i.title = $title
                WITH i
                MERGE (s:Service {name: $service_name})
                MERGE (i)-[:AFFECTED]->(s)
                WITH i
                OPTIONAL MATCH (c:Commit {sha: $commit_sha})
                FOREACH (_ IN CASE WHEN c IS NOT NULL THEN [1] ELSE [] END |
                    MERGE (i)-[:CAUSED_BY]->(c)
                )
                """,
                incident_id=incident_id,
                title=title,
                service_name=service_name,
                commit_sha=commit_sha,
            )

    async def top_services_by_risk(self, limit: int = 10) -> list[dict[str, Any]]:
        """Ranks every known Service by (dependent count + incident count) —
        the same signal `/impact/analyze`'s risk score uses, computed across
        all services at once for the dashboard's high-risk-services view.
        Kept as a single Cypher query rather than N calls to `blast_radius`
        so this scales with graph size, not with service count.
        """
        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (s:Service)
                OPTIONAL MATCH (dependent:Service)-[:DEPENDS_ON*1..3]->(s)
                WITH s, count(DISTINCT dependent) AS dependent_count
                OPTIONAL MATCH (i:Incident)-[:AFFECTED]->(s)
                WITH s, dependent_count, count(DISTINCT i) AS incident_count
                RETURN s.name AS service_name, dependent_count, incident_count
                ORDER BY (dependent_count + incident_count * 2) DESC
                LIMIT $limit
                """,
                limit=limit,
            )
            return [record.data() async for record in result]

    async def blast_radius(self, service_name: str, max_hops: int = 3) -> list[dict[str, Any]]:
        """Everything that transitively depends on `service_name` — i.e.
        what breaks if it goes down. This is the core query behind Module 9
        (Impact Analysis) and the "what happens if I remove this?" user story.
        """
        async with self._driver.session() as session:
            result = await session.run(
                f"""
                MATCH (target:Service {{name: $service_name}})
                MATCH path = (dependent:Service)-[:DEPENDS_ON*1..{max_hops}]->(target)
                RETURN DISTINCT dependent.name AS service, length(path) AS hops
                ORDER BY hops ASC
                """,
                service_name=service_name,
            )
            return [record.data() async for record in result]

    async def related_incidents(self, service_name: str) -> list[dict[str, Any]]:
        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (i:Incident)-[:AFFECTED]->(s:Service {name: $service_name})
                RETURN i.id AS incident_id, i.title AS title
                """,
                service_name=service_name,
            )
            return [record.data() async for record in result]

    async def service_call_graph(self, service_name: str) -> dict[str, list[str]]:
        """Direct (1-hop) upstream callers and downstream dependencies —
        the runtime call chain around a service, as opposed to
        `blast_radius`'s full transitive closure."""
        async with self._driver.session() as session:
            downstream = await session.run(
                "MATCH (s:Service {name: $name})-[:DEPENDS_ON]->(d:Service) RETURN d.name AS name",
                name=service_name,
            )
            upstream = await session.run(
                "MATCH (u:Service)-[:DEPENDS_ON]->(s:Service {name: $name}) RETURN u.name AS name",
                name=service_name,
            )
            return {
                "calls": [r["name"] async for r in downstream],
                "called_by": [r["name"] async for r in upstream],
            }

    async def commit_context(self, sha: str) -> dict[str, Any] | None:
        """Who introduced this, in what PR, in what repo — the answer to
        "who introduced this logic?" as a single traversal instead of three
        separate lookups."""
        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (c:Commit {sha: $sha})
                OPTIONAL MATCH (pr:PullRequest)-[:INTRODUCED_BY]->(c)
                OPTIONAL MATCH (c)-[:BELONGS_TO]->(r:Repository)
                RETURN c.author AS author, c.message AS message,
                       pr.number AS pr_number, pr.title AS pr_title,
                       r.full_name AS repository
                """,
                sha=sha,
            )
            record = await result.single()
            return record.data() if record else None
