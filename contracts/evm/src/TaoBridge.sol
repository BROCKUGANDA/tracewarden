// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IBalanceTransfer, IBalance} from "./precompiles/PrecompileInterfaces.sol";
import {Ownable2Step} from "./Ownable2Step.sol";

/// @title TaoBridge
/// @notice Owner-operated bridge for native TAO between this contract's
///         EVM/ss58 mirror account and any ss58 account, via the
///         balance-transfer precompile (0x0000000000000000000000000000000000000800).
/// @dev transferAll/transferKeepAlive are NONPAYABLE dispatches: they move
///      the CALLING account's free balance (here: this contract's mirror),
///      so the contract must be pre-funded (plain transfer / receive) and
///      the owner then dispatches. Nothing is held between fund and send
///      except by owner choice. Amounts are rao (1 TAO = 1e9 rao).
///      rawDispatch is the exception: transfer(bytes32) is payable and
///      forwards the call value with a raw Balances payload — anyone can
///      pass their own funds through in one transaction.
///      For direct EOA bridging (no contract custody), call the precompile
///      from the EOA itself; see tao_ops.py.
contract TaoBridge is Ownable2Step {
    IBalanceTransfer public immutable balanceTransfer;
    IBalance public immutable balance;

    event BridgedAll(bytes32 indexed destination, bool keepAlive);
    event BridgedAmount(bytes32 indexed destination, uint256 raoAmount);
    event RawDispatched(address indexed sender, bytes32 indexed payload, uint256 weiSent);

    error ZeroAmount();
    error ZeroDestination();

    constructor(address balanceTransfer_, address balance_) {
        if (balanceTransfer_ == address(0) || balance_ == address(0)) revert ZeroAddress();
        balanceTransfer = IBalanceTransfer(balanceTransfer_);
        balance = IBalance(balance_);
    }

    receive() external payable {}

    /// @notice Sweep this contract's whole mirror free balance to an ss58 account.
    function sendAll(bytes32 destination, bool keepAlive) external onlyOwner {
        if (destination == bytes32(0)) revert ZeroDestination();
        balanceTransfer.transferAll(destination, keepAlive);
        emit BridgedAll(destination, keepAlive);
    }

    /// @notice Bridge an explicit rao amount from this contract's mirror balance.
    function sendAmount(bytes32 destination, uint256 amountRao) external onlyOwner {
        if (destination == bytes32(0)) revert ZeroDestination();
        if (amountRao == 0) revert ZeroAmount();
        balanceTransfer.transferKeepAlive(destination, amountRao);
        emit BridgedAmount(destination, amountRao);
    }

    /// @notice Raw payable dispatch: caller's value rides with the payload.
    function rawDispatch(bytes32 payload) external payable {
        balanceTransfer.transfer{value: msg.value}(payload);
        emit RawDispatched(msg.sender, payload, msg.value);
    }

    /// @notice Free (unstaked) TAO balance of an ss58 coldkey, in rao.
    function freeBalanceOf(bytes32 coldkey) external view returns (uint256) {
        return balance.getFreeBalance(coldkey);
    }
}
