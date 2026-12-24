# Portal submission notes — ClaimOracle (Intelligent Contracts)

## Name
ClaimOracle — a reusable subjective-fact oracle

## What it is
ClaimOracle is a standalone, reusable Intelligent Contract that adjudicates
plain-language claims against public web evidence under GenLayer validator
consensus. Anyone registers a claim with (a) adjudication criteria stating
what counts as SUPPORTED / REFUTED / INCONCLUSIVE and (b) 1–3 evidence
URLs pinned up front. Anyone can then trigger resolution: validators fetch
the evidence pages, judge the claim against the criteria with an LLM, and
converge on a single verdict word via strict-equality consensus
(`gl.eq_principle.strict_eq`). The verdict is stored immutably with the
claim, criteria, and evidence, so other contracts and dApps can consume it
through `get_verdict(claim_id)` / `get_claim(claim_id)`.

## Problem it solves
Escrows, prediction markets, moderation appeals, grant verification, and
policy-compliance checks all depend on facts that are public but subjective
or written in natural language. Deterministic contracts cannot fetch and
interpret web content; a single off-chain judge is a trusted party that
can be wrong, biased, or captured. ClaimOracle makes the judgment itself
consensus-based and reusable, instead of every project re-implementing its
own ad-hoc judge.

## Why this needs GenLayer
The entire value is the non-deterministic block: live web fetching
(`gl.nondet.web.render`) plus LLM adjudication (`gl.nondet.exec_prompt`)
under the equivalence principle. The contract is deliberately designed so
consensus can converge — the non-deterministic output is exactly one of
three verdict words — while INCONCLUSIVE gives integrating contracts a
safe "escalate, don't guess" outcome. Remove GenLayer and the component
collapses back to a trusted oracle.

## Interface
- `register_claim(statement, criteria, evidence_urls) -> claim_id`
- `resolve_claim(claim_id) -> "SUPPORTED" | "REFUTED" | "INCONCLUSIVE"`
- Views: `get_claim(id)`, `get_verdict(id)`, `list_claims()`, `stats()`

Full interface docs and a usage example are in the repository README.

## Live deployment & verification (GenLayer Studio testnet)
- Contract: `0x37D8675c0d9630e59C8f7Ae52AEd1B552F604AB4`
- Explorer: https://explorer-studio.genlayer.com/address/0x37D8675c0d9630e59C8f7Ae52AEd1B552F604AB4
- Deploy tx: `0xf9e53cbb876725a4f8f1ad814b0c39a158b5cdbb1a59e146fdc3f5e6bd229dcb`
- Claim 1 (true statement about example.com) resolved `SUPPORTED`:
  register `0x25d3173b38e9eaac8ad1232572d2b4971f692a277bce2ba3694c418f834f176b`,
  resolve `0x546f6f58076aa1be27c658284a625d222c36ca754c6f688c7c02242541f53d67`
- Claim 2 (false statement about example.com) resolved `REFUTED`:
  register `0xa9d3d2a5ec7307d05e7e631bf686040028da692f1a5819cd5be5f0cfb405f198`,
  resolve `0x118d2271a310a79c41b7cbcf538a44299cb25d6eeaf52b1bf0c4ea3ee4d1afca`
- Read-back after verification: `stats() = {claims_registered: 2,
  claims_resolved: 2}` (see `deployment.json` in the repo).

## How to reuse it
Deploy `contracts/claim_oracle.py` as-is, or point your dApp at the live
Studio deployment. Register a claim with explicit criteria and evidence,
resolve it, then branch on `get_verdict(id)`: release escrow on SUPPORTED,
refund on REFUTED, escalate on INCONCLUSIVE. A complete genlayer-py
example is in the README; `scripts/deploy_and_verify.py` reproduces the
deployment and both verification claims end to end.

## Suggested repository
- Repository: https://github.com/sooody/claim-oracle
- Description: "Reusable subjective-fact oracle for GenLayer Intelligent
  Contracts — consensus verdicts (SUPPORTED / REFUTED / INCONCLUSIVE) on
  plain-language claims judged against public web evidence."
- Topics: `genlayer`, `intelligent-contracts`, `oracle`, `llm-consensus`

## Roadmap
Multi-evidence weighting, appeal round with a second validator set,
keeper bounties for resolution, typed integration helpers for escrow and
prediction-market contracts, Bradbury/mainnet deployment.
