// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable2Step} from "./Ownable2Step.sol";

interface IERC20Minimal {
    function balanceOf(address account) external view returns (uint256);
    function transfer(address to, uint256 amount) external returns (bool);
}

/// @title SamuVesting
/// @notice Linear vesting (with cliff) for any ERC20 — SAMU team, advisor,
///         and locked-liquidity allocations. Fund beforehand with transfer.
/// @dev Vested amount accrues linearly from start to end, claimable only
///      after the cliff. If revocable, the owner can revoke: beneficiary
///      keeps the vested share, the remainder returns to the owner, and the
///      schedule ends. Released amounts are tracked on-chain.
contract SamuVesting is Ownable2Step {
    IERC20Minimal public immutable token;
    address public immutable beneficiary;
    uint256 public immutable start;
    uint256 public immutable cliff;
    uint256 public immutable end;
    bool public immutable revocable;

    uint256 public released;
    bool public revoked;

    event Released(address indexed beneficiary, uint256 amount);
    event Revoked(address indexed owner, uint256 returnedAmount);

    error ZeroBeneficiary();
    error InvalidSchedule();
    error NothingToRelease();
    error NotRevocable();
    error AlreadyRevoked();
    error TransferFailed();

    constructor(
        address token_,
        address beneficiary_,
        uint256 start_,
        uint256 cliffSeconds,
        uint256 durationSeconds,
        bool revocable_
    ) {
        if (token_ == address(0)) revert ZeroAddress();
        if (beneficiary_ == address(0)) revert ZeroBeneficiary();
        if (durationSeconds == 0) revert InvalidSchedule();
        if (cliffSeconds > durationSeconds) revert InvalidSchedule();
        token = IERC20Minimal(token_);
        beneficiary = beneficiary_;
        start = start_;
        cliff = start_ + cliffSeconds;
        end = start_ + durationSeconds;
        revocable = revocable_;
    }

    /// @notice Amount vested so far (after cliff); total balance basis.
    function vestedAmount() public view returns (uint256) {
        if (revoked) return released;
        if (block.timestamp >= cliff) {
            uint256 balance = token.balanceOf(address(this)) + released;
            if (block.timestamp >= end) return balance;
            uint256 elapsed = block.timestamp - start;
            return (balance * elapsed) / (end - start);
        }
        return 0;
    }

    /// @notice Release vested tokens to the beneficiary.
    function release() external {
        uint256 amount = vestedAmount() - released;
        if (amount == 0) revert NothingToRelease();
        released += amount;
        if (!token.transfer(beneficiary, amount)) revert TransferFailed();
        emit Released(beneficiary, amount);
    }

    /// @notice Owner revocation: vested share stays, remainder returns.
    /// @dev Checks-effects-interactions: `revoked` and `released` are final
    ///      before any transfer, so a callback token cannot reenter release.
    function revoke() external onlyOwner {
        if (!revocable) revert NotRevocable();
        if (revoked) revert AlreadyRevoked();
        uint256 vested = vestedAmount();
        uint256 releasable = vested - released;
        uint256 remainder = token.balanceOf(address(this)) - releasable;
        revoked = true;
        released = vested;
        if (releasable > 0) {
            if (!token.transfer(beneficiary, releasable)) revert TransferFailed();
            emit Released(beneficiary, releasable);
        }
        if (remainder > 0 && !token.transfer(owner, remainder)) revert TransferFailed();
        emit Revoked(owner, remainder);
    }
}
