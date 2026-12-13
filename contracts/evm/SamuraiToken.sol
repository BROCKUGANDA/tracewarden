// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title SamuraiToken
 * @notice EVM representation of SAMURAI participation for the SAMURAI
 *         decentralized AI-agent security intelligence network (Bittensor
 *         testnet, netuid 693, UID 0).
 * @dev Deployed on the Subtensor EVM (chain ID 945 on testnet). This token is
 *      a fixed-supply ERC-20 minted entirely to the deployer at creation. It
 *      is a representation/registry artifact for the hackathon deployment:
 *      testnet tokens have no monetary value and this contract does not confer
 *      any claim on subnet emissions, which are governed by the Bittensor
 *      chain's own staking and incentive mechanism.
 */
contract SamuraiToken {
    string public constant name = "SAMURAI";
    string public constant symbol = "SAMU";
    uint8 public constant decimals = 18;

    uint256 public totalSupply;
    address public owner;
    address public pendingOwner;

    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
    event OwnershipTransferStarted(address indexed previousOwner, address indexed newOwner);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    error InsufficientBalance();
    error ZeroAddress();
    error InsufficientAllowance();
    error NotOwner();
    error NotPendingOwner();

    constructor() {
        // 1,000,000,000 SAMU, all to the deployer.
        totalSupply = 1_000_000_000 * 10 ** uint256(decimals);
        balanceOf[msg.sender] = totalSupply;
        owner = msg.sender;
        emit Transfer(address(0), msg.sender, totalSupply);
    }

    function transfer(address to, uint256 value) external returns (bool) {
        _transfer(msg.sender, to, value);
        return true;
    }

    function approve(address spender, uint256 value) external returns (bool) {
        if (spender == address(0)) revert ZeroAddress();
        allowance[msg.sender][spender] = value;
        emit Approval(msg.sender, spender, value);
        return true;
    }

    function transferFrom(address from, address to, uint256 value) external returns (bool) {
        uint256 allowed = allowance[from][msg.sender];
        if (value > allowed) revert InsufficientAllowance();
        if (allowed != type(uint256).max) {
            allowance[from][msg.sender] = allowed - value;
        }
        _transfer(from, to, value);
        return true;
    }

    /// @notice Two-step ownership transfer, part 1: nominate a new owner.
    /// @dev The nominee must accept, so a mistyped address can never lock
    ///      ownership of the supply.
    function transferOwnership(address newOwner) external {
        if (msg.sender != owner) revert NotOwner();
        if (newOwner == address(0)) revert ZeroAddress();
        pendingOwner = newOwner;
        emit OwnershipTransferStarted(owner, newOwner);
    }

    /// @notice Two-step ownership transfer, part 2: the nominee accepts.
    function acceptOwnership() external {
        if (msg.sender != pendingOwner) revert NotPendingOwner();
        address previous = owner;
        owner = msg.sender;
        pendingOwner = address(0);
        emit OwnershipTransferred(previous, msg.sender);
    }

    function _transfer(address from, address to, uint256 value) internal {
        if (to == address(0)) revert ZeroAddress();
        if (value > balanceOf[from]) revert InsufficientBalance();
        unchecked {
            balanceOf[from] -= value;
            balanceOf[to] += value;
        }
        emit Transfer(from, to, value);
    }
}
