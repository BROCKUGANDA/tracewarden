// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable2Step} from "./Ownable2Step.sol";

interface IERC20Minimal2 {
    function balanceOf(address account) external view returns (uint256);
    function transfer(address to, uint256 amount) external returns (bool);
}

/// @title SamuAirdrop
/// @notice Merkle-proof SAMU distribution. Fund with SAMU, set the root,
///         eligible accounts claim once each with a proof; after the claim
///         deadline the owner sweeps whatever is unclaimed.
/// @dev Leaf = keccak256(abi.encodePacked(account, amount)); pairs are
///      hashed sorted (OpenZeppelin-style), matching off-chain tree builders
///      that sort each pair ascending before hashing.
contract SamuAirdrop is Ownable2Step {
    IERC20Minimal2 public immutable token;
    bytes32 public merkleRoot;
    uint256 public immutable claimDeadline;

    mapping(address => bool) public claimed;

    event Claimed(address indexed account, uint256 amount);
    event RootUpdated(bytes32 indexed previousRoot, bytes32 indexed newRoot);
    event Swept(address indexed to, uint256 amount);

    error ZeroAmount();
    error InvalidProof();
    error AlreadyClaimed();
    error ClaimClosed();
    error ClaimStillOpen();
    error TransferFailed();

    constructor(address token_, bytes32 merkleRoot_, uint256 claimDeadline_) {
        if (token_ == address(0)) revert ZeroAddress();
        if (merkleRoot_ == bytes32(0)) revert InvalidProof();
        if (claimDeadline_ == 0) revert InvalidProof();
        token = IERC20Minimal2(token_);
        merkleRoot = merkleRoot_;
        claimDeadline = claimDeadline_;
    }

    function leafOf(address account, uint256 amount) public pure returns (bytes32) {
        return keccak256(abi.encodePacked(account, amount));
    }

    /// @notice Claim an allocation with a Merkle proof (proof order root-ward).
    function claim(address account, uint256 amount, bytes32[] calldata proof) external {
        if (block.timestamp > claimDeadline) revert ClaimClosed();
        if (claimed[account]) revert AlreadyClaimed();
        if (amount == 0) revert ZeroAmount();
        bytes32 node = leafOf(account, amount);
        for (uint256 i = 0; proof.length > i; i++) {
            bytes32 sibling = proof[i];
            node = node >= sibling
                ? keccak256(abi.encodePacked(sibling, node))
                : keccak256(abi.encodePacked(node, sibling));
        }
        if (node != merkleRoot) revert InvalidProof();
        claimed[account] = true;
        if (!token.transfer(account, amount)) revert TransferFailed();
        emit Claimed(account, amount);
    }

    /// @notice Owner: rotate the root before claims start to shift allocations.
    function setRoot(bytes32 newRoot) external onlyOwner {
        if (newRoot == bytes32(0)) revert InvalidProof();
        bytes32 previous = merkleRoot;
        merkleRoot = newRoot;
        emit RootUpdated(previous, newRoot);
    }

    /// @notice Owner: sweep unclaimed tokens after the deadline.
    function sweep(address to) external onlyOwner {
        if (to == address(0)) revert ZeroAddress();
        if (claimDeadline >= block.timestamp) revert ClaimStillOpen();
        uint256 amount = token.balanceOf(address(this));
        if (amount == 0) revert ZeroAmount();
        if (!token.transfer(to, amount)) revert TransferFailed();
        emit Swept(to, amount);
    }
}
