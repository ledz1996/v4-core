// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// The transient storage check of CANARY.md, run against src/ compiled by forge.
// Run with --isolate: every top-level call of a test is its own transaction, so transient storage must be empty at the start
// of each. Run without --isolate: the whole test is one transaction, which stands in for a chain that does not wipe transient
// storage at the end of a transaction (the planted fault of this harness).
import {Test} from "forge-std/Test.sol";
import {PoolManager} from "v4/PoolManager.sol";
import {IPoolManager} from "v4/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "v4/interfaces/callback/IUnlockCallback.sol";
import {Currency} from "v4/types/Currency.sol";
import {TestERC20} from "v4/test/TestERC20.sol";

contract Reader {
    function read(IPoolManager pm, bytes32 slot) external view returns (bytes32) {
        return pm.exttload(slot);
    }
}

contract Settler is IUnlockCallback {
    IPoolManager immutable pm;
    Currency immutable tok;
    uint8 mode;
    int256 public credited;

    constructor(IPoolManager _pm, Currency _t) payable {
        pm = _pm;
        tok = _t;
    }

    // mode 1: settle native without calling sync first; mode 2: call settle() for the token without sync and without paying,
    // then read the credit and take it.
    function go(uint8 m) external payable {
        mode = m;
        pm.unlock("");
    }

    function unlockCallback(bytes calldata) external returns (bytes memory) {
        if (mode == 1) {
            pm.settle{value: 1}();
            pm.take(Currency.wrap(address(0)), address(this), 1);
        } else {
            uint256 paid = pm.settle();
            credited = int256(paid);
            if (paid > 0) pm.take(tok, address(this), paid);
        }
        return "";
    }

    receive() external payable {}
}

contract TransientTest is Test {
    bytes32 constant CURRENCY_SLOT = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;
    bytes32 constant RESERVES_OF_SLOT = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;
    PoolManager pm;
    TestERC20 tok;
    Reader rd;
    Settler st;
    bool isolated;

    function setUp() public {
        pm = new PoolManager(address(0xBEEF));
        tok = new TestERC20(1e30);
        rd = new Reader();
        st = new Settler{value: 10}(IPoolManager(address(pm)), Currency.wrap(address(tok)));
        tok.transfer(address(pm), 1000);
    }

    // tx 1: sync(token) and nothing else; tx 2: exttload of the synced-currency slot
    function test_sync_then_exttload() public {
        pm.sync(Currency.wrap(address(tok)));
        bytes32 c = rd.read(IPoolManager(address(pm)), CURRENCY_SLOT);
        bytes32 r = rd.read(IPoolManager(address(pm)), RESERVES_OF_SLOT);
        emit log_named_bytes32("currencySlotInLaterCall", c);
        emit log_named_bytes32("reservesSlotInLaterCall", r);
        vm.writeFile(
            string.concat("./results/transient-", vm.envOr("TAG", string("x")), ".txt"),
            string.concat(vm.toString(c), " ", vm.toString(r))
        );
    }

    // what a surviving sync lets the next caller do: (a) a native settle without sync reverts NonzeroNativeValue
    // (PoolManager.sol:353-356); (b) settle() without paying books every token balance rise since the stale sync
    // (PoolManager.sol:357-364)
    function test_stale_sync_effects() public {
        pm.sync(Currency.wrap(address(tok)));
        tok.transfer(address(pm), 777); // a balance rise that came in without its own sync (e.g. a direct transfer)
        bool nativeOk = true;
        try st.go(1) {} catch { nativeOk = false; }
        st.go(2);
        string memory s = string.concat("nativeSettleWithoutSyncSucceeded=", nativeOk ? "true" : "false", " creditedToNextCaller=", vm.toString(st.credited()));
        emit log(s);
        vm.writeFile(string.concat("./results/stale-", vm.envOr("TAG", string("x")), ".txt"), s);
    }
}
