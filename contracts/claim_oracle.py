# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ClaimOracle — a reusable subjective-fact oracle for GenLayer.

Problem: many on-chain decisions hinge on facts that are public but not
machine-readable in a deterministic way: "Did this article actually report
X?", "Does this page still offer the promised refund policy?", "Was the
delivered work what the brief asked for?". A deterministic contract cannot
fetch and interpret web content; a single off-chain judge is a trusted
party that can be wrong, biased, or captured.

ClaimOracle turns that judgment into a reusable on-chain primitive:

1. Anyone registers a claim: a plain-language statement, the adjudication
   criteria (what counts as supported / refuted / inconclusive), and 1-3
   public evidence URLs that both sides accept up front as sources.
2. Anyone triggers resolution. GenLayer validators independently fetch the
   evidence pages and use an LLM to judge the claim against the criteria,
   under the equivalence principle.
3. The verdict — exactly one of SUPPORTED / REFUTED / INCONCLUSIVE — is
   stored immutably with the claim, criteria and evidence, so any dApp,
   escrow, prediction market or reputation system can read it via
   `get_verdict(claim_id)` / `get_claim(claim_id)` and act on it.

Design choices that make consensus realistic:
- The non-deterministic block returns ONLY one of three fixed verdict
  words, so strict-equality consensus (gl.eq_principle.strict_eq) can
  converge even though validators' LLM phrasing would differ.
- Evidence is pinned at registration time: the requester cannot swap
  sources after seeing an unfavourable resolution, and the criteria are
  public before anyone resolves.
- INCONCLUSIVE is a first-class outcome: if the evidence does not settle
  the claim, validators are instructed to say so instead of guessing,
  which lets integrating contracts refund / escalate rather than settle
  on a coin flip.

Typical integrations: milestone escrows ("the deliverable page shows the
agreed features"), prediction markets on qualitative outcomes, content
moderation appeals, grant-report verification, SLA / policy compliance
checks that are not tied to a single status page.
"""

from dataclasses import dataclass

from genlayer import *


@allow_storage
@dataclass
class Claim:
    id: u256
    requester: Address
    statement: str
    criteria: str
    evidence_urls: str  # newline-separated, 1-3 http(s) URLs
    status: str  # "pending" | "resolved"
    verdict: str  # "" | "SUPPORTED" | "REFUTED" | "INCONCLUSIVE"
    created_at: str
    resolved_at: str


def _parse_urls(raw: str) -> list:
    parts = []
    for chunk in raw.replace(",", "\n").split("\n"):
        url = chunk.strip()
        if url:
            parts.append(url)
    return parts


class ClaimOracle(gl.Contract):
    claims: TreeMap[u256, Claim]
    next_id: u256
    total_resolved: u256

    def __init__(self):
        self.next_id = u256(1)
        self.total_resolved = u256(0)

    # ------------------------------------------------------------------
    # Register a claim. evidence_urls: 1-3 URLs separated by newlines
    # (commas also accepted). Returns the new claim id.
    # ------------------------------------------------------------------
    @gl.public.write
    def register_claim(
        self,
        statement: str,
        criteria: str,
        evidence_urls: str,
    ) -> u256:
        if len(statement.strip()) < 10:
            raise Exception("statement must describe the claim in plain language")
        if len(criteria.strip()) < 20:
            raise Exception(
                "criteria must explain what counts as SUPPORTED, REFUTED "
                "and INCONCLUSIVE"
            )
        urls = _parse_urls(evidence_urls)
        if len(urls) < 1 or len(urls) > 3:
            raise Exception("provide between 1 and 3 evidence URLs")
        for url in urls:
            if not (url.startswith("https://") or url.startswith("http://")):
                raise Exception("every evidence URL must be an http(s) URL")

        claim_id = self.next_id
        self.next_id = u256(int(self.next_id) + 1)
        self.claims[claim_id] = Claim(
            id=claim_id,
            requester=gl.message.sender_address,
            statement=statement,
            criteria=criteria,
            evidence_urls="\n".join(urls),
            status="pending",
            verdict="",
            created_at=str(gl.message_raw["datetime"]),
            resolved_at="",
        )
        return claim_id

    # ------------------------------------------------------------------
    # Resolve a pending claim. Validators fetch every evidence page and
    # judge the statement against the pinned criteria. The verdict word
    # is the only non-deterministic output, so strict_eq can converge.
    # ------------------------------------------------------------------
    @gl.public.write
    def resolve_claim(self, claim_id: u256) -> str:
        if claim_id not in self.claims:
            raise Exception("claim not found")
        claim = self.claims[claim_id]
        if claim.status != "pending":
            raise Exception("claim is already resolved")

        statement = claim.statement
        criteria = claim.criteria
        urls = _parse_urls(claim.evidence_urls)

        def judge() -> str:
            evidence_blocks = []
            for url in urls:
                page = gl.nondet.web.render(url, mode="text")
                evidence_blocks.append(
                    f"--- Evidence from {url} ---\n{page[:8000]}"
                )
            evidence = "\n\n".join(evidence_blocks)
            task = f"""You are an impartial fact adjudicator.

Claim to adjudicate:
{statement}

Adjudication criteria agreed in advance:
{criteria}

Public evidence:
{evidence}

Decide, using ONLY the evidence above:
- SUPPORTED if the evidence clearly shows the claim is true under the criteria.
- REFUTED if the evidence clearly shows the claim is false under the criteria.
- INCONCLUSIVE if the evidence does not settle the claim either way.

Do not guess. If the evidence is missing, ambiguous, or off-topic, the
answer is INCONCLUSIVE.

Respond with exactly one word: SUPPORTED, REFUTED, or INCONCLUSIVE.
No other text."""
            answer = str(gl.nondet.exec_prompt(task)).upper()
            if "INCONCLUSIVE" in answer:
                return "INCONCLUSIVE"
            if "REFUTED" in answer:
                return "REFUTED"
            if "SUPPORTED" in answer:
                return "SUPPORTED"
            return "INCONCLUSIVE"

        verdict = gl.eq_principle.strict_eq(judge)

        claim.status = "resolved"
        claim.verdict = verdict
        claim.resolved_at = str(gl.message_raw["datetime"])
        self.claims[claim_id] = claim
        self.total_resolved = u256(int(self.total_resolved) + 1)
        return verdict

    # ------------------------------------------------------------------
    # Views — the integration surface for other contracts and dApps.
    # ------------------------------------------------------------------
    @gl.public.view
    def get_claim(self, claim_id: u256) -> dict:
        if claim_id not in self.claims:
            raise Exception("claim not found")
        c = self.claims[claim_id]
        return {
            "id": int(c.id),
            "requester": c.requester.as_hex,
            "statement": c.statement,
            "criteria": c.criteria,
            "evidence_urls": c.evidence_urls.split("\n"),
            "status": c.status,
            "verdict": c.verdict,
            "created_at": c.created_at,
            "resolved_at": c.resolved_at,
        }

    @gl.public.view
    def get_verdict(self, claim_id: u256) -> str:
        """Convenience view: '' while pending, else the final verdict."""
        if claim_id not in self.claims:
            raise Exception("claim not found")
        return self.claims[claim_id].verdict

    @gl.public.view
    def list_claims(self) -> list:
        return [self.get_claim(claim_id) for claim_id in self.claims.keys()]

    @gl.public.view
    def stats(self) -> dict:
        return {
            "claims_registered": int(self.next_id) - 1,
            "claims_resolved": int(self.total_resolved),
        }
