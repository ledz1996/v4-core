// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Cycle 48, arc-face-unit-ledger. Differential replay of model-generated op sequences against the compiled
// PoolManager, with the cycle-47 FaceModel (unit parameter) etched at the face address.
//   LEDGER_DIR (env, default test/bin/ledger) holds seq_<i>.bin, written by harness/gen_cases.py.

import {Test} from "forge-std/Test.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {FaceModel} from "./V1ArcFace.t.sol";
import {LedgerDriver, HDR_WORDS} from "./LedgerDriver.sol";

contract LedgerTest is Test, LedgerDriver {
    address internal constant FACE = 0x3600000000000000000000000000000000000000;

    function _one(uint256 i) internal {
        _oneIn(vm.envOr("LEDGER_DIR", string("test/bin/ledger")), i);
    }

    /// Replays the solver's counterexample traces (harness/gen_trace.py); LEDGER_TRACES = number of files.
    function test_solver_traces() public {
        uint256 n = vm.envOr("LEDGER_TRACES", uint256(0));
        for (uint256 i; i < n; ++i) {
            _oneIn("test/bin/traces", i);
        }
        emit log_named_uint("traces replayed", n);
    }

    function _oneIn(string memory dir, uint256 i) internal {
        bytes memory seq = vm.readFileBinary(string.concat(dir, "/seq_", vm.toString(i), ".bin"));
        uint256 unit = _word(seq, 0);
        FaceModel model = new FaceModel(unit);
        vm.etch(FACE, address(model).code);
        assertEq(FaceModel(FACE).unit(), unit);
        vm.deal(address(this), 1e36);
        _deploy(IPoolManager(address(new PoolManager(address(0xdead0001)))), FACE, _word(seq, 1), 1e30);
        bool full = _run(seq);
        emit log_named_uint("unit", unit);
        emit log_named_uint("ops", _word(seq, 2));
        emit log_named_uint("state comparisons", checked);
        emit log_named_uint("honest full withdrawal ok", full ? 1 : 0);
        assertEq(full ? 1 : 0, _word(seq, 3), "honest full withdrawal differs from the model");
    }

    function test_seq_00() public { _one(0); }
    function test_seq_01() public { _one(1); }
    function test_seq_02() public { _one(2); }
    function test_seq_03() public { _one(3); }
    function test_seq_04() public { _one(4); }
    function test_seq_05() public { _one(5); }
    function test_seq_06() public { _one(6); }
    function test_seq_07() public { _one(7); }
    function test_seq_08() public { _one(8); }
    function test_seq_09() public { _one(9); }
    function test_seq_10() public { _one(10); }
    function test_seq_11() public { _one(11); }
    function test_seq_12() public { _one(12); }
    function test_seq_13() public { _one(13); }
    function test_seq_14() public { _one(14); }
    function test_seq_15() public { _one(15); }
}
