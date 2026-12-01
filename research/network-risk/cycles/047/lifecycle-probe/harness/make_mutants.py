#!/usr/bin/env python3
"""cycle 047 / lifecycle-probe: writes the planted-fault copies of PoolManager.sol into <tree2>/src.
Usage: python3 -I make_mutants.py <unmodified PoolManager.sol> <tree2/src>
M1a  clear(): delta TSTORE moved before the exact-amount check (the check still reverts)
M1b  _accountDelta(): delta and count TSTOREs moved before the zero-delta check (that check returns, no revert)
M2   take(): delta applied, transfer result not checked (revert removed)
M3   unlock(): lock close skipped when the callback returned data
MB   unmodified logic plus poke(slot,value) (TSTORE backdoor) - Part B negative control only
"""
import sys
src = open(sys.argv[1]).read()
out = sys.argv[2]

def mk(name, pairs):
    s = src
    for a, b in pairs:
        assert s.count(a) == 1, (name, a, s.count(a))
        s = s.replace(a, b)
    assert s.count("contract PoolManager is") == 1
    s = s.replace("contract PoolManager is", "contract PoolManager%s is" % name)
    open("%s/PoolManager%s.sol" % (out, name), "w").write(s)

mk("M1a", [(
"""        if (amountDelta != current) MustClearExactPositiveDelta.selector.revertWith();
        // negation must be safe as amountDelta is positive
        unchecked {
            _accountDelta(currency, -(amountDelta), msg.sender);
        }
""",
"""        // PLANTED FAULT M1a: TSTORE before the check
        unchecked {
            _accountDelta(currency, -(amountDelta), msg.sender);
        }
        if (amountDelta != current) MustClearExactPositiveDelta.selector.revertWith();
""")])

mk("M1b", [(
"""        if (delta == 0) return;

        (int256 previous, int256 next) = currency.applyDelta(target, delta);

        if (next == 0) {
            NonzeroDeltaCount.decrement();
        } else if (previous == 0) {
            NonzeroDeltaCount.increment();
        }
""",
"""        // PLANTED FAULT M1b: TSTOREs before the zero-delta check
        (int256 previous, int256 next) = currency.applyDelta(target, delta);

        if (next == 0) {
            NonzeroDeltaCount.decrement();
        } else if (previous == 0) {
            NonzeroDeltaCount.increment();
        }
        if (delta == 0) return;
""")])

mk("M2", [(
"""            _accountDelta(currency, -(amount.toInt128()), msg.sender);
            currency.transfer(to, amount);
""",
"""            _accountDelta(currency, -(amount.toInt128()), msg.sender);
            // PLANTED FAULT M2: the result of the transfer is not checked
            bool s;
            if (currency.isAddressZero()) {
                (s,) = to.call{value: amount}("");
            } else {
                (s,) = Currency.unwrap(currency).call(abi.encodeWithSelector(0xa9059cbb, to, amount));
            }
            s;
""")])

mk("M3", [(
"""        if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled.selector.revertWith();
        Lock.lock();
""",
"""        if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled.selector.revertWith();
        // PLANTED FAULT M3: the lock is closed only when the callback returned nothing
        if (result.length == 0) Lock.lock();
""")])

mk("MB", [(
"""    /// @notice Implementation of the _getPool function defined in ProtocolFees
""",
"""    /// NEGATIVE CONTROL ONLY: lets the Part B driver re-write a transient slot after a reverted subcall
    function poke(bytes32 slot, bytes32 value) external {
        assembly ("memory-safe") {
            tstore(slot, value)
        }
    }

    /// @notice Implementation of the _getPool function defined in ProtocolFees
""")])
print("ok")
