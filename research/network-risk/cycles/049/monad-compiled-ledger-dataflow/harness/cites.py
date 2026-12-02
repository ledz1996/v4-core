"""Checked citations for the out-of-gas / frame-exit argument and the runtime-call read-before-write argument.

Each entry names a file of category-labs/monad @ 2690448babbf (as fetched into src/monad@2690448babbf), a line range
and text fragments that must occur in that range.  The script fails if a fragment is missing, so the line numbers
quoted in RESULT.md are the ones the source really has.

usage: python3 -I cites.py [--negctl]      (--negctl shifts every range by 40 lines: the check must then fail)
"""
import sys, os, json

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "monad@2690448babbf")
X = "category/execution/ethereum/"
V = "category/vm/"
CITES = [
    # --- a frame always runs on its own State version, the top-level call included
    ("top-level message goes through execute_call_message", X + "execute_transaction.cpp", 291, 294,
     ["execute_create_message<traits>(&host, state, msg)", "execute_call_message<traits>(&host, state, msg)"]),
    ("nested CALL goes through the same function", X + "evmc_host.hpp", 176, 196,
     ["virtual evmc::Result call(evmc_message const &msg)", "execute_call_message<traits>(this, state_, msg)"]),
    ("pre_call pushes a State version before anything runs", X + "execute_message.cpp", 110, 113, ["pre_call(", "state.push();"]),
    ("execute_call_message: pre_call, execute, post_call", X + "execute_message.cpp", 321, 355,
     ["pre_call<traits>(*host, msg, state)", "state.vm().execute<traits>(*host, &msg, hash, code)", "post_call(*host, state, result);"]),
    ("post_call: anything but EVMC_SUCCESS is rejected", X + "execute_message.cpp", 165, 180,
     ["result.status_code == EVMC_SUCCESS", "state.pop_accept();", "reject_frame(host, state);"]),
    ("reject_frame pops the version", X + "execute_message.cpp", 143, 162, ["state.pop_reject();"]),
    ("the authors note that reverted state differs between compiled and interpreted execution", X + "execute_message.cpp", 156, 160,
     ["reverted state depends on whether the bytecode was", "executed as compiled native code or interpreted"]),
    # --- State versions
    ("State::push", X + "state3/state.cpp", 126, 132, ["++version_;", "dirty_.emplace_back();"]),
    ("a write registers the account as dirty in the current version and writes to a copy at that version", X + "state3/state.cpp", 73, 86,
     ["dirty_.back().emplace(address);", "return it->second.current(version_);"]),
    ("set_transient_storage writes through current_account_state", X + "state3/state.cpp", 406, 410,
     ["void State::set_transient_storage(", "current_account_state(address).set_transient_storage(key, value);"]),
    ("transient storage lives in AccountState", X + "state3/account_state.hpp", 70, 70, ["StorageMap transient_storage_{};"]),
    ("AccountState::set_transient_storage", X + "state3/account_state.hpp", 151, 154, ["transient_storage_ = transient_storage_.insert({key, value});"]),
    ("VersionStack::current copies on first write in a version", X + "state3/version_stack.hpp", 68, 78,
     ["if (version > stack_.back().first)", "stack_.emplace_back(version, std::move(value));"]),
    ("VersionStack::pop_reject drops the copy of that version", X + "state3/version_stack.hpp", 99, 111,
     ["if (version == stack_.back().first)", "stack_.pop_back();"]),
    ("VersionStack::pop_accept relabels or merges into the parent version", X + "state3/version_stack.hpp", 80, 97,
     ["stack_[size - 2].second = std::move(stack_[size - 1].second);", "stack_.back().first = version - 1;"]),
    ("State::pop_reject visits every dirty account of the version", X + "state3/state.cpp", 155, 181,
     ["auto accounts = std::move(dirty_.back());", "it->second.pop_reject(version_)", "logs_.pop_reject(version_);", "--version_;"]),
    ("State::pop_accept hands the dirty set to the parent", X + "state3/state.cpp", 134, 153,
     ["it->second.pop_accept(version_);", "dirty_.back().emplace(dirty_address);"]),
    # --- how a compiled frame ends
    ("native entry point result goes through copy_to_evmc_result", V + "vm.cpp", 246, 255, ["entry(&rt_ctx, stack_ptr.get());", "return rt_ctx.copy_to_evmc_result<traits>();"]),
    ("copy_to_evmc_result: Error and OutOfGas become failures with gas_left 0", V + "runtime/context.cpp", 246, 258,
     ["result.status == Error", "evmc_error_result(EVMC_FAILURE)", "result.status == OutOfGas", "evmc_error_result(EVMC_OUT_OF_GAS)"]),
    ("copy_result_data: STOP / RETURN / REVERT with negative gas is OUT_OF_GAS", V + "runtime/context.cpp", 171, 176,
     ["if (gas_remaining < 0) {", "return EVMC_OUT_OF_GAS;"]),
    ("evmc_error_result has gas_left 0 and no output", V + "runtime/context.cpp", 156, 168, [".gas_left = 0,", ".output_data = nullptr,"]),
    ("tstore has no gas test", V + "runtime/storage.hpp", 47, 59, ["inline void tstore(", "ctx->host->set_transient_storage("]),
    ("deduct_gas exits on a negative balance", V + "runtime/types.hpp", 252, 258, ["gas_remaining -= gas;", "if (MONAD_UNLIKELY(gas_remaining < 0))", "exit(StatusCode::OutOfGas);"]),
    ("call_impl exits before host->call when the true gas is negative", V + "runtime/call.cpp", 135, 142,
     ["ctx->gas_remaining + remaining_block_base_gas;", "if (MONAD_UNLIKELY(gas_left_here < 0))", "ctx->exit(StatusCode::OutOfGas);"]),
    ("the only increase of gas_remaining is the 2300 stipend, after that guard", V + "runtime/call.cpp", 147, 150,
     ["if (has_value) {", "ctx->gas_remaining += 2300;"]),
    ("the callee's gas is given back by a non-negative deduction", V + "runtime/call.cpp", 184, 184, ["ctx->deduct_gas(gas - result.gas_left);"]),
    ("sstore sentry uses the true gas", V + "runtime/storage.cpp", 71, 73, ["ctx->gas_remaining + remaining_block_base_gas + min_gas <= 2300", "ctx->exit(StatusCode::OutOfGas);"]),
    # --- runtime functions read their operands before they write the result
    ("tload reads the key, then writes the result", V + "runtime/storage.hpp", 35, 45, ["auto key = store_be_as<bytes32_t>(*key_ptr);", "*result_ptr = load_be<uint256_t>(value);"]),
    ("sload reads the key, then writes the result", V + "runtime/storage.cpp", 37, 53, ["auto key = store_be_as<bytes32_t>(*key_ptr);", "*result_ptr = load_be<uint256_t>(value);"]),
    ("sha3 reads size and offset, then writes the result", V + "runtime/keccak.hpp", 28, 46,
     ["ctx->get_memory_offset(*size_ptr)", "ctx->get_memory_offset(*offset_ptr)", "*result_ptr = load_be<uint256_t>(hash);"]),
    ("call assigns the result after call_impl returned", V + "runtime/call.cpp", 198, 218,
     ["*result_ptr = call_impl<traits>(", "*gas_ptr,", "*address_ptr,", "*value_ptr != 0,", "store_be_as<bytes32_t>(*value_ptr),",
      "*args_offset_ptr,", "*args_size_ptr,", "*ret_offset_ptr,", "*ret_size_ptr,", "EVMC_CALL,"]),
    ("call_impl parameter order", V + "runtime/call.cpp", 58, 65,
     ["Context *ctx, uint256_t const &gas_word, uint256_t const &address,", "bool const has_value, bytes32_t const &value,",
      "uint256_t const &args_offset_word, uint256_t const &args_size_word,", "uint256_t const &ret_offset_word, uint256_t const &ret_size_word,"]),
    ("staticcall assigns the result after call_impl returned", V + "runtime/call.cpp", 272, 293,
     ["*result_ptr = call_impl<traits>(", "*gas_ptr,", "*address_ptr,", "bytes32_t{},", "*args_offset_ptr,", "*ret_size_ptr,", "true,"]),
    ("call_impl turns the address word into 20 bytes", V + "runtime/call.cpp", 82, 82, ["auto const dest_address = address_from_uint256(address);"]),
    ("message value is the big-endian word", V + "runtime/call.cpp", 168, 168, [".value = static_cast<evmc::bytes32>(value),"]),
    ("store_be_as is a byte swap of the little-endian word", "category/core/int.hpp", 186, 194, ["store_be_as(SrcT const x) noexcept", "return std::bit_cast<DstT>(bswap(x));"]),
    ("load_be is a byte swap of the little-endian load", "category/core/int.hpp", 139, 144, ["constexpr T load_be(Src const &src) noexcept", "return bswap(load_le<T>(src));"]),
    ("address_from_uint256 takes the low 160 bits, most significant byte first", V + "runtime/transmute.hpp", 41, 61,
     ["std::memcpy(&t2, bytes, 8);", "std::memcpy(&t0, bytes + 16, 4);", "std::memcpy(ret.bytes, &t0, 4);", "std::memcpy(ret.bytes + 12, &t2, 8);"]),
    # --- registers across the raw memory-increase routine
    ("increase_memory_raw: scratch and preserved registers", V + "runtime/context.S", 45, 50,
     ["rdi, rsi, rcx, rdx,", "ymm5, ymm6, ..., ymm15", "rax, rsp, rbp, rbx, r8, r9, ..., r15,", "ymm0, ymm1, ymm2, ymm3, ymm4"]),
    ("increase_memory_raw saves rax, r8-r11, ymm0-4 around the C call", V + "runtime/context.S", 160, 185,
     ["mov [rsp + 160], rax", "mov [rsp + 192], r11", "call monad_vm_runtime_increase_capacity", "mov rax, [rsp + 160]"]),
    ("context offsets used by the raw routine are asserted", V + "runtime/types.hpp", 402, 408,
     ["static_assert(offsetof(Context, gas_remaining) == 16);", "static_assert(offsetof(Memory, data) == 8);"]),
    ("memory offsets are bounded by 28 bits", V + "runtime/types.hpp", 119, 119, ["static constexpr auto offset_bits = 28;"]),
    ("uint256_t is four little-endian 64-bit words", "category/core/runtime/uint256.hpp", 160, 160,
     ["std::array<uint64_t, num_words> words_{0, 0, 0, 0};"]),
    ("a recycled StackElem is constructed afresh (touched_memory_size_ reset)", V + "utils/rc_ptr.hpp", 60, 66, ["new (&p.rc_object->object) T(std::forward<Args>(args)...);"]),
    ("touched_memory_size_ default", V + "compiler/ir/x86/virtual_stack.hpp", 279, 279, ["int32_t touched_memory_size_{};"]),
]


def main():
    shift = 40 if "--negctl" in sys.argv else 0
    bad, out = [], []
    for what, path, lo, hi, frags in CITES:
        p = os.path.normpath(os.path.join(ROOT, path))
        lines = open(p).read().split("\n")
        seg = "\n".join(lines[lo - 1 + shift:hi + shift])
        missing = [f for f in frags if f not in seg]
        out.append(dict(claim=what, file=path, lines="%d-%d" % (lo, hi), ok=not missing, missing=missing))
        if missing:
            bad.append((what, path, lo, hi, missing))
    name = "cites%s.json" % ("_negctl" if shift else "")
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", name), "w"), indent=1)
    print(len(CITES), "citations,", len(bad), "failed")
    for b in bad[:8]:
        print("  FAILED", b[0], b[1], "%d-%d" % (b[2], b[3]), b[4][:2])
    sys.exit(1 if bad and not shift else 0)


main()
