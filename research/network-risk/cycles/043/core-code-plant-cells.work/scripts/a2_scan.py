"""A2, network half, discovery step (grade D): balanceOf(PoolManager) of well-known Ethereum currencies whose balances
change with no transfer (rebasing tokens). Read-only JSON-RPC, no keys. Usage: python3 -I scripts/a2_scan.py <outfile>"""
import json, sys, urllib.request
RPC = "https://ethereum-rpc.publicnode.com"
PM = "0x000000000004444c5dc75cB358380D2e3dE08A90"
TOK = {
 "stETH (Lido)": "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84",
 "AMPL (Ampleforth)": "0xD46bA6D942050d489DBd938a2C909A5d5039A161",
 "aEthWETH (Aave v3)": "0x4d5F47FA6A74757f35C14fD3a6Ef8E3C9BC514E8",
 "aEthUSDC (Aave v3)": "0x98C23E9d8f34FEFb1B7BD6a91B7FF122F4e16F5c",
 "aEthUSDT (Aave v3)": "0x23878914EFE38d27C4D67Ab83ed1b93A74D4086a",
 "aEthWBTC (Aave v3)": "0x5Ee5bf7ae06D1Be5997A1A72006FE6C607eC6DE8",
 "OUSD (Origin)": "0x2A8e1E676Ec238d8A992307B495b45B3fEAa5e86",
 "OETH (Origin)": "0x856c4Efb76C1D1AE02e20CEB03A2A6a08b0b8dC3",
 "USDM (Mountain)": "0x59D9356E565Ab3A36dD77763Fc0d87fEaf85508C",
 "eUSD (Lybra)": "0xdf3ac4F479375802A821f7b7b46Cd7EB5E4262cC",
 "rUSDY (Ondo)": "0xaf37c1167910ebC994e266949387d2c7C326b879",
 "sDAI is not rebasing, control": "0x83F20F44975D03b1b09e64809B757c47f942BEeA",
 "USDe is not rebasing, control": "0x4c9EDD5852cd905f086C759E8383e09bff1E68B3",
 "ezETH control": "0xbf5495Efe5DB9ce00f80364C8B423567e58d2110",
 "FRAX control": "0x853d955aCEf822Db058eb8505911ED77F175b99e",
 "aUSDC (Aave v2)": "0xBcca60bB61934080951369a648Fb03DF4F96263C",
 "aWETH (Aave v2)": "0x030bA81f1c18d280636F32af80b9AAd02Cf0854e",
 "cUSDCv3 (Compound III)": "0xc3d688B66703497DAA19211EEdff47f25384cdc3",
 "cWETHv3 (Compound III)": "0xA17581A9E3356d9A858b789D68B4d866e593aE94",
 "sUSDS control": "0xa3931d71877C0E7a3148CB7Eb4463524FEc27fbD",
 "BUIDL (rebasing by mint, control)": "0x7712c34205737192402172409a8F7ccef8aA2AEc",
 "USTB control": "0x43415eB6ff9DB7E26A15b704e7A3eDCe97d31C4e",
 "frxETH control": "0x5E8422345238F34275888049021821E8E08CAa1f",
 "weETH control": "0xCd5fE23C85820F7B72D0926FC9b05b43E359b7ee",
 "eETH (ether.fi, rebasing)": "0x35fA164735182de50811E8e2E824cFb9B6118ac2",
 "mETH control": "0xd5F7838F5C461fefF7FE49ea5ebaF7728bB0ADfa",
 "USD0++ control": "0x35D8949372D46B7a3D5A56006AE77B215fc69bC0",
 "stkAAVE control": "0x4da27a545c0c5B758a6BA100e3a049001de870f5",
 "RAI control": "0x03ab458634910AaD20eF5f1C8ee96F1D6ac54919",
 "OHM control": "0x64aa3364F17a4D01c6f1751Fd97C2BD3D7e7f1D5",
 "sOHM (rebasing)": "0x04906695D6D12CF5459975d7C3C03356E4Ccd460",
 "BADGER/DIGG (rebasing)": "0x798D1bE841a82a273720CE31c822C61a67a601C3",
 "YAM v3 control": "0x0AaCfbeC6a24756c20D41914F2caba817C0d8521",
 "USDL (Lift Dollar, rebasing)": "0xbdC7c08592Ee4aa51D06C27Ee23D5087D65aDbcD",
 "superOETHb n/a": "0x0000000000000000000000000000000000000000",
}
def rpc(m, p):
    req = urllib.request.Request(RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(), headers={"Content-Type": "application/json", "User-Agent": "research-client"})
    return json.loads(urllib.request.urlopen(req, timeout=40).read())
bn = rpc("eth_blockNumber", [])["result"]
out = {"rpc": RPC, "block": int(bn, 16), "poolManager": PM, "balances": {}}
for name, a in TOK.items():
    if int(a, 16) == 0: continue
    try:
        r = rpc("eth_call", [{"to": a, "data": "0x70a08231" + "0" * 24 + PM[2:]}, bn])
        v = int(r["result"], 16) if r.get("result") not in (None, "0x") else None
    except Exception as e:
        v = repr(e)
    out["balances"][name] = {"address": a, "balanceOf": str(v)}
    print(name, a, v)
json.dump(out, open(sys.argv[1], "w"), indent=1)
