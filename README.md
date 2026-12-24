# ClaimOracle

I kept needing the same thing in three different prototypes: a contract that could answer "is this public claim actually true?" without me trusting one server to decide. So I pulled that piece out on its own.

Many on-chain decisions hinge on facts that are public but not
deterministically machine-readable: *Did this page actually say X? Does
this deliverable match the brief? Is this policy still in force?* A
deterministic EVM contract cannot fetch and interpret web content, and a
single off-chain judge reintroduces exactly the trusted party the contract
was meant to remove.

ClaimOracle turns that judgment into a reusable on-chain primitive. Anyone
registers a plain-language claim together with (a) the adjudication
criteria and (b) 1–3 public evidence URLs agreed up front. Anyone can then
trigger resolution: GenLayer validators independently fetch the evidence
and judge the claim against the criteria under the equivalence principle.
The verdict — exactly one of `SUPPORTED` / `REFUTED` / `INCONCLUSIVE` — is
stored immutably with the claim, so any escrow, prediction market,
moderation-appeal flow, grant verifier, or reputation system can read it
and act on it.

## Live deployment (GenLayer Studio testnet)

- Contract: `0x37D8675c0d9630e59C8f7Ae52AEd1B552F604AB4`
- Explorer: https://explorer-studio.genlayer.com/address/0x37D8675c0d9630e59C8f7Ae52AEd1B552F604AB4
- Deploy tx: `0xf9e53cbb876725a4f8f1ad814b0c39a158b5cdbb1a59e146fdc3f5e6bd229dcb`
- Full verification record: [`deployment.json`](deployment.json)

Verified on-chain on 2026-12-24 (UTC):

| Claim | Statement (short) | Verdict | Resolve tx |
|---|---|---|---|
| 1 | example.com states the domain is for use in illustrative examples in documents | `SUPPORTED` | `0x546f6f58076aa1be27c658284a625d222c36ca754c6f688c7c02242541f53d67` |
| 2 | example.com is an online shoe store with prices and checkout | `REFUTED` | `0x118d2271a310a79c41b7cbcf538a44299cb25d6eeaf52b1bf0c4ea3ee4d1afca` |

Both resolutions were accepted by validator consensus, and `stats()`
reads back `{claims_registered: 2, claims_resolved: 2}`.

## Interface

### Writes

```python
register_claim(statement: str, criteria: str, evidence_urls: str) -> u256
```
Registers a claim and returns its id (sequential from 1).
- `statement`: the claim in plain language (≥ 10 chars).
- `criteria`: what counts as `SUPPORTED`, `REFUTED`, and `INCONCLUSIVE`
  (≥ 20 chars). Write this *before* resolution — it is pinned on-chain.
- `evidence_urls`: 1–3 `http(s)` URLs, newline- or comma-separated.

```python
resolve_claim(claim_id: u256) -> str   # "SUPPORTED" | "REFUTED" | "INCONCLUSIVE"
```
Anyone may call this on a pending claim. Validators render each evidence
page (`gl.nondet.web.render`), judge it with an LLM
(`gl.nondet.exec_prompt`) against the pinned criteria, and converge via
strict-equality consensus (`gl.eq_principle.strict_eq`) on the single
verdict word. A resolved claim is final and cannot be re-resolved.

### Views

```python
get_claim(claim_id: u256) -> dict   # full record incl. criteria + evidence
get_verdict(claim_id: u256) -> str  # "" while pending, else the verdict
list_claims() -> list               # every claim record
stats() -> dict                     # {claims_registered, claims_resolved}
```

## Usage example

With [genlayer-py](https://docs.genlayer.com/) against the deployed
contract:

```python
from genlayer_py import create_account, create_client, studionet

account = create_account()  # or your funded testnet account
client = create_client(chain=studionet, account=account)
ORACLE = "0x37D8675c0d9630e59C8f7Ae52AEd1B552F604AB4"

# 1. Register a claim with pinned criteria + evidence
tx = client.write_contract(
    address=ORACLE, function_name="register_claim", account=account,
    args=[
        "The vendor's refund page still offers a 30-day money-back guarantee.",
        "SUPPORTED if the evidence page offers refunds within 30 days of "
        "purchase. REFUTED if the window is shorter or refunds are refused. "
        "INCONCLUSIVE if the page does not mention refunds.",
        "https://vendor.example/refunds",
    ],
)
client.wait_for_transaction_receipt(tx, wait_until="decided")

# 2. Resolve it (anyone can trigger this)
tx = client.write_contract(
    address=ORACLE, function_name="resolve_claim", account=account, args=[3],
)
client.wait_for_transaction_receipt(tx, wait_until="decided")

# 3. Read the verdict — this is what integrating contracts/dApps consume
verdict = client.read_contract(
    address=ORACLE, function_name="get_verdict", args=[3]
)
# "SUPPORTED" -> release escrow; "REFUTED" -> refund buyer;
# "INCONCLUSIVE" -> escalate to humans instead of settling on a guess.
```

> Note: write calls may need explicit fee estimation depending on your
> genlayer-py version — see `scripts/deploy_and_verify.py` for the exact
> pattern used for the live deployment above.

## Design notes (the parts I argued with myself about)

- **One verdict word.** Validators' free-text reasoning would never match
  byte-for-byte, so the non-deterministic block returns only
  `SUPPORTED` / `REFUTED` / `INCONCLUSIVE`. That is what makes
  strict-equality consensus realistic, while the on-chain statement,
  criteria, and evidence URLs keep the decision auditable afterwards.
- **Evidence and criteria are pinned at registration.** The requester
  cannot swap sources after an unfavourable outcome, and resolvers judge
  against rules that were public before anyone resolved.
- **`INCONCLUSIVE` is first-class.** If the evidence does not settle the
  claim, validators are instructed to say so instead of guessing, so
  integrating contracts can refund or escalate rather than settle on a
  coin flip.
- **Permissionless resolution.** Neither side can stall a verdict by
  refusing to trigger it; a keeper, counterparty, or bystander can.

## Repository layout

```
contracts/claim_oracle.py     Intelligent Contract (Python, GenLayer SDK)
scripts/deploy_and_verify.py  Deploy to Studio testnet + on-chain verification
docs/SUBMISSION.md            GenLayer Portal submission notes
deployment.json               Live deployment + verification transactions
```

## Run it

```bash
pip install genlayer-py   # in your own environment
python scripts/deploy_and_verify.py            # fresh deployment + 2 claims
python scripts/deploy_and_verify.py --address 0x37D8675c0d9630e59C8f7Ae52AEd1B552F604AB4
```

The script reads the deployer key from `~/.genlayer-portal/agent-wallet.key`
(never printed) — adapt that path to your own testnet key. Studio testnet
only; no real funds.

## What I would build on it next

- Milestone escrows that release on `SUPPORTED` and refund on `REFUTED`.
- Prediction markets on qualitative, web-verifiable outcomes.
- Content-moderation and grant-report appeals with public criteria.
- Roadmap: multi-evidence weighting, appeal window with a second
  validator round, per-claim resolution bounties for keepers, and a
  Bradbury/mainnet deployment once available.

## License

MIT — see [`LICENSE`](LICENSE).
