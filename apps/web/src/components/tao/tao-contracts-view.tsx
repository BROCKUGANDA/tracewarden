"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ExternalLink, ShieldCheck, ShieldAlert, Wallet } from "lucide-react";
import { SectionTitle } from "@/components/data/page-header";
import { liveRequest } from "@/lib/live";
import { useApiStatus } from "@/lib/use-api";

type ContractEntry = { key: string; name: string; kind: string; address: string; verified: boolean };
type ContractsResp = { chain_id: number; explorer: string; contracts: ContractEntry[] };
type BuiltTx = { label: string; to: string; value_wei: string; data: string; gas_estimate: string | null };
type BuildResp = { action: string; chain_id: number; transactions: BuiltTx[] };
type LogLine = { label: string; hash?: string; error?: string };

type Eip1193 = { request: (args: { method: string; params?: unknown }) => Promise<unknown> };

const CHAINS = {
  945: {
    chainId: "0x3b1",
    chainName: "Subtensor EVM Testnet",
    nativeCurrency: { name: "TAO", symbol: "TAO", decimals: 18 },
    rpcUrls: ["https://test.chain.opentensor.ai"],
    blockExplorerUrls: ["https://evm-testscan.dev.opentensor.ai"],
  },
  964: {
    chainId: "0x3c4",
    chainName: "Subtensor EVM",
    nativeCurrency: { name: "TAO", symbol: "TAO", decimals: 18 },
    rpcUrls: ["https://lite.chain.opentensor.ai"],
    blockExplorerUrls: ["https://evm.tao.app"],
  },
} as const;

function ethereum(): Eip1193 | undefined {
  return (window as unknown as { ethereum?: Eip1193 }).ethereum;
}

function fmtUnits(wei: string | null | undefined, decimals: number): string {
  if (wei === null || wei === undefined) return "—";
  try {
    const neg = wei.startsWith("-");
    const digits = (neg ? wei.slice(1) : wei).padStart(decimals + 1, "0");
    const whole = digits.slice(0, digits.length - decimals) || "0";
    const frac = digits.slice(digits.length - decimals).replace(/0+$/, "");
    return `${neg ? "-" : ""}${whole}${frac ? `.${frac}` : ""}`;
  } catch {
    return wei;
  }
}

const inputCls =
  "w-full rounded-md border border-hairline bg-obsidian-900 px-2.5 py-1.5 font-mono text-[12px] text-foreground placeholder:text-muted/60";
const labelCls = "mb-1 block text-[10.5px] font-medium uppercase tracking-wide text-muted";
const btnCls =
  "inline-flex items-center gap-1.5 rounded-md border border-hairline bg-obsidian-800 px-3 py-1.5 text-[12px] font-medium text-foreground transition hover:border-signal/60 disabled:cursor-not-allowed disabled:opacity-50";

export function TaoContractsView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const netuidSeeded = useRef(false);
  const [chainId, setChainId] = useState<945 | 964>(945);
  const [contracts, setContracts] = useState<ContractEntry[]>([]);
  const [explorer, setExplorer] = useState("");
  const [contractsError, setContractsError] = useState<string | null>(null);
  const [wallet, setWallet] = useState<string | null>(null);
  const [walletError, setWalletError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [log, setLog] = useState<LogLine[]>([]);

  const [balAddress, setBalAddress] = useState("");
  const [balNetuid, setBalNetuid] = useState("");
  const [balHotkey, setBalHotkey] = useState("");
  const [balances, setBalances] = useState<Record<string, unknown> | null>(null);
  const [balError, setBalError] = useState<string | null>(null);

  const [wrapAmt, setWrapAmt] = useState("0.01");
  const [unwrapAmt, setUnwrapAmt] = useState("0.005");
  const [stakeHotkey, setStakeHotkey] = useState("");
  const [stakeNetuid, setStakeNetuid] = useState("");
  const [stakeAmt, setStakeAmt] = useState("0.01");
  const [unstakeAlpha, setUnstakeAlpha] = useState("");
  const [bridgeDest, setBridgeDest] = useState("");
  const [bridgeAmt, setBridgeAmt] = useState("0.001");
  const [subAmt, setSubAmt] = useState("0.02");

  const loadContracts = useCallback(async (chain: number) => {
    setContractsError(null);
    try {
      const resp = await liveRequest<ContractsResp>(`/v1/tao/contracts?chain_id=${chain}`);
      setContracts(resp.contracts);
      setExplorer(resp.explorer);
    } catch (err) {
      setContractsError(err instanceof Error ? err.message : String(err));
      setContracts([]);
    }
  }, []);

  useEffect(() => {
    if (!live) {
      setContracts([]);
      return;
    }
    void loadContracts(chainId);
    if (!netuidSeeded.current) {
      netuidSeeded.current = true;
      liveRequest<{ netuid: number }>("/v1/subnet/overview")
        .then((o) => {
          if (typeof o.netuid === "number") {
            setBalNetuid((v) => v || String(o.netuid));
            setStakeNetuid((v) => v || String(o.netuid));
          }
        })
        .catch(() => {
          /* overview unavailable: netuid fields stay empty ("not configured") */
        });
    }
  }, [chainId, loadContracts, live]);

  const pushLog = (line: LogLine) => setLog((prev) => [line, ...prev].slice(0, 12));

  async function ensureChain(): Promise<void> {
    const eth = ethereum();
    if (!eth) throw new Error("No EVM wallet found (window.ethereum). Install MetaMask or connect a compatible wallet.");
    const target = CHAINS[chainId];
    try {
      await eth.request({ method: "wallet_switchEthereumChain", params: [{ chainId: target.chainId }] });
    } catch (err) {
      const code = (err as { code?: number }).code;
      if (code === 4902) {
        await eth.request({ method: "wallet_addEthereumChain", params: [target] });
      } else {
        throw err;
      }
    }
  }

  async function connectWallet(): Promise<void> {
    setWalletError(null);
    try {
      const eth = ethereum();
      if (!eth) throw new Error("No EVM wallet found (window.ethereum).");
      await ensureChain();
      const accounts = (await eth.request({ method: "eth_requestAccounts" })) as string[];
      const acct = accounts?.[0] ?? null;
      if (!acct) throw new Error("Wallet returned no accounts.");
      setWallet(acct);
      if (!balAddress) setBalAddress(acct);
    } catch (err) {
      setWalletError(err instanceof Error ? err.message : String(err));
    }
  }

  async function runAction(action: string, params: Record<string, unknown>, label: string): Promise<void> {
    const eth = ethereum();
    if (!eth || !wallet) return;
    setBusy(label);
    try {
      await ensureChain();
      const built = await liveRequest<BuildResp>("/v1/tao/tx-builder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, chain_id: chainId, from_address: wallet, params }),
      });
      for (const tx of built.transactions) {
        const value = `0x${BigInt(tx.value_wei).toString(16)}`;
        const hash = (await eth.request({
          method: "eth_sendTransaction",
          params: [{ from: wallet, to: tx.to, value, data: tx.data }],
        })) as string;
        pushLog({ label: tx.label, hash });
      }
    } catch (err) {
      pushLog({ label, error: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(null);
    }
  }

  async function loadBalances(): Promise<void> {
    setBalError(null);
    try {
      const qs = new URLSearchParams({ address: balAddress, chain_id: String(chainId), netuid: balNetuid });
      if (balHotkey.trim()) qs.set("hotkey_hex", balHotkey.trim());
      const resp = await liveRequest<Record<string, unknown>>(`/v1/tao/balances?${qs.toString()}`);
      setBalances(resp);
    } catch (err) {
      setBalError(err instanceof Error ? err.message : String(err));
      setBalances(null);
    }
  }

  const explorerBase = explorer || CHAINS[chainId].blockExplorerUrls[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <div className="inline-flex overflow-hidden rounded-md border border-hairline">
          {([945, 964] as const).map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setChainId(c)}
              className={`px-3 py-1.5 text-[12px] font-medium ${chainId === c ? "bg-obsidian-800 text-foreground" : "text-muted hover:text-foreground"}`}
            >
              {c === 945 ? "Testnet 945" : "Mainnet 964"}
            </button>
          ))}
        </div>
        <button type="button" className={btnCls} onClick={() => void connectWallet()}>
          <Wallet className="h-3.5 w-3.5" aria-hidden />
          {wallet ? `Connected ${wallet.slice(0, 6)}…${wallet.slice(-4)}` : "Connect wallet"}
        </button>
        {walletError && <span className="text-[12px] text-[color:var(--semantic-critical)]">{walletError}</span>}
        <span className="text-[11px] text-muted">
          The wallet signs every transaction. The API only builds unsigned payloads and never holds keys.
        </span>
      </div>

      <section>
        <SectionTitle hint={`${contracts.length} deployed on chain ${chainId}`}>
          {`Contracts — ${chainId === 945 ? "Subtensor EVM Testnet (945)" : "Bittensor EVM Mainnet (964)"}`}
        </SectionTitle>
        {contractsError && <p className="text-[12px] text-[color:var(--semantic-critical)]">{contractsError}</p>}
        {contracts.length === 0 && !contractsError && (
          <p className="text-[12px] text-muted">
            {chainId === 964
              ? "No contracts deployed on 964 yet — mainnet deployment happens when the subnet registration lock (≥τ237) is funded."
              : "Loading contracts…"}
          </p>
        )}
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {contracts.map((c) => (
            <div key={c.key} className="rounded-lg border border-hairline bg-obsidian-900/60 p-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[13px] font-medium text-foreground">{c.name}</p>
                  <p className="text-[10.5px] uppercase tracking-wide text-muted">{c.kind}</p>
                </div>
                {c.verified ? (
                  <span className="inline-flex items-center gap-1 rounded-sm border border-[color:var(--semantic-verified)]/40 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-[color:var(--semantic-verified)]">
                    <ShieldCheck className="h-3 w-3" aria-hidden /> Verified
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-sm border border-hairline px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-muted">
                    <ShieldAlert className="h-3 w-3" aria-hidden /> Unverified
                  </span>
                )}
              </div>
              <a
                className="mt-2 inline-flex items-center gap-1 font-mono text-[11px] text-signal hover:underline"
                href={`${explorerBase}/address/${c.address}`}
                target="_blank"
                rel="noreferrer"
              >
                {c.address}
                <ExternalLink className="h-3 w-3" aria-hidden />
              </a>
              <p className="mt-1 text-[10.5px] text-muted">Verified = deployed bytecode hash matches audited source (see AUDIT.md).</p>
            </div>
          ))}
        </div>
      </section>

      <section>
        <SectionTitle hint="Live eth_call reads via the API RPC reader">Balances &amp; stake</SectionTitle>
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="sm:col-span-2">
            <label className={labelCls} htmlFor="tao-bal-addr">EVM address</label>
            <input id="tao-bal-addr" className={inputCls} value={balAddress} onChange={(e) => setBalAddress(e.target.value)} placeholder="0x…" />
          </div>
          <div>
            <label className={labelCls} htmlFor="tao-bal-netuid">Netuid</label>
            <input id="tao-bal-netuid" className={inputCls} value={balNetuid} placeholder="not configured" onChange={(e) => setBalNetuid(e.target.value)} />
          </div>
          <div>
            <label className={labelCls} htmlFor="tao-bal-hotkey">Hotkey hex (optional, for stake)</label>
            <input id="tao-bal-hotkey" className={inputCls} value={balHotkey} onChange={(e) => setBalHotkey(e.target.value)} placeholder="0x + 64 hex" />
          </div>
        </div>
        <div className="mt-2">
          <button type="button" className={btnCls} disabled={!balAddress} onClick={() => void loadBalances()}>
            Fetch balances
          </button>
        </div>
        {balError && <p className="mt-2 text-[12px] text-[color:var(--semantic-critical)]">{balError}</p>}
        {balances && (
          <dl className="mt-3 grid gap-2 sm:grid-cols-3">
            {[
              ["Native TAO", typeof balances.native_tao === "string" ? balances.native_tao : "—"],
              ["WrappedTAO", fmtUnits(balances.wrapped_tao_wei as string | null, 18)],
              ["SAMU", fmtUnits(balances.samu_wei as string | null, 18)],
              ["Stake (alpha)", typeof balances.stake_alpha === "string" ? balances.stake_alpha : "—"],
              ["Mirror coldkey", typeof balances.mirror_coldkey_hex === "string" ? balances.mirror_coldkey_hex : "—"],
              ["Chain", String(balances.chain_id ?? chainId)],
            ].map(([k, v]) => (
              <div key={k} className="rounded-md border border-hairline bg-obsidian-900/60 px-3 py-2">
                <dt className="text-[10.5px] uppercase tracking-wide text-muted">{k}</dt>
                <dd className="mt-0.5 truncate font-mono text-[12px] text-foreground" title={v}>{v}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>

      <section>
        <SectionTitle hint="Requires analyst role + tao:write scope on your API credential">Wallet actions</SectionTitle>
        {!wallet && <p className="mb-3 text-[12px] text-muted">Connect a wallet first — actions are signed by your wallet only.</p>}
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <div className="rounded-md border border-hairline bg-obsidian-900/60 p-3">
            <label className={labelCls} htmlFor="tao-wrap">Wrap TAO → WTAO</label>
            <input id="tao-wrap" className={inputCls} value={wrapAmt} onChange={(e) => setWrapAmt(e.target.value)} />
            <button type="button" className={`${btnCls} mt-2`} disabled={!wallet || busy !== null}
              onClick={() => void runAction("wrap", { amount_tao: wrapAmt }, "wrap")}>
              {busy === "wrap" ? "Working…" : "Wrap"}
            </button>
          </div>
          <div className="rounded-md border border-hairline bg-obsidian-900/60 p-3">
            <label className={labelCls} htmlFor="tao-unwrap">Unwrap WTAO → TAO</label>
            <input id="tao-unwrap" className={inputCls} value={unwrapAmt} onChange={(e) => setUnwrapAmt(e.target.value)} />
            <button type="button" className={`${btnCls} mt-2`} disabled={!wallet || busy !== null}
              onClick={() => void runAction("unwrap", { amount_tao: unwrapAmt }, "unwrap")}>
              {busy === "unwrap" ? "Working…" : "Unwrap"}
            </button>
          </div>
          <div className="rounded-md border border-hairline bg-obsidian-900/60 p-3">
            <label className={labelCls} htmlFor="tao-stake-hk">Stake (hotkey hex)</label>
            <input id="tao-stake-hk" className={inputCls} value={stakeHotkey} onChange={(e) => setStakeHotkey(e.target.value)} placeholder="0x + 64 hex" />
            <div className="mt-2 grid grid-cols-2 gap-2">
              <input className={inputCls} value={stakeNetuid} placeholder="not configured" onChange={(e) => setStakeNetuid(e.target.value)} aria-label="Netuid" />
              <input className={inputCls} value={stakeAmt} onChange={(e) => setStakeAmt(e.target.value)} aria-label="Amount TAO" />
            </div>
            <button type="button" className={`${btnCls} mt-2`} disabled={!wallet || busy !== null}
              onClick={() => void runAction("stake", { hotkey_hex: stakeHotkey, netuid: Number(stakeNetuid), amount_tao: stakeAmt }, "stake")}>
              {busy === "stake" ? "Working…" : "Stake"}
            </button>
          </div>
          <div className="rounded-md border border-hairline bg-obsidian-900/60 p-3">
            <label className={labelCls} htmlFor="tao-unstake">Unstake (alpha amount — see stake balance)</label>
            <input id="tao-unstake" className={inputCls} value={unstakeAlpha} onChange={(e) => setUnstakeAlpha(e.target.value)} placeholder="e.g. 865.412012402" />
            <button type="button" className={`${btnCls} mt-2`} disabled={!wallet || busy !== null}
              onClick={() => void runAction("unstake", { hotkey_hex: stakeHotkey, netuid: Number(stakeNetuid), amount_alpha: unstakeAlpha }, "unstake")}>
              {busy === "unstake" ? "Working…" : "Unstake"}
            </button>
          </div>
          <div className="rounded-md border border-hairline bg-obsidian-900/60 p-3">
            <label className={labelCls} htmlFor="tao-bridge-dest">Bridge EVM → ss58 (account hex)</label>
            <input id="tao-bridge-dest" className={inputCls} value={bridgeDest} onChange={(e) => setBridgeDest(e.target.value)} placeholder="0x + 64 hex" />
            <input className={`${inputCls} mt-2`} value={bridgeAmt} onChange={(e) => setBridgeAmt(e.target.value)} aria-label="Amount TAO" />
            <button type="button" className={`${btnCls} mt-2`} disabled={!wallet || busy !== null}
              onClick={() => void runAction("bridge_amount", { dest_account_hex: bridgeDest, amount_tao: bridgeAmt }, "bridge")}>
              {busy === "bridge" ? "Working…" : "Bridge"}
            </button>
          </div>
          <div className="rounded-md border border-hairline bg-obsidian-900/60 p-3">
            <label className={labelCls} htmlFor="tao-sub">Subscription deposit (TAO)</label>
            <input id="tao-sub" className={inputCls} value={subAmt} onChange={(e) => setSubAmt(e.target.value)} />
            <button type="button" className={`${btnCls} mt-2`} disabled={!wallet || busy !== null}
              onClick={() => void runAction("sub_deposit", { amount_tao: subAmt }, "sub-deposit")}>
              {busy === "sub-deposit" ? "Working…" : "Deposit"}
            </button>
          </div>
        </div>
        <p className="mt-2 text-[11px] text-muted">
          Staking denominations: addStake takes TAO; unstake takes alpha units (read the alpha balance above first).
          Swap and liquidity actions are available via the API tx-builder (`swap`, `add_liquidity`) once the
          SAMU/WTAO pool is seeded.
        </p>
      </section>

      {log.length > 0 && (
        <section>
          <SectionTitle>Transactions</SectionTitle>
          <ul className="space-y-1.5">
            {log.map((line, i) => (
              <li key={`${line.label}-${i}`} className="rounded-md border border-hairline bg-obsidian-900/60 px-3 py-2 text-[12px]">
                <span className="font-medium text-foreground">{line.label}</span>
                {line.hash && (
                  <a className="ml-2 inline-flex items-center gap-1 font-mono text-signal hover:underline"
                    href={`${explorerBase}/tx/${line.hash}`} target="_blank" rel="noreferrer">
                    {line.hash.slice(0, 14)}…<ExternalLink className="h-3 w-3" aria-hidden />
                  </a>
                )}
                {line.error && <span className="ml-2 text-[color:var(--semantic-critical)]">{line.error}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
