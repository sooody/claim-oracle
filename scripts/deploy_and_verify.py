"""Deploy ClaimOracle to GenLayer Studio testnet and verify it on-chain.

Reads the agent wallet key from ~/.genlayer-portal/agent-wallet.key inside
this process only; the key is never printed. Testnet only, no real funds.

Usage:
  ~/.genlayer-portal/venv/bin/python scripts/deploy_and_verify.py
  ~/.genlayer-portal/venv/bin/python scripts/deploy_and_verify.py --address 0x...
"""
import argparse
import json
import os
import time

from genlayer_py import create_account, create_client, studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WALLET = "0x930874049b35bab688ae2d297dfdb399d7698f27"
OUT = os.path.join(ROOT, "deployment.json")


def save(data):
    with open(OUT, "w") as f:
        json.dump(data, f, indent=2)
    print(json.dumps(data, indent=2))


def fees_for(client, address, fn, account, args, value=0):
    est = client.estimate_transaction_fees_for_write(
        address=address, function_name=fn, account=account, args=args, value=value
    )
    fees = {
        "distribution": est["distribution"],
        "feeValue": est.get("feeValue", est.get("fee_value")),
    }
    alloc = est.get("messageAllocations") or est.get("message_allocations")
    if alloc:
        fees["messageAllocations"] = alloc
    return fees


def wait(client, tx_hash, label):
    print(f"{label}: tx {tx_hash}, waiting for decision...")
    for _ in range(40):
        try:
            tx = client.wait_for_transaction_receipt(
                tx_hash, wait_until="decided", interval=5000, retries=12
            )
            outcome = None
            if isinstance(tx, dict):
                outcome = tx.get("lifecycle", {}).get("outcome")
            print(f"{label}: decided outcome={outcome}")
            return tx
        except Exception as e:
            print(f"{label}: still pending ({type(e).__name__})")
            time.sleep(5)
    raise TimeoutError(label)


def call(client, account, address, fn, args):
    tx_hash = client.write_contract(
        address=address,
        function_name=fn,
        account=account,
        args=args,
        value=0,
        fees=fees_for(client, address, fn, account, args),
    )
    tx = wait(client, tx_hash, fn)
    return str(tx_hash), tx


def find_address(tx):
    if isinstance(tx, dict):
        for key in ("contract_address", "contractAddress", "recipient",
                    "to_address", "toAddress", "to"):
            val = tx.get(key)
            if isinstance(val, str) and val.startswith("0x") and len(val) == 42:
                return val
        for val in tx.values():
            found = find_address(val)
            if found:
                return found
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--address", default=None,
                        help="reuse an already-deployed contract")
    opts = parser.parse_args()

    with open(os.path.expanduser("~/.genlayer-portal/agent-wallet.key")) as f:
        account = create_account(f.read().strip())
    assert account.address.lower() == WALLET.lower(), account.address
    client = create_client(chain=studionet, account=account)
    print("deployer:", account.address)
    print("balance (wei):", client.get_balance(account.address))

    results = {"network": "GenLayer Studio (studionet)", "deployer": account.address}

    if opts.address:
        address = opts.address
        results["contract"] = address
    else:
        with open(os.path.join(ROOT, "contracts/claim_oracle.py")) as f:
            code = f.read()
        est = client.estimate_transaction_fees()
        fees = {
            "distribution": est["distribution"],
            "feeValue": est.get("feeValue", est.get("fee_value")),
        }
        deploy_tx = client.deploy_contract(
            code=code, account=account, args=[], fees=fees
        )
        results["deploy_tx"] = str(deploy_tx)
        tx = wait(client, deploy_tx, "deploy")
        print("deploy tx keys:", list(tx.keys()) if isinstance(tx, dict) else type(tx))
        print("deploy tx (truncated):", str(tx)[:3000])
        address = find_address(tx)
        if not address:
            save(results)
            raise SystemExit("could not extract contract address; see deploy tx above")
        results["contract"] = address
        results["explorer"] = (
            f"https://explorer-studio.genlayer.com/address/{address}"
        )
        save(results)
    print("contract:", address)

    claims = [
        (
            "supported",
            "The page at example.com states that the domain is for use in "
            "illustrative examples in documents.",
            "SUPPORTED if the evidence page contains wording to the effect "
            "that the domain is for use in illustrative examples in "
            "documents. REFUTED if the page states a different purpose or "
            "denies this. INCONCLUSIVE if the page does not mention the "
            "domain's purpose at all.",
            "https://example.com/",
        ),
        (
            "refuted",
            "The page at example.com is an online store that sells shoes "
            "with listed prices and a checkout flow.",
            "SUPPORTED if the evidence shows shoe products, prices, or a "
            "checkout flow. REFUTED if the page is a simple informational "
            "placeholder with no store, products, prices, or checkout. "
            "INCONCLUSIVE if the evidence does not show the page content.",
            "https://example.com/",
        ),
    ]

    for label, statement, criteria, url in claims:
        tx_hash, _ = call(
            client, account, address, "register_claim",
            [statement, criteria, url],
        )
        results[f"register_{label}_tx"] = tx_hash
        save(results)
        # claim ids are sequential from 1 in registration order
        claim_id = 1 if label == "supported" else 2
        print(f"claim {claim_id} registered:",
              client.read_contract(address=address, function_name="get_claim",
                                   args=[claim_id]))
        tx_hash, _ = call(client, account, address, "resolve_claim", [claim_id])
        results[f"resolve_{label}_tx"] = tx_hash
        claim = client.read_contract(address=address,
                                     function_name="get_claim", args=[claim_id])
        print(f"claim {claim_id} after resolve:", claim)
        results[f"claim_{claim_id}_verdict"] = claim.get("verdict")
        save(results)

    results["stats"] = client.read_contract(
        address=address, function_name="stats", args=[]
    )
    save(results)


if __name__ == "__main__":
    main()
